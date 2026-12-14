"""Configuration, read only from environment variables.

Secrets have no defaults: the app refuses to start if one is missing,
so a forgotten .env fails loudly instead of running with a known key.
"""
import os


class ConfigError(RuntimeError):
    pass


def _required(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise ConfigError(f"Missing required environment variable: {name}")
    return value


def _bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def load_config() -> dict:
    secret_key = _required("SECRET_KEY")
    if len(secret_key) < 32:
        raise ConfigError("SECRET_KEY must be at least 32 characters")

    return {
        "SECRET_KEY": secret_key,
        "DB_HOST": os.environ.get("DB_HOST", "127.0.0.1"),
        "DB_PORT": int(os.environ.get("DB_PORT", "3306")),
        "DB_NAME": _required("DB_NAME"),
        "DB_USER": _required("DB_USER"),
        "DB_PASSWORD": _required("DB_PASSWORD"),
        # Session cookie hardening. COOKIE_SECURE must be true once the site is on HTTPS;
        # it defaults to false only because the lab VM serves plain HTTP.
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_SECURE": _bool("COOKIE_SECURE", False),
        "PERMANENT_SESSION_LIFETIME": int(os.environ.get("SESSION_MINUTES", "30")) * 60,
        # Upload limit for bulk CSV booking (bytes).
        "MAX_CONTENT_LENGTH": int(os.environ.get("MAX_UPLOAD_KB", "256")) * 1024,
        # Number of Nginx proxies in front of the app (for the real client IP).
        "TRUSTED_PROXIES": int(os.environ.get("TRUSTED_PROXIES", "1")),
    }
