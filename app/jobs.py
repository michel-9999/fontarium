"""One restartable writer queue shared with inbox scanning and maintenance."""

from __future__ import annotations

import json
import logging
import os
import shutil
import sqlite3
import tempfile
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from . import ingest, maintenance
from .catalog import RIGHTS, store_item
from .core import (
    API_KEY,
    CONFIG,
    INBOX,
    LIB,
    OK,
    STAGE,
    UPLOAD_MB,
    VERSION,
    check,
    db,
    dumps,
    ids,
    now,
    one,
    put,
    setting,
)
from .filters import search_ids

router = APIRouter()
halt = threading.Event()
wake = threading.Event()


def queue(c: sqlite3.Connection, kind: str, params: dict | None = None) -> dict:
    if kind not in ("import", "export"):
        old = c.execute(
            "SELECT id FROM jobs WHERE state IN ('queued','running') AND kind=?",
            (kind,),
        ).fetchone()
        if old:
            return {"id": old[0]}
    jid = c.execute(
        "INSERT INTO jobs(kind,state,phase,params,created) VALUES(?,'queued','Queued',?,?)",
        (kind, dumps(params or {}), now()),
    ).lastrowid
    wake.set()
    return {"id": jid}


def job_data(c: sqlite3.Connection, row: sqlite3.Row) -> dict:
    out = dict(row)
    for k in ("params", "cancel"):
        out.pop(k, None)
    for k in ("details", "errors"):
        out[k] = json.loads(out[k])
    out["review"] = [
        {"id": i, "name": name, "candidates": json.loads(options)}
        for i, name, options in c.execute(
            "SELECT id,json_extract(item,'$.name'),candidates FROM reviews WHERE job_id=?",
            (out["id"],),
        )
    ]
    return out


@router.get("/jobs")
def jobs(limit: int = 30) -> list:
    check(1 <= limit <= 150)
    with db() as c:
        return [
            job_data(c, r)
            for r in c.execute(
                "SELECT * FROM jobs ORDER BY state IN ('running','waiting_for_review','queued') DESC,id DESC LIMIT ?",
                (limit,),
            )
        ]


@router.get("/jobs/{jid}")
def job(jid: int) -> dict:
    with db() as c:
        return job_data(c, one(c, "SELECT * FROM jobs WHERE id=?", (jid,)))


@router.post("/jobs/{jid}/cancel")
def cancel_job(jid: int) -> dict:
    with db(True) as c:
        state = one(c, "SELECT state FROM jobs WHERE id=?", (jid,))[0]
        check(
            state in ("queued", "running", "waiting_for_review"),
            "Job has already finished",
            409,
        )
        if state == "running":
            c.execute("UPDATE jobs SET cancel=1 WHERE id=?", (jid,))
        else:
            c.execute(
                "UPDATE jobs SET state='cancelled',phase='Cancelled',cancel=1,finished=? WHERE id=?",
                (now(), jid),
            )
            c.execute("DELETE FROM reviews WHERE job_id=?", (jid,))
    return OK


@router.post("/jobs/{jid}/retry")
def retry(jid: int) -> dict:
    with db(True) as c:
        r = one(c, "SELECT * FROM jobs WHERE id=?", (jid,))
        check(
            r["state"] in ("cancelled", "failed", "partially_succeeded"),
            "Job is not retryable",
            409,
        )
        args = json.loads(r["params"])
        if r["kind"] == "import":
            check(
                "batch" in args and (STAGE / args["batch"]).is_dir(),
                "Upload staging expired. Please import the files again.",
                409,
            )
        if r["kind"] == "inbox":
            c.execute("UPDATE inbox SET imported=NULL WHERE imported LIKE 'failed:%'")
        return queue(c, r["kind"], args)


