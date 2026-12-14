"""Mokoena Logistics web application.

Nginx serves the static site (web/) and proxies these paths to this app:
  /api/*     public JSON endpoints (tracking, contact form)
  /login     customer portal sign-in, /logout
  /portal/*  customer portal (dashboard, shipments, invoices, bulk booking)
  /healthz   container health check
"""
import logging

from flask import Flask, jsonify, render_template, request
from werkzeug.middleware.proxy_fix import ProxyFix

from . import db
from .config import load_config
from .security import check_csrf, csrf_token, set_security_headers


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.update(test_config or load_config())

    # Trust X-Forwarded-For / -Proto from Nginx only (one hop by default).
    n = app.config.get("TRUSTED_PROXIES", 1)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=n, x_proto=n, x_host=n)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    db.init_app(app)
    app.before_request(check_csrf)
    app.after_request(set_security_headers)
    app.jinja_env.globals["csrf_token"] = csrf_token

    from .blueprints import api, auth, portal
    app.register_blueprint(api.bp)
    app.register_blueprint(auth.bp)
    app.register_blueprint(portal.bp)

    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    _register_error_handlers(app)
    return app


def _register_error_handlers(app: Flask) -> None:
    def wants_json() -> bool:
        return request.path.startswith("/api/")

    def handle(code: int, title: str):
        def handler(err):
            message = getattr(err, "description", None) or title
            if wants_json():
                return jsonify(error=title), code
            return render_template("errors/error.html", code=code, title=title, message=message), code
        return handler

    app.register_error_handler(400, handle(400, "Bad request"))
    app.register_error_handler(403, handle(403, "Not allowed"))
    app.register_error_handler(404, handle(404, "Page not found"))
    app.register_error_handler(405, handle(405, "Method not allowed"))
    app.register_error_handler(413, handle(413, "File too large"))
    app.register_error_handler(429, handle(429, "Too many requests"))

    @app.errorhandler(500)
    def server_error(err):
        app.logger.exception("Unhandled error on %s", request.path)
        if wants_json():
            return jsonify(error="Something went wrong"), 500
        # Never show the exception to the user.
        return render_template("errors/error.html", code=500, title="Something went wrong",
                               message="Please try again in a few minutes."), 500
