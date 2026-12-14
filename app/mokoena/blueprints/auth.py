"""Customer portal sign-in and sign-out."""
from datetime import datetime, timedelta

from flask import Blueprint, current_app, redirect, render_template, request, url_for

from ..db import execute, query
from ..security import check_password, login_user, logout_user

bp = Blueprint("auth", __name__)

MAX_FAILED = 5
LOCK_MINUTES = 15
GENERIC_ERROR = "That email and password don't match an active account."


def _safe_next(target: str | None) -> str:
    """Only allow redirects to paths inside the portal (no open redirect)."""
    if target and target.startswith("/portal") and not target.startswith("//"):
        return target
    return url_for("portal.dashboard")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("auth/login.html", next=request.args.get("next", ""))

    email = request.form.get("username", "").strip().lower()
    password = request.form.get("password", "")
    next_url = request.form.get("next", "")

    user = query(
        """SELECT id, customer_id, password_hash, is_active, failed_logins, locked_until
             FROM portal_users WHERE email = %s""",
        (email,), one=True) if email else None

    now = datetime.now()
    if user and user["locked_until"] and user["locked_until"] > now:
        # Still check the password so a locked account takes the same time to answer.
        check_password(password, user["password_hash"])
        current_app.logger.warning("Login blocked for locked account uid=%s ip=%s", user["id"], request.remote_addr)
        return render_template("auth/login.html", error="Too many failed attempts. Try again in a few minutes.",
                               email=email, next=next_url), 429

    ok = check_password(password, user["password_hash"] if user else None)

    if not ok or not user["is_active"]:
        if user:
            failed = user["failed_logins"] + 1
            locked = now + timedelta(minutes=LOCK_MINUTES) if failed >= MAX_FAILED else None
            execute("UPDATE portal_users SET failed_logins = %s, locked_until = %s WHERE id = %s",
                    (0 if locked else failed, locked, user["id"]))
        current_app.logger.warning("Failed login email=%r ip=%s", email, request.remote_addr)
        return render_template("auth/login.html", error=GENERIC_ERROR, email=email, next=next_url), 401

    execute("UPDATE portal_users SET failed_logins = 0, locked_until = NULL, last_login_at = %s WHERE id = %s",
            (now, user["id"]))
    login_user(user)
    current_app.logger.info("Login uid=%s ip=%s", user["id"], request.remote_addr)
    return redirect(_safe_next(next_url))


@bp.post("/logout")
def logout():
    logout_user()
    return redirect(url_for("auth.login"))