@router.post("/imports/{jid}/resolve")
def resolve(jid: int, data: dict) -> dict:
    with db(True) as c:
        r = one(c, "SELECT * FROM jobs WHERE id=? AND state='waiting_for_review'", (jid,))
        review = one(
            c,
            "SELECT * FROM reviews WHERE id=? AND job_id=?",
            (data.get("review_id"), jid),
        )
        target = data["family_id"]
        check(target is None or target in [i["id"] for i in json.loads(review["candidates"])])
        store_item(
            c,
            json.loads(review["item"]),
            jid,
            json.loads(r["params"]).get("rights", {}),
            target,
        )
        c.execute("DELETE FROM reviews WHERE id=?", (review["id"],))
        if not c.execute("SELECT id FROM reviews WHERE job_id=?", (jid,)).fetchone():
            c.execute(
                "UPDATE jobs SET state=?,phase='Review complete',finished=? WHERE id=?",
                (
                    "succeeded" if r["errors"] == "[]" else "partially_succeeded",
                    now(),
                    jid,
                ),
            )
    return OK


def stage_upload(uploads: list[UploadFile], rights: dict) -> dict:
    batch = Path(tempfile.mkdtemp(dir=STAGE, prefix="upload-"))
    try:
        names = []
        total = 0
        for n, file in enumerate(uploads):
            check(
                file.filename and len(file.filename.encode()) <= 1024,
                "Invalid filename",
            )
            with (batch / str(n)).open("xb") as out:
                while raw := file.file.read(1024**2):
                    total += len(raw)
                    check(total <= UPLOAD_MB * 1024**2, "Upload too large", 413)
                    out.write(raw)
            names.append(file.filename)
        with db(True) as c:
            return queue(c, "import", {"batch": batch.name, "names": names, "rights": rights})
    except BaseException:
        shutil.rmtree(batch, ignore_errors=True)
        raise


@router.post("/imports", status_code=202)
async def upload(request: Request) -> dict:
    async with request.form(max_files=5000, max_fields=16, max_part_size=4096) as form:
        files = [f for f in form.getlist("files") if isinstance(f, UploadFile)]
        check(files, "Choose at least one font file or ZIP")
        rights = {k: str(form.get(k, "")).lower() in ("true", "1", "on") for k in RIGHTS}
        return await run_in_threadpool(stage_upload, files, rights)


@router.post("/exports", status_code=202)
def export(data: dict) -> dict:
    with db(True) as c:
        fids = (
            search_ids(c, data["search"], page=False)[0]
            if "search" in data
            else ids(data.get("ids", []))
        )
        pids = ids(data.get("preset_ids", []))
        check(fids or pids, "Select fonts or presets")
        return queue(c, "export", {"ids": fids, "preset_ids": pids})


@router.get("/exports/{jid}/download")
@router.get("/backups/{jid}/download")
def get_archive(jid: int, request: Request) -> FileResponse:
    kind = "export" if "/exports/" in request.url.path else "backup"
    with db() as c:
        one(
            c,
            "SELECT id FROM jobs WHERE kind=? AND id=? AND state IN ('succeeded','partially_succeeded')",
            (kind, jid),
        )
    path = maintenance.archive_path(kind, jid)
    check(path.is_file() and not path.is_symlink(), "Archive no longer available", 404)
    return FileResponse(path, media_type="application/zip", filename=path.name)


@router.post("/providers/google/sync", status_code=202)
def sync() -> dict:
    with db(True) as c:
        put(c, "sync_enabled", True)
        return queue(c, "sync")


def due(c: sqlite3.Connection) -> str | None:
    if not setting(c, "sync_enabled"):
        return None
    last = setting(c, "last_attempt") or setting(c, "last_sync")
    if not last:
        return now()
    return (datetime.fromisoformat(last) + timedelta(hours=setting(c, "sync_hours"))).isoformat()


@router.get("/providers/google/status")
def status() -> dict:
    with db() as c:
        return {
            "last_sync": setting(c, "last_sync"),
            "next_sync": due(c),
            "enabled": setting(c, "sync_enabled"),
            "api_enabled": API_KEY,
        }


