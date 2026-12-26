from __future__ import annotations

import fcntl
import logging
import os
import sqlite3
import tempfile
import threading
from contextlib import asynccontextmanager
from typing import AsyncIterator
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from starlette.datastructures import Headers
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from . import core, http, jobs
from .core import CONFIG, OK, ROOT, STAGE, db

DIST = ROOT / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    CONFIG.mkdir(exist_ok=True, parents=True)
    with (CONFIG / "coordinator.lock").open("a") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("Another Fontarium process is using this configuration") from exc
        core.init()
        old_tmp = tempfile.tempdir
        tempfile.tempdir = str(STAGE)
        jobs.halt.clear()
        runner = threading.Thread(target=jobs.coordinator, daemon=True, name="fontarium-jobs")
        runner.start()
        try:
            yield
        finally:
            jobs.halt.set()
            jobs.wake.set()
            runner.join(timeout=20)
            tempfile.tempdir = old_tmp
            core.engine.dispose()


app = FastAPI(
    title="Fontarium",
    version=core.VERSION,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    lifespan=lifespan,
)
app.include_router(http.public, prefix="/api/v1")
for r in (http.private, jobs.router):
    app.include_router(r, prefix="/api/v1", dependencies=[Depends(http.require_user)])


def error(code: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=code)


@app.exception_handler(RequestValidationError)
async def bad_request(_, exc: Exception) -> JSONResponse:
    return error(422, "Invalid request body or parameters")


@app.exception_handler(sqlite3.IntegrityError)
async def conflict(_, exc: Exception) -> JSONResponse:
    return error(409, "This name is in use, or a linked item has changed.")


@app.exception_handler(ValueError)
@app.exception_handler(OverflowError)
@app.exception_handler(KeyError)
@app.exception_handler(TypeError)
async def invalid(_, exc: Exception) -> JSONResponse:
    return error(422, "Check the submitted values and try again.")


@app.exception_handler(OSError)
async def storage(_, exc: Exception) -> JSONResponse:
    return error(503, "Storage unavailable. Check the mounts and free space.")


@app.exception_handler(sqlite3.OperationalError)
async def sql_error(_, exc: Exception) -> JSONResponse:
    logging.error("Database operation failed: %s", type(exc).__name__)
    return error(503, "Database unavailable. Check the configuration mount.")


@app.get("/healthz")
def live() -> dict:
    return OK


@app.get("/readyz")
def ready() -> dict:
    with db() as c:
        c.execute("SELECT id FROM users").fetchone()
    if (
        not all(os.access(d, os.R_OK | os.W_OK) for d in (CONFIG, core.LIB, STAGE))
        or not (DIST / "index.html").is_file()
    ):
        raise HTTPException(503, "Not ready")
    return OK


@app.get("/api/v1/openapi.json", dependencies=[Depends(http.require_user)])
def schema() -> dict:
    return app.openapi()


@app.get("/{subpath:path}")
def spa(subpath: str) -> FileResponse:
    if subpath.startswith("api/"):
        raise HTTPException(404, "Unknown API resource")
    target = (DIST / subpath).resolve()
    if not target.is_relative_to(DIST.resolve()):
        raise HTTPException(404)
    if not target.is_file():
        if target.suffix:
            raise HTTPException(404)
        target = DIST / "index.html"
    if not target.is_file():
        raise HTTPException(503, "Build the web client")
    return FileResponse(
        target,
        headers={
            "Cache-Control": "no-cache" if target.name == "index.html" else "private, max-age=86400"
        },
    )


class Limits:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        is_api = scope["path"].startswith("/api/")
        if scope["method"] not in ("GET", "HEAD", "OPTIONS"):
            origin = headers.get("origin")
            if (
                headers.get("x-fontarium") != "1"
                or (
                    origin
                    and (
                        origin == "null"
                        or urlsplit(origin).netloc.casefold() != headers.get("host", "").casefold()
                    )
                )
                or headers.get("sec-fetch-site", "same-origin") == "cross-site"
            ):
                return await error(403, "Request must originate from Fontarium")(
                    scope, receive, send
                )
        max_size = (core.UPLOAD_MB + 4 if scope["path"] == "/api/v1/imports" else 9) * 1024**2
        content_length = headers.get("content-length", "0")
        if (
            not content_length.isdigit()
            or len(content_length) > 12
            or int(content_length) > max_size
        ):
            return await error(413, "Request exceeds configured size limit")(scope, receive, send)
        n = 0

        async def limited() -> Message:
            nonlocal n
            msg = await receive()
            n += len(msg.get("body", b""))
            if n > max_size:
                raise HTTPException(413, "Request too large")
            return msg

        async def secured(event: Message) -> None:
            if event["type"] == "http.response.start":
                h = event.setdefault("headers", [])
                h.extend(
                    [
                        (b"x-frame-options", b"DENY"),
                        (b"x-content-type-options", b"nosniff"),
                        (b"referrer-policy", b"no-referrer"),
                        (
                            b"content-security-policy",
                            b"default-src 'self'; connect-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; font-src 'self' data: blob:; object-src 'none'; script-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
                        ),
                    ]
                )
                if is_api and not any(k == b"cache-control" for k, v in h):
                    h.append((b"cache-control", b"private, no-store"))
            await send(event)

        await self.app(scope, limited, secured)


app.add_middleware(Limits)
allowed = [v.strip() for v in os.environ.get("FONTARIUM_ALLOWED_HOSTS", "").split(",") if v.strip()]
if allowed:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed + ["localhost", "127.0.0.1"])
