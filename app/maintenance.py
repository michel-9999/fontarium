"""Private owner backups and policy-checked project exports are separate operations."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
import stat
import tempfile
import zipfile
from pathlib import Path
from typing import Callable

from .catalog import blob, summaries
from .core import CONFIG, DB, LIB, VERSION, db, dumps, now, one


def archive_path(kind: str, jid: int) -> Path:
    return CONFIG / "archives" / f"Fontarium-{kind}-{jid}.zip"


def sha(path: Path) -> str:
    if path.is_symlink():
        raise ValueError("Invalid symbolic link")
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def check_cancel(cancel: Callable) -> None:
    if cancel():
        raise InterruptedError


def safe(v: str) -> str:
    return re.sub(r"[^A-Za-z0-9._ -]+", "_", v).strip(". ")[:126] or "Font"


def project(target: Path, params: dict, emit: Callable, cancel: Callable) -> None:
    manifest: dict = {
        "version": VERSION,
        "created": now(),
        "families": [],
        "excluded": [],
        "presets": [],
    }
    css = []
    written = set()
    with zipfile.ZipFile(target, "w", allowZip64=True) as z, db() as c:
        emit({"progress": "Gathering project files", "total": len(params["ids"])})
        for i in params["ids"]:
            check_cancel(cancel)
            f = summaries(c, [i], True)[0]
            shared_denial = c.execute(
                """SELECT 1 FROM release_files a JOIN files b ON b.id=a.file_id
                   JOIN release_files z ON z.file_id=a.file_id JOIN releases r ON r.id=z.release_id
                   JOIN families fam ON fam.active=r.id WHERE a.release_id=? AND b.format IN ('TTC','OTC')
                   AND NOT json_extract(r.permissions,'$.export') LIMIT 1""",
                (f["release_id"],),
            ).fetchone()
            if not f["permissions"]["export"] or shared_denial:
                why = f["name"] + " — redistribution or export permission not confirmed"
                manifest["excluded"].append(why)
                emit({"error": why, "name": "Excluded"})
                continue
            base = f"{safe(f['name'])}-{i}/"
            paths = {}
            for rec in f["files"]:
                h = rec["hash"]
                src = blob(h)
                if sha(src) != h:
                    raise ValueError("Integrity error in original file")
                name = base + str(rec["id"]) + "-" + safe(Path(rec["name"]).name)
                if name not in written:
                    z.write(src, name)
                    written.add(name)
                paths[rec["id"]] = name
                rec["archive_path"] = name
            if f["license_text"]:
                z.writestr(base + "LICENSE-RECORD.txt", f["license_text"])
            for face in f["faces"]:
                face.pop("preview", None)
                if face["format"] in ("TTC", "OTC"):
                    continue
                weight = next(
                    (
                        str(a["min"]) + " " + str(a["max"])
                        for a in face["axes"]
                        if a["tag"] == "wght"
                    ),
                    str(face["weight"]),
                )
                css.append(
                    "@font-face { font-family: "
                    + json.dumps(safe(f["name"]))
                    + "; src: url("
                    + json.dumps(paths[face["file_id"]])
                    + "); font-weight: "
                    + weight
                    + "; font-style: "
                    + ("italic" if face["italic"] else "normal")
                    + "; }"
                )
            f.pop("notes", None)
            f.pop("basis", None)
            z.writestr(base + "metadata.json", dumps(f), compress_type=zipfile.ZIP_DEFLATED)
            manifest["families"].append(
                {
                    "name": f["name"],
                    "id": i,
                    "release": f["release_id"],
                    "directory": base,
                }
            )
            emit({"message": "Included " + f["name"]})
        for pid in params.get("preset_ids", []):
            r = one(c, "SELECT * FROM presets WHERE id=?", (pid,))
            manifest["presets"].append({"name": r["name"], "data": json.loads(r["data"])})
        z.writestr("manifest.json", dumps(manifest), compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("fonts.css", "\n".join(css))
    if not manifest["families"] and not manifest["presets"]:
        raise ValueError("No eligible files were selected")


def snapshot(path: Path) -> None:
    source = sqlite3.connect(DB)
    target = sqlite3.connect(path)
    try:
        source.backup(target)
        target.execute("PRAGMA journal_mode=DELETE")
        target.execute("DELETE FROM sessions")
        target.execute(
            "UPDATE jobs SET state='waiting_for_review' WHERE id IN (SELECT job_id FROM reviews)"
        )
        target.execute("DELETE FROM jobs WHERE state IN ('queued','running')")
        target.execute(
            "UPDATE jobs SET params='{}' WHERE kind='import' AND state!='waiting_for_review'"
        )
        target.commit()
    finally:
        source.close()
        target.close()


def backup(path: Path, emit: Callable, cancel: Callable) -> None:
    with tempfile.TemporaryDirectory(dir=CONFIG) as tmp:
        snap = Path(tmp) / "database.sqlite3"
        snapshot(snap)
        c = sqlite3.connect(snap)
        try:
            records = dict(c.execute("SELECT hash,size FROM files"))
            for (item,) in c.execute("SELECT item FROM reviews"):
                for f in json.loads(item)["files"]:
                    records[f["hash"]] = f["size"]
            revision = one(c, "SELECT version_num FROM alembic_version")[0]
        finally:
            c.close()
        emit({"progress": "Checking and copying originals", "total": len(records)})
        with zipfile.ZipFile(path, "x", allowZip64=True) as z:
            z.write(snap, "database.sqlite3", compress_type=zipfile.ZIP_DEFLATED)
            for h, size in records.items():
                check_cancel(cancel)
                p = blob(h)
                if p.stat().st_size != size or sha(p) != h:
                    raise ValueError("Missing or damaged original " + h)
                z.write(p, "blobs/" + h)
                emit({"tick": True})
            z.writestr(
                "manifest.json",
                dumps(
                    dict(
                        version=VERSION,
                        schema=revision,
                        created=now(),
                        database_sha256=sha(snap),
                        count=len(records),
                        files=records,
                    )
                ),
            )


def restore(archive: Path, verify: bool = False) -> None:
    """Only restore to empty storage. Stage verified originals before installing the database."""
    if not verify and (DB.exists() or (LIB / "blobs").exists()):
        raise ValueError(
            "Choose a fresh config and library directory. Existing data was left alone."
        )
    CONFIG.mkdir(exist_ok=True, parents=True)
    LIB.mkdir(exist_ok=True, parents=True)
    with (
        zipfile.ZipFile(archive) as z,
        tempfile.TemporaryDirectory(dir=CONFIG) as tmp,
        tempfile.TemporaryDirectory(dir=LIB) as stage,
    ):
        if z.getinfo("manifest.json").file_size > 64 * 1024**2:
            raise ValueError("Invalid manifest")
        m = json.loads(z.read("manifest.json"))
        files = m["files"]
        if m["schema"] not in ("0001", "0002") or m["count"] != len(files):
            raise ValueError("Unexpected backup version or file count")
        expected = {"database.sqlite3", "manifest.json"} | {"blobs/" + h for h in files}
        if set(z.namelist()) != expected or len(expected) != len(z.infolist()):
            raise ValueError("Unexpected archive entries")

        def extract(name: str, p: Path, h: str, size: int) -> None:
            inf = z.getinfo(name)
            if stat.S_ISLNK(inf.external_attr >> 16) or inf.file_size > size or inf.flag_bits & 1:
                raise ValueError("Unexpected archive entry")
            with z.open(inf) as src, p.open("xb") as dst:
                shutil.copyfileobj(src, dst, 1024**2)
            if sha(p) != h:
                raise ValueError("Backup checksum mismatch")

        snap = Path(tmp) / "verified.sqlite3"
        extract("database.sqlite3", snap, m["database_sha256"], 32 * 1024**3)
        c = sqlite3.connect(snap)
        try:
            c.execute("PRAGMA trusted_schema=OFF")
            if (
                one(c, "PRAGMA integrity_check")[0] != "ok"
                or c.execute("PRAGMA foreign_key_check").fetchone()
            ):
                raise ValueError("Database integrity failed")
            if one(c, "SELECT version_num FROM alembic_version")[0] != m["schema"]:
                raise ValueError("Schema mismatch")
            if any(files.get(h) != size for h, size in c.execute("SELECT hash,size FROM files")):
                raise ValueError("Manifest missing originals")
        finally:
            c.close()
        root = Path(stage) / "blobs"
        root.mkdir()
        for h, size in files.items():
            if not re.fullmatch("[a-f0-9]{64}", h) or not 0 <= size <= 512 * 1024**2:
                raise ValueError("Invalid file record")
            dst = root / "sha256" / h[:2] / h
            dst.parent.mkdir(parents=True, exist_ok=True)
            extract("blobs/" + h, dst, h, size)
            if dst.stat().st_size != size:
                raise ValueError("Original size mismatch")
            if verify:
                dst.unlink()
        if not verify:
            if DB.exists() or (LIB / "blobs").exists():
                raise ValueError("Target changed during restore")
            root.rename(LIB / "blobs")
            snap.rename(DB)


def integrity(emit: Callable, cancel: Callable) -> None:
    with db() as c:
        if (
            one(c, "PRAGMA integrity_check")[0] != "ok"
            or c.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise ValueError("Database integrity check failed")
        if c.execute("SELECT id FROM families EXCEPT SELECT rowid FROM search").fetchone():
            emit({"error": "Search index missing rows"})
        files = {k: v for k, v in c.execute("SELECT hash,size FROM files")}
        for row in c.execute("SELECT item FROM reviews"):
            for f in json.loads(row[0])["files"]:
                files[f["hash"]] = f["size"]
    emit({"progress": "Verifying originals", "total": len(files)})
    for h, size in files.items():
        check_cancel(cancel)
        path = blob(h)
        if not path.is_file() or path.stat().st_size != size or sha(path) != h:
            emit({"error": "Missing or altered original " + h})
        else:
            emit({"tick": True})
    for path in (LIB / "blobs" / "sha256").glob("*/*"):
        if path.name not in files:
            emit({"error": "Unreferenced original " + path.name})
