"""Authentication helpers, CSRF protection and security headers."""
import functools
import hmac
import secrets

import bcrypt
from flask import abort, g, redirect, request, session, url_for

# Used when the email doesn't exist, so a failed login takes the same time
# whether or not the account is real (no user enumeration by timing).
_DUMMY_HASH = bcrypt.hashpw(b"not-a-real-password", bcrypt.gensalt(rounds=12))


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12)).decode()


def check_password(password: str, password_hash: str | None) -> bool:
    if not password_hash:
        bcrypt.checkpw(password.encode(), _DUMMY_HASH)
        return False
    return bcrypt.checkpw(password.encode(), password_hash.encode())


# ---------- Sessions ----------

def login_user(user: dict) -> None:
    session.clear()                      # new session on login: prevents session fixation
    session.permanent = True
    session["uid"] = user["id"]
    session["cid"] = user["customer_id"]
    session["csrf"] = secrets.token_urlsafe(32)


def logout_user() -> None:
    session.clear()


def login_required(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if "uid" not in session:
            return redirect(url_for("auth.login", next=request.path))
        g.customer_id = session["cid"]
        return view(*args, **kwargs)
    return wrapped


# ---------- CSRF (for HTML forms) ----------

def csrf_token() -> str:
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


def check_csrf() -> None:
    """Reject form POSTs without a matching token. JSON API routes are exempt:
    they require Content-Type: application/json, which a cross-site HTML form cannot send."""
    if request.method != "POST" or request.blueprint == "api":
        return
    sent = request.form.get("csrf_token", "")
    expected = session.get("csrf", "")
    if not expected or not hmac.compare_digest(sent, expected):
        abort(400, description="Your session expired. Please reload the page and try again.")


# ---------- Response headers ----------

CSP = (
    "default-src 'self'; "
    "style-src 'self' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
    "font-src 'self' https://cdn.jsdelivr.net https://fonts.gstatic.com; "
    "script-src 'self' https://cdn.jsdelivr.net; "
    "img-src 'self' data:; "
    "frame-ancestors 'none'; form-action 'self'; base-uri 'self'"
)


def set_security_headers(resp):
    resp.headers.setdefault("Content-Security-Policy", CSP)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.path.startswith(("/portal", "/login")):
        resp.headers["Cache-Control"] = "no-store"
    return resp
