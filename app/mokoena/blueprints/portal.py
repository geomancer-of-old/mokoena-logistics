"""Customer portal. Every query is scoped to the signed-in customer (g.customer_id),
so one customer can never read another's shipments or invoices by changing a URL."""
import csv
import io
import re
import secrets
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from ..db import execute, get_db, query
from ..labels import SERVICE_LABELS, STATUS_LABELS
from ..security import login_required

bp = Blueprint("portal", __name__, url_prefix="/portal")

PAGE_SIZE = 20
MAX_BULK_ROWS = 200
BULK_COLUMNS = ["recipient_name", "recipient_phone", "dest_address", "dest_suburb", "dest_city", "weight_kg", "service"]
PHONE_RE = re.compile(r"^[0-9 +()-]{7,20}$")
BULK_PRICES = [(Decimal("5"), Decimal("65")), (Decimal("15"), Decimal("110")), (Decimal("30"), Decimal("170"))]


@bp.context_processor
def inject_labels():
    return {"STATUS_LABELS": STATUS_LABELS, "SERVICE_LABELS": SERVICE_LABELS}


def _customer():
    return query("SELECT id, account_no, first_name, last_name, company, is_business, suburb, city "
                 "FROM customers WHERE id = %s", (g.customer_id,), one=True)


@bp.get("/")
@login_required
def dashboard():
    counts = query(
        """SELECT
             SUM(status NOT IN ('delivered','returned')) AS active,
             SUM(status = 'out_for_delivery')            AS out_today,
             SUM(status = 'delivered' AND created_at >= NOW() - INTERVAL 30 DAY) AS delivered_30d
           FROM shipments WHERE customer_id = %s""",
        (g.customer_id,), one=True)
    unpaid = query("SELECT COALESCE(SUM(amount_zar), 0) AS total FROM invoices "
                   "WHERE customer_id = %s AND status <> 'paid'", (g.customer_id,), one=True)
    recent = query("""SELECT tracking_code, recipient_name, dest_city, status, created_at
                        FROM shipments WHERE customer_id = %s ORDER BY created_at DESC LIMIT 5""",
                   (g.customer_id,))
    return render_template("portal/dashboard.html", customer=_customer(), counts=counts,
                           unpaid=unpaid["total"], recent=recent)


@bp.get("/shipments")
@login_required
def shipments():
    status = request.args.get("status", "")
    if status and status not in STATUS_LABELS:
        status = ""
    page = max(request.args.get("page", 1, type=int), 1)

    where, args = "customer_id = %s", [g.customer_id]
    if status:
        where += " AND status = %s"
        args.append(status)

    # `where` is built only from the fixed strings above; every value is still a %s parameter.
    total = query(f"SELECT COUNT(*) AS n FROM shipments WHERE {where}", tuple(args), one=True)["n"]
    rows = query(
        f"""SELECT tracking_code, recipient_name, dest_suburb, dest_city, service, status, created_at
              FROM shipments WHERE {where} ORDER BY created_at DESC LIMIT %s OFFSET %s""",
        (*args, PAGE_SIZE, (page - 1) * PAGE_SIZE))
    pages = max((total + PAGE_SIZE - 1) // PAGE_SIZE, 1)
    return render_template("portal/shipments.html", customer=_customer(), rows=rows, status=status,
                           page=page, pages=pages, total=total)


@bp.get("/shipments/<code>")
@login_required
def shipment_detail(code):
    shipment = query("SELECT * FROM shipments WHERE tracking_code = %s AND customer_id = %s",
                     (code.upper(), g.customer_id), one=True)
    if shipment is None:
        abort(404)            # 404, not 403: don't confirm that another customer's code exists
    events = query("SELECT status, location, note, created_at FROM tracking_events "
                   "WHERE shipment_id = %s ORDER BY created_at, id", (shipment["id"],))
    return render_template("portal/shipment_detail.html", customer=_customer(), s=shipment, events=events)


@bp.get("/invoices")
@login_required
def invoices():
    rows = query("SELECT invoice_no, period, amount_zar, status, issued_at FROM invoices "
                 "WHERE customer_id = %s ORDER BY issued_at DESC", (g.customer_id,))
    return render_template("portal/invoices.html", customer=_customer(), rows=rows)


# ---------- Bulk CSV booking (business accounts) ----------

def _parse_bulk(text: str):
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None or [h.strip().lower() for h in reader.fieldnames] != BULK_COLUMNS:
        return [], ["The first row must be exactly: " + ",".join(BULK_COLUMNS)]

    rows, errors = [], []
    for n, raw in enumerate(reader, start=2):
        if n - 1 > MAX_BULK_ROWS:
            errors.append(f"Only {MAX_BULK_ROWS} rows can be booked at once.")
            break
        r = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k}
        problems = []
        if not 2 <= len(r["recipient_name"]) <= 120:
            problems.append("recipient name")
        if not PHONE_RE.fullmatch(r["recipient_phone"]):
            problems.append("phone")
        for field, limit in (("dest_address", 160), ("dest_suburb", 80), ("dest_city", 80)):
            if not 2 <= len(r[field]) <= limit:
                problems.append(field.replace("dest_", ""))
        try:
            weight = Decimal(r["weight_kg"])
            if not Decimal("0.1") <= weight <= Decimal("30"):
                raise InvalidOperation
        except InvalidOperation:
            problems.append("weight (0.1–30 kg)")
            weight = None
        if r["service"] not in ("documents", "parcel"):
            problems.append("service (documents or parcel)")
        if problems:
            errors.append(f"Row {n}: check " + ", ".join(problems) + ".")
        else:
            r["weight_kg"] = weight
            r["price_zar"] = next(p for limit, p in BULK_PRICES if weight <= limit)
            rows.append(r)
    if not rows and not errors:
        errors.append("The file has no shipments in it.")
    return rows, errors


