"""Public JSON API used by the static site: parcel tracking and the contact form.

Rate limiting for these endpoints is done in Nginx (limit_req), not here.
"""
import re

from flask import Blueprint, abort, jsonify, request

from ..db import execute, query
from ..labels import STATUS_LABELS, SERVICE_LABELS

bp = Blueprint("api", __name__, url_prefix="/api")

TRACKING_RE = re.compile(r"^MKL-\d{6}$")
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,120}\.[A-Za-z]{2,24}$")
PHONE_RE = re.compile(r"^[0-9 +()-]{7,20}$")
TOPICS = {"A parcel delivery", "Pallet freight", "A business account", "Warehousing", "Help with a delivery"}


@bp.get("/track")
def track():
    code = (request.args.get("code") or "").strip().upper()
    if not TRACKING_RE.fullmatch(code):
        return jsonify(error="Tracking numbers look like MKL-123456."), 400

    shipment = query(
        """SELECT id, tracking_code, service, speed, status, dest_city, eta
             FROM shipments WHERE tracking_code = %s""",
        (code,), one=True)
    if shipment is None:
        return jsonify(error="not_found"), 404

    events = query(
        """SELECT status, location, created_at
             FROM tracking_events WHERE shipment_id = %s ORDER BY created_at, id""",
        (shipment["id"],))

    # Public tracking shows no personal information: no names, phone numbers or street addresses.
    return jsonify(
        code=shipment["tracking_code"],
        service=f'{SERVICE_LABELS[shipment["service"]]} · {shipment["speed"]}',
        status=shipment["status"],
        status_label=STATUS_LABELS[shipment["status"]],
        to=shipment["dest_city"],
        eta=shipment["eta"].strftime("%a %d %b, %H:%M") if shipment["eta"] else None,
        events=[
            {"status": STATUS_LABELS.get(e["status"], e["status"]),
             "location": e["location"],
             "time": e["created_at"].strftime("%d %b %H:%M")}
            for e in events
        ],
    )


@bp.post("/contact")
def contact():
    if not request.is_json:
        abort(415)
    data = request.get_json(silent=True) or {}

    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip()
    phone = str(data.get("phone", "")).strip()
    topic = str(data.get("type", "")).strip()
    message = str(data.get("message", "")).strip()
    consent = data.get("consent") is True

    errors = {}
    if not 2 <= len(name) <= 120:
        errors["name"] = "Please enter your name."
    if not EMAIL_RE.fullmatch(email) or len(email) > 160:
        errors["email"] = "Please enter a valid email address."
    if phone and not PHONE_RE.fullmatch(phone):
        errors["phone"] = "Please enter a valid phone number."
    if topic not in TOPICS:
        errors["type"] = "Please choose what you need."
    if len(message) > 2000:
        errors["message"] = "Please keep your message under 2000 characters."
    if not consent:
        errors["consent"] = "We need your consent to reply to you."
    if errors:
        return jsonify(errors=errors), 422

    execute(
        """INSERT INTO contact_messages (name, email, phone, topic, message, consent, source_ip)
           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (name, email, phone or None, topic, message or None, 1, request.remote_addr))
    return jsonify(ok=True), 201