def size(p: Path) -> int:
    total = 0
    for root, dirs, files in os.walk(p):
        for f in files:
            try:
                total += (Path(root) / f).lstat().st_size
            except FileNotFoundError:
                pass
    return total


@router.get("/settings")
def get_settings() -> dict:
    with db() as c:
        out = {
            k: setting(c, k) for k in ("sync_hours", "sync_enabled", "inbox_enabled", "last_sync")
        }
        originals = one(c, "SELECT coalesce(sum(size),0) FROM files")[0]
    return {
        **out,
        "api_enabled": API_KEY,
        "max_upload_mb": UPLOAD_MB,
        "version": VERSION,
        "inbox_available": INBOX.is_dir() and os.access(INBOX, os.R_OK),
        "usage": dict(
            originals=originals,
            previews=size(CONFIG / "previews"),
            cache=size(CONFIG / "google.git"),
            staging=size(STAGE),
            free=shutil.disk_usage(LIB).free,
        ),
    }


@router.patch("/settings")
def change_settings(data: dict) -> dict:
    with db(True) as c:
        for k, v in data.items():
            if k == "sync_hours":
                check(
                    type(v) is int and 1 <= v <= 8760,
                    "Sync interval must be 1–8760 hours",
                )
            else:
                check(k in ("sync_enabled", "inbox_enabled") and type(v) is bool)
            if k == "inbox_enabled" and v:
                check(INBOX.is_dir(), "Mount an inbox directory before enabling this.")
            put(c, k, v)
    wake.set()
    return OK


@router.post("/maintenance/{kind}", status_code=202)
def maintain(kind: str) -> dict:
    check(kind in ("integrity", "backup", "inbox", "cleanup"))
    with db(True) as c:
        return queue(c, kind)


def observe() -> list[tuple[Path, str, str]]:
    if not INBOX.is_dir():
        return []
    result = []
    ts = int(time.time())
    for root, dirs, files in os.walk(INBOX):
        dirs[:] = [d for d in dirs if not d.startswith(".") and not (Path(root) / d).is_symlink()]
        for name in sorted(files):
            p = Path(root) / name
            if (
                name.startswith(".")
                or p.suffix.lower() not in ingest.FONT_EXTS | {".zip"}
                or p.is_symlink()
                or not p.is_file()
            ):
                continue
            try:
                st = p.stat()
            except FileNotFoundError:
                continue
            key = str(p.relative_to(INBOX))
            sig = f"{st.st_size}:{st.st_mtime_ns}"
            with db() as c:
                old = c.execute("SELECT * FROM inbox WHERE path=?", (key,)).fetchone()
            if old is None or old["signature"] != sig:
                with db(True) as c:
                    c.execute(
                        "INSERT OR REPLACE INTO inbox VALUES(?,?,?,NULL)",
                        (key, sig, ts),
                    )
            elif ts - old["observed"] >= 10 and old["imported"] not in (
                sig,
                "failed:" + sig,
            ):
                result.append((p, key, sig))
            if len(result) >= 100:
                return result
    return result


def scan(emit: Callable, cancel: Callable) -> None:
    if not INBOX.is_dir():
        raise ValueError("The inbox is not mounted")
    pending = observe()
    if not pending:
        emit({"progress": "Checking for stable files", "total": 0})
        for i in range(11):
            if cancel():
                raise InterruptedError
            time.sleep(1)
        pending = observe()
    for path, key, sig in pending:
        if cancel():
            raise InterruptedError
        failed = False

        def receive(msg: dict) -> None:
            nonlocal failed
            if "error" in msg:
                failed = True
            emit(msg)

        if path.resolve().is_relative_to(INBOX) and not path.is_symlink():
            docs = [
                (x, str(x.relative_to(INBOX)))
                for x in path.parent.iterdir()
                if x.is_file() and not x.is_symlink() and ingest.notice_name(x.name)
            ]
            ingest.local_items(
                [(path, key), *docs] if path.suffix.lower() != ".zip" else [(path, key)],
                receive,
                cancel,
            )
            with db(True) as c:
                c.execute(
                    "UPDATE inbox SET imported=? WHERE path=? AND signature=?",
                    (("failed:" if failed else "") + sig, key, sig),
                )