def _new_tracking_code(cur) -> str:
    while True:
        code = f"MKL-{secrets.randbelow(900000) + 100000}"
        cur.execute("SELECT 1 FROM shipments WHERE tracking_code = %s", (code,))
        if cur.fetchone() is None:
            return code


@bp.route("/bulk", methods=["GET", "POST"])
@login_required
def bulk():
    customer = _customer()
    if not customer["is_business"]:
        abort(403, description="Bulk booking is available on business accounts.")

    if request.method == "GET":
        return render_template("portal/bulk.html", customer=customer, columns=BULK_COLUMNS)

    upload = request.files.get("file")
    if upload is None or not upload.filename.lower().endswith(".csv"):
        return render_template("portal/bulk.html", customer=customer, columns=BULK_COLUMNS,
                               errors=["Please choose a .csv file."]), 400
    try:
        text = upload.read().decode("utf-8-sig")
    except UnicodeDecodeError:
        return render_template("portal/bulk.html", customer=customer, columns=BULK_COLUMNS,
                               errors=["The file must be saved as UTF-8 CSV."]), 400

    rows, errors = _parse_bulk(text)
    if errors:
        # All-or-nothing: nothing is booked until every row is valid.
        return render_template("portal/bulk.html", customer=customer, columns=BULK_COLUMNS, errors=errors), 422

    db = get_db()
    eta = (datetime.now() + timedelta(days=1)).replace(hour=17, minute=0, second=0, microsecond=0)
    codes = []
    try:
        with db.cursor() as cur:
            for r in rows:
                code = _new_tracking_code(cur)
                cur.execute(
                    """INSERT INTO shipments (tracking_code, customer_id, service, speed, status,
                           origin_suburb, origin_city, recipient_name, recipient_phone,
                           dest_address, dest_suburb, dest_city, weight_kg, price_zar, eta)
                       VALUES (%s, %s, %s, 'next-day', 'booked', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                    (code, customer["id"], r["service"], customer["suburb"], customer["city"],
                     r["recipient_name"], r["recipient_phone"], r["dest_address"], r["dest_suburb"],
                     r["dest_city"], r["weight_kg"], r["price_zar"], eta))
                cur.execute("INSERT INTO tracking_events (shipment_id, status, location) VALUES (%s, 'booked', %s)",
                            (cur.lastrowid, customer["city"]))
                codes.append(code)
        db.commit()
    except Exception:
        db.rollback()
        raise

    flash(f"{len(codes)} shipments booked. Collection is scheduled for your next pickup slot.")
    return redirect(url_for("portal.shipments"))
