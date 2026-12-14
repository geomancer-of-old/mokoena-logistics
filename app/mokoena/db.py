"""Database access: one connection per request, parameterised queries only.

Every query in the app goes through query() or execute(), which take SQL with
%s placeholders and a separate tuple of values. Never build SQL with f-strings.
"""
import pymysql
from flask import current_app, g


def get_db() -> pymysql.connections.Connection:
    if "db" not in g:
        cfg = current_app.config
        g.db = pymysql.connect(
            host=cfg["DB_HOST"],
            port=cfg["DB_PORT"],
            user=cfg["DB_USER"],
            password=cfg["DB_PASSWORD"],
            database=cfg["DB_NAME"],
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=False,
            connect_timeout=5,
        )
    return g.db


def close_db(_exc=None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query(sql: str, args: tuple = (), one: bool = False):
    with get_db().cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchone() if one else cur.fetchall()


def execute(sql: str, args: tuple = ()) -> int:
    """Run an INSERT/UPDATE/DELETE and commit. Returns lastrowid."""
    db = get_db()
    with db.cursor() as cur:
        cur.execute(sql, args)
        last_id = cur.lastrowid
    db.commit()
    return last_id


def init_app(app) -> None:
    app.teardown_appcontext(close_db)