def cleanup() -> None:
    with db() as c:
        held = {
            json.loads(r[0]).get("batch")
            for r in c.execute(
                "SELECT params FROM jobs WHERE state IN ('queued','running','waiting_for_review')"
            )
        }
    for d, age in [(STAGE, 7), (CONFIG / "previews", 0), (LIB / ".staging", 1)]:
        if d.is_dir():
            for p in d.iterdir():
                if (
                    p.name in held
                    or p.is_symlink()
                    or p.stat().st_mtime > time.time() - age * 86400
                ):
                    continue
                if p.is_file():
                    p.unlink(missing_ok=True)
                elif d == STAGE:
                    shutil.rmtree(p)


def run_job(r: sqlite3.Row) -> None:
    jid = r["id"]
    kind = r["kind"]
    params = json.loads(r["params"])
    errors: list[str] = []
    notes: list[str] = []
    observed = set()
    done = 0
    total = 0
    phase = "Starting"
    state = "succeeded"

    def cancelled() -> bool:
        if halt.is_set():
            return True
        with db() as c:
            return bool(one(c, "SELECT cancel FROM jobs WHERE id=?", (jid,))[0])

    def update() -> None:
        with db(True) as c:
            c.execute(
                "UPDATE jobs SET phase=?,done=?,total=?,errors=?,details=?,heartbeat=? WHERE id=?",
                (
                    phase[:320],
                    done,
                    total,
                    dumps(errors[-150:]),
                    dumps(notes[-80:]),
                    now(),
                    jid,
                ),
            )

    def emit(msg: dict) -> None:
        nonlocal done, phase, total
        if "progress" in msg:
            phase = msg["progress"]
            total = msg.get("total", total)
            observed.update(msg.get("observed", []))
        elif "api" in msg:
            with db(True) as c:
                c.executemany(
                    "UPDATE families SET ranking=? WHERE provider_key=?",
                    ((dumps(v), k) for k, v in msg["api"].items()),
                )
                put(c, "rankings", bool(msg["api"]))
        else:
            done += 1
            if "skipped" in msg or "tick" in msg:
                if done % 32:
                    return
            elif "error" in msg:
                errors.append((str(msg.get("name", "")) + " " + str(msg["error"])).strip()[:420])
            elif "message" in msg:
                notes.append(msg["message"][:400])
            elif "warning" in msg:
                notes.append(msg["warning"][:400])
            else:
                try:
                    with db(True) as c:
                        status = store_item(
                            c, msg, jid, params.get("rights", {}), observed=observed
                        )
                    phase = msg["name"] + " · " + status
                    notes.append(phase[:400])
                except (
                    ValueError,
                    sqlite3.IntegrityError,
                    HTTPException,
                    KeyError,
                ) as ex:
                    errors.append(
                        msg.get("name", "Family") + " could not be cataloged: " + type(ex).__name__
                    )
        update()

    try:
        if kind == "sync":
            from . import google

            with db(True) as c:
                put(c, "last_attempt", now())
                known = dict(
                    c.execute(
                        "SELECT f.provider_key,r.manifest FROM families f JOIN releases r ON r.id=f.latest WHERE f.source='google'"
                    )
                )
            with db() as c:
                pending = c.execute("""SELECT f.provider_key,b.hash,b.size FROM families f
                   JOIN release_files rf ON rf.release_id=f.latest JOIN files b ON b.id=rf.file_id
                   WHERE f.source='google'""").fetchall()
            for key, digest, size_bytes in pending:
                src = ingest.blob_path(digest)
                if src.is_symlink() or not src.is_file() or src.stat().st_size != size_bytes:
                    known.pop(key, None)
            observed_map = google.sync(known, emit, cancelled)
            if cancelled():
                raise InterruptedError
            if not errors and observed_map:
                with db(True) as c:
                    c.execute(
                        "UPDATE families SET missing=provider_key NOT IN(SELECT value FROM json_each(?)) WHERE source='google'",
                        (dumps(list(observed_map)),),
                    )
                    put(c, "last_sync", now())
            if not observed_map:
                errors.append("No complete catalog returned. No sources removed.")
        elif kind == "import":
            paths = [
                (STAGE / params["batch"] / str(n), name) for n, name in enumerate(params["names"])
            ]
            ingest.local_items(paths, emit, cancelled)
        elif kind == "inbox":
            scan(emit, cancelled)
        elif kind in ("backup", "export"):
            target = maintenance.archive_path(kind, jid)
            tmp = target.with_suffix(".partial")
            tmp.unlink(missing_ok=True)
            try:
                if kind == "backup":
                    maintenance.backup(tmp, emit, cancelled)
                else:
                    maintenance.project(tmp, params, emit, cancelled)
                os.replace(tmp, target)
            finally:
                tmp.unlink(missing_ok=True)
        elif kind == "integrity":
            maintenance.integrity(emit, cancelled)
        elif kind == "cleanup":
            cleanup()
        if cancelled():
            raise InterruptedError
        if errors:
            state = "partially_succeeded" if done > len(errors) else "failed"
        with db() as c:
            if c.execute("SELECT id FROM reviews WHERE job_id=?", (jid,)).fetchone():
                state = "waiting_for_review"
    except InterruptedError:
        state = "queued" if halt.is_set() else "cancelled"
    except Exception as ex:
        state = "failed"
        safe = (
            str(ex)[:360]
            if isinstance(ex, (RuntimeError, ValueError))
            else "Check disk space, network connectivity and storage permissions."
        )
        errors.append(type(ex).__name__ + ": " + safe)
        logging.error("Job %s (%s) failed: %s", jid, kind, type(ex).__name__)
    phase = {
        "succeeded": "Completed",
        "cancelled": "Cancelled",
        "failed": "Failed",
        "partially_succeeded": "Completed with errors",
        "waiting_for_review": "Choose a family",
        "queued": "Resuming on startup",
    }[state]
    update()
    with db(True) as c:
        c.execute(
            "UPDATE jobs SET state=?,finished=? WHERE id=?",
            (state, None if state in ("queued", "waiting_for_review") else now(), jid),
        )
        if state == "cancelled":
            c.execute("DELETE FROM reviews WHERE job_id=?", (jid,))
    if kind == "import" and state in ("succeeded", "waiting_for_review"):
        shutil.rmtree(STAGE / params["batch"], ignore_errors=True)


def coordinator() -> None:
    with db(True) as c:
        c.execute(
            "UPDATE jobs SET state=CASE WHEN cancel THEN 'cancelled' ELSE 'queued' END WHERE state='running'"
        )
    next_poll = 0.0
    while not halt.is_set():
        try:
            if time.monotonic() >= next_poll:
                next_poll = time.monotonic() + 30
                with db() as c:
                    inbox = setting(c, "inbox_enabled")
                    due_at = due(c)
                if due_at and due_at <= now():
                    with db(True) as c:
                        queue(c, "sync")
                if inbox and observe():
                    with db(True) as c:
                        queue(c, "inbox")
            with db() as c:
                r = c.execute(
                    "SELECT * FROM jobs WHERE state='queued' ORDER BY id LIMIT 1"
                ).fetchone()
            if r:
                with db(True) as c:
                    claimed = c.execute(
                        "UPDATE jobs SET state='running',phase='Starting',done=0,total=0,heartbeat=? WHERE id=? AND state='queued'",
                        (now(), r["id"]),
                    ).rowcount
                if claimed:
                    run_job(r)
                continue
        except Exception as ex:
            logging.error("Queue could not advance: %s", type(ex).__name__)
        wake.wait(1)
        wake.clear()
