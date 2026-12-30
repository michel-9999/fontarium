"""One SQLAlchemy connection pool, explicit short SQLite snapshots and versioned schema."""

import json
import os
import re
import secrets
import sqlite3
import tempfile
import unicodedata
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path(os.environ.get("FONTARIUM_CONFIG_DIR", "/config")).resolve()
LIB = Path(os.environ.get("FONTARIUM_LIBRARY_DIR", "/library")).resolve()
INBOX = Path(os.environ.get("FONTARIUM_INBOX_DIR", "/inbox")).resolve()
DB = CONFIG / "fontarium.sqlite3"
TOKEN = CONFIG / "setup-token"
STAGE = CONFIG / "staging"
VERSION = "1.1.0"
UPLOAD_MB = int(os.getenv("FONTARIUM_MAX_UPLOAD_MB", "512"))
INTERVAL = int(os.getenv("FONTARIUM_SYNC_HOURS", "24"))
API_KEY = bool(os.getenv("GOOGLE_FONTS_API_KEY_FILE"))
SECURE = os.getenv("FONTARIUM_SECURE_COOKIES", "false").lower() in {"1", "true", "yes"}
OK = {"ok": True}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def dumps(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def norm(s: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", s).casefold().split())


def check(ok: Any, msg: str = "Invalid request", status: int = 422) -> None:
    if not ok:
        raise HTTPException(status, msg)


def one(c: sqlite3.Connection, q: str, args: tuple = ()) -> sqlite3.Row:
    r = c.execute(q, args).fetchone()
    if r is None:
        raise HTTPException(404, "Record not found")
    return r


def clean(val: Any, maxlen: int = 128, empty: bool = False) -> str:
    check(
        isinstance(val, str)
        and len(val) <= maxlen
        and "\x00" not in val
        and (empty or val.strip()),
        f"Enter valid text up to {maxlen} characters",
    )
    return val.strip()


def ids(values: Any) -> list[int]:
    check(
        isinstance(values, list)
        and len(values) <= 20000
        and all(type(i) is int and 0 < i < 2**63 for i in values),
        "Invalid ID list",
    )
    return list(dict.fromkeys(values))


def setting(c: sqlite3.Connection, k: str, default: Any = None) -> Any:
    row = c.execute("SELECT value FROM settings WHERE key=?", (k,)).fetchone()
    return json.loads(row[0]) if row else default


def put(c: sqlite3.Connection, k: str, v: Any) -> None:
    c.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (k, dumps(v)))


engine = create_engine(
    URL.create("sqlite", database=str(DB)),
    connect_args={"timeout": 15, "check_same_thread": False},
    pool_pre_ping=True,
    pool_size=10,
)


@event.listens_for(engine, "connect")
def config_connection(c: sqlite3.Connection, _: Any) -> None:
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA busy_timeout=15000")
    c.create_function("fold", 1, norm, deterministic=True)
    from .filters import covers

    c.create_function("covers", 2, covers, deterministic=True)


@contextmanager
def db(write: bool = False) -> Iterator[sqlite3.Connection]:
    pool = engine.raw_connection()
    c = pool.driver_connection
    assert isinstance(c, sqlite3.Connection)
    try:
        c.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield c
        c.commit()
    except BaseException:
        c.rollback()
        raise
    finally:
        pool.close()


def validate_environment() -> None:
    names = {
        "CONFIG_DIR",
        "LIBRARY_DIR",
        "INBOX_DIR",
        "MAX_UPLOAD_MB",
        "SYNC_HOURS",
        "SECURE_COOKIES",
        "ALLOWED_HOSTS",
        "MAX_FONT_MB",
        "MAX_EXPANDED_MB",
        "MAX_ENTRIES",
        "MAX_RATIO",
        "PARSER_WORKERS",
    }
    for key in os.environ:
        if key.startswith("FONTARIUM_") and key.removeprefix("FONTARIUM_") not in names:
            raise ValueError(f"Unknown settings variable {key}")
    if os.getenv("FONTARIUM_SECURE_COOKIES", "false").lower() not in {
        "1",
        "true",
        "yes",
        "0",
        "false",
        "no",
    }:
        raise ValueError("Use true or false for FONTARIUM_SECURE_COOKIES")
    for hostname in os.getenv("FONTARIUM_ALLOWED_HOSTS", "").split(","):
        if hostname.strip() and not re.fullmatch(r"(?:\*\.)?[a-zA-Z0-9._-]+", hostname.strip()):
            raise ValueError(
                "Enter hostnames or IPv4 addresses without ports in FONTARIUM_ALLOWED_HOSTS"
            )
    if API_KEY:
        key_path = Path(os.environ["GOOGLE_FONTS_API_KEY_FILE"])
        if (
            not key_path.is_file()
            or key_path.stat().st_size > 8192
            or not key_path.read_bytes().strip()
        ):
            raise ValueError("The API key file must contain a readable key.")
    if not 1 <= UPLOAD_MB <= 8192 or not 1 <= INTERVAL <= 8760:
        raise ValueError("Invalid upload or sync limits")
    mounts = (CONFIG, LIB, INBOX)
    if any(
        a.is_relative_to(b) for i, a in enumerate(mounts) for j, b in enumerate(mounts) if i != j
    ):
        raise ValueError("Use three separate, non-nested directories")


def init() -> None:
    os.umask(0o077)
    validate_environment()
    for p in (CONFIG, LIB, STAGE, CONFIG / "archives", CONFIG / "previews"):
        p.mkdir(exist_ok=True, parents=True)
        if not os.access(p, os.W_OK):
            raise PermissionError(f"Mount is not writable: {p}")
    with engine.begin() as conn:
        if conn.exec_driver_sql("PRAGMA journal_mode=WAL").scalar() != "wal":
            raise RuntimeError("SQLite WAL required")
        cfg = Config()
        cfg.set_main_option("script_location", str(ROOT / "migrations"))
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
    with db(True) as c:
        if not c.execute("SELECT id FROM users").fetchone():
            if (
                not TOKEN.is_file()
                or TOKEN.is_symlink()
                or not re.fullmatch(rb"[A-Za-z0-9_-]{36}", TOKEN.read_bytes())
            ):
                with tempfile.NamedTemporaryFile(dir=CONFIG, delete=False) as f:
                    f.write(secrets.token_urlsafe(27).encode())
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(f.name, TOKEN)
            print(
                "Set up Fontarium using the one-time token from: docker exec Fontarium python -m app.cli token",
                flush=True,
            )
        else:
            TOKEN.unlink(missing_ok=True)
        for k, v in [
            ("sync_enabled", False),
            ("sync_hours", INTERVAL),
            ("inbox_enabled", False),
        ]:
            if setting(c, k) is None:
                put(c, k, v)
