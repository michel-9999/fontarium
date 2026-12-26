"""Bounded local/archive ingestion, immutable storage, and isolated font inspection."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import zipfile
import zlib
from collections import defaultdict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO

Item = dict[str, Any]
Emit = Callable[[Item], Any]
Cancel = Callable[[], bool]
MB = 1024**2
FONT_EXTS = {".ttf", ".otf", ".ttc", ".otc", ".woff", ".woff2"}
MIME = {
    "TTF": "font/ttf",
    "OTF": "font/otf",
    "WOFF": "font/woff",
    "WOFF2": "font/woff2",
}
NOTICE_BYTES = 2 * MB
MAX_FONT = int(os.getenv("FONTARIUM_MAX_FONT_MB", "100")) * MB
MAX_EXPANDED = int(os.getenv("FONTARIUM_MAX_EXPANDED_MB", "2048")) * MB
MAX_ARCHIVE = int(os.getenv("FONTARIUM_MAX_UPLOAD_MB", "512")) * MB
MAX_ENTRIES = int(os.getenv("FONTARIUM_MAX_ENTRIES", "5000"))
MAX_RATIO = int(os.getenv("FONTARIUM_MAX_RATIO", "100"))
if not (
    0 < MAX_FONT <= 512 * MB
    and 0 < MAX_EXPANDED <= 32768 * MB
    and 0 < MAX_ENTRIES <= 20000
    and 0 < MAX_RATIO <= 10000
):
    raise ValueError("Invalid archive or font limits")
WORKERS = int(os.getenv("FONTARIUM_PARSER_WORKERS", "2"))
if not 1 <= WORKERS <= 8:
    raise ValueError("Parser workers must be between 1 and 8")
_worker_slots = threading.BoundedSemaphore(WORKERS)
_blob_lock = threading.Lock()
_preview_lock = threading.Lock()


def config_path() -> Path:
    return Path(os.environ.get("FONTARIUM_CONFIG_DIR", "/config"))


def library_path() -> Path:
    return Path(os.environ.get("FONTARIUM_LIBRARY_DIR", "/library"))


def blob_path(digest: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError("Invalid file digest")
    return library_path() / "blobs" / "sha256" / digest[:2] / digest


def safe_relative(name: str) -> str:
    """Preserve original relative names as metadata only. Never extract by name."""
    if (
        not name
        or len(name.encode("utf-8", "replace")) > 1024
        or any(ord(c) < 32 or c in "\\:" for c in name)
        or any(part in {"", ".", ".."} for part in name.split("/"))
    ):
        raise ValueError("Unsafe path or invalid filename")
    return name


@contextmanager
def _staged(path: Path, name: str, role: str) -> Iterator[tuple[Path, Item]]:
    """Inspect precisely the immutable bytes hashed, including for changing inbox files."""
    name = safe_relative(name)
    if path.is_symlink() or not path.is_file():
        raise ValueError("Invalid source file")
    limit = MAX_FONT if role == "font" else NOTICE_BYTES
    stage = library_path() / ".staging"
    stage.mkdir(exist_ok=True, parents=True)
    total = 0
    digest = hashlib.sha256()
    with tempfile.TemporaryDirectory(dir=stage) as folder:
        tmp = Path(folder) / "original"
        with (
            tmp.open("xb") as dest,
            os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as src,
        ):
            before = os.fstat(src.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise ValueError("Unsupported source file")
            while chunk := src.read(MB):
                total += len(chunk)
                if total > limit:
                    raise ValueError("File exceeds size limit")
                digest.update(chunk)
                dest.write(chunk)
            after = os.fstat(src.fileno())
            if before.st_mtime_ns != after.st_mtime_ns or before.st_size != total:
                raise ValueError("Source changed during import. Please retry.")
            dest.flush()
            os.fsync(dest.fileno())
        yield (
            tmp,
            {"hash": digest.hexdigest(), "name": name, "size": total, "role": role},
        )


def _publish(temp: Path, record: Item) -> None:
    key = record["hash"]
    out = blob_path(key)
    with _blob_lock:
        out.parent.mkdir(exist_ok=True, parents=True)
        if out.is_symlink():
            raise ValueError("Refusing to follow storage link")
        if out.exists():
            with out.open("rb") as old:
                if hashlib.file_digest(old, "sha256").hexdigest() != key:
                    raise ValueError("Stored original failed verification. Run an integrity check")
        else:
            os.replace(temp, out)


def install(path: Path, name: str, fmt: str, role: str = "font") -> Item:
    with _staged(path, name, role) as (temp, record):
        record["format"] = fmt
        _publish(temp, record)
        return record


def check_cancelled(cancelled: Cancel) -> None:
    if cancelled():
        raise InterruptedError("Import interrupted")


def _worker(src: Path, output: BinaryIO, mode: str, index: int, cancelled: Cancel) -> None:
    if src.is_symlink() or not src.is_file() or not 1 <= src.stat().st_size <= MAX_FONT:
        raise ValueError("Missing or oversize font")
    limit = 16 * MB if mode == "inspect" else MAX_FONT
    with _worker_slots, src.open("rb") as stream:
        args = [
            sys.executable,
            "-IB",
            str(Path(__file__).with_name("fontworker.py").absolute()),
            mode,
            str(index),
            str(limit),
        ]
        with subprocess.Popen(
            args,
            stdin=stream,
            stdout=output,
            stderr=subprocess.DEVNULL,
            env={"LANG": "C.UTF-8"},
            cwd="/",
            close_fds=True,
        ) as proc:
            try:
                deadline = time.monotonic() + 50
                while proc.poll() is None:
                    check_cancelled(cancelled)
                    if time.monotonic() >= deadline:
                        raise ValueError("Font processing timeout")
                    try:
                        proc.wait(timeout=0.25)
                    except subprocess.TimeoutExpired:
                        pass
                if proc.returncode or not 0 < output.seek(0, 2) <= limit:
                    raise ValueError(
                        "Unsupported or damaged font, or parser resource limit reached"
                    )
                output.seek(0)
            finally:
                if proc.poll() is None:
                    proc.kill()


def inspect(path: Path, name: str, cancelled: Cancel) -> tuple[Item, list[Item]]:
    with _staged(path, name, "font") as (tmp, file), tempfile.TemporaryFile() as output:
        _worker(tmp, output, "inspect", 0, cancelled)
        data = json.load(output)
        file["format"] = data["format"]
        _publish(tmp, file)
    for face in data["faces"]:
        face["hash"] = file["hash"]
    return file, data["faces"]


def preview(digest: str, index: int, fmt: str, allow_conversion: bool) -> tuple[Path, str]:
    """The API checks viewing rights before calling, even for cached previews."""
    path = blob_path(digest)
    if path.is_symlink() or not path.is_file():
        raise FileNotFoundError("Missing original")
    if fmt in MIME:
        return path, MIME[fmt]
    if fmt not in ("TTC", "OTC") or not 0 <= index < 256:
        raise ValueError("Unknown format or face index")
    if not allow_conversion:
        raise PermissionError("Collection previews need conversion rights")
    directory = config_path() / "previews"
    directory.mkdir(exist_ok=True, parents=True)
    output = directory / f"{digest}-{index}-fonttools4.61.1-p1.woff2"
    with _preview_lock:
        if not output.is_file() or output.stat().st_size < 48:
            with tempfile.TemporaryDirectory(dir=directory) as folder:
                tmp = Path(folder) / "preview"
                with tmp.open("w+b") as f:
                    _worker(path, f, "preview", index, lambda: False)
                    if f.read(4) != b"wOF2":
                        raise ValueError("Failed to build preview")
                os.replace(tmp, output)
    return output, MIME["WOFF2"]


def notice_name(name: str) -> bool:
    base = PurePosixPath(name).name.casefold()
    return base.startswith(
        (
            "ofl",
            "ufl",
            "license",
            "licence",
            "copyright",
            "notice",
            "readme",
            "fontlog",
            "eula",
            "trademark",
            "copying",
            "apache",
        )
    ) and PurePosixPath(base).suffix in ("", ".txt", ".md")


def notices(paths: list[tuple[Path, str]]) -> tuple[list[Item], str]:
    if len(paths) > 48:
        raise ValueError("Too many license documents")
    records, chunks = [], []
    total = 0
    for p, name in paths:
        total += p.stat().st_size
        if total > NOTICE_BYTES:
            raise ValueError("License documents exceed size limit")
        record = install(p, name, "TXT", "license")
        records.append(record)
        text = (
            blob_path(record["hash"]).read_bytes().decode("utf-8-sig", "replace").replace("\0", "")
        )
        chunks.append(name + "\n\n" + text.strip())
    return records, "\n\n".join(chunks)


def local_category(meta: Item) -> str:
    """Use explicit foundry classification, leaving unspecified fonts for manual curation."""
    if meta["monospaced"]:
        return "Monospace"
    family_class = meta["os2_family_class"]
    if family_class in (1, 2, 3, 4, 5, 7):
        return "Serif"
    if family_class in (8, 9, 10):
        return {8: "Sans serif", 9: "Display", 10: "Handwriting"}[family_class]
    family, serif = meta["panose_family"], meta["panose_serif"]
    if family == 2:
        if 2 <= serif <= 10:
            return "Serif"
        if 11 <= serif <= 13:
            return "Sans serif"
    return {3: "Handwriting", 4: "Display"}.get(family, "Unknown")


def _personal(path: Path, name: str, docs: tuple[list[Item], str], cancelled: Cancel) -> list[Item]:
    record, faces = inspect(path, name, cancelled)
    groups: dict[tuple[str, str], list[Item]] = defaultdict(list)
    for face in faces:
        groups[face["family"], face["metadata"]["foundry"]].append(face)
    items = []
    for (family, foundry), family_faces in groups.items():
        meta = family_faces[0]["metadata"]
        files = [record, *docs[0]]
        fingerprint = [
            family,
            foundry,
            [f["index"] for f in family_faces],
            sorted({f["hash"] for f in files}),
        ]
        items.append(
            {
                "name": family,
                "source": "local",
                "key": "",
                "revision": "",
                "manifest": hashlib.sha256(json.dumps(fingerprint).encode()).hexdigest(),
                "category": local_category(meta),
                "designer": meta["designer"],
                "foundry": foundry,
                "description": meta["description"],
                "version": meta["version"] or str(meta["revision"]),
                "license": "Unknown",
                "license_text": docs[1] or meta["license_text"],
                "license_url": meta["license_url"],
                "metadata": {"fonttools": meta["fonttools"], "original_filename": name},
                "files": files,
                "faces": family_faces,
            }
        )
    return items


@contextmanager
def _archive(path: Path, cancelled: Cancel) -> Iterator[list[tuple[Path, str]]]:
    """Check all entry headers and bytes before publishing the first item."""
    if path.stat().st_size > MAX_ARCHIVE:
        raise ValueError("Archive exceeds upload limit")
    stage = config_path() / "staging"
    stage.mkdir(exist_ok=True, parents=True)
    with path.open("rb") as stream, tempfile.TemporaryDirectory(dir=stage) as tmp:
        # ZipFile materializes a Python object per entry. Check counts first,
        # including a central-directory byte cap for deliberately false counts.
        end = zipfile._EndRecData(stream)  # type: ignore[attr-defined]
        if not end or end[4] > MAX_ENTRIES or end[5] > min(MAX_ENTRIES * 2048, 24 * MB):
            raise ValueError("Invalid or oversized ZIP directory")
        stream.seek(0)
        files: list[tuple[Path, str]] = []
        total = 0
        seen: set[str] = set()
        with zipfile.ZipFile(stream) as z:
            if len(z.infolist()) > MAX_ENTRIES:
                raise ValueError("Too many ZIP entries")
            for n, record in enumerate(z.infolist()):
                check_cancelled(cancelled)
                if record.orig_filename != record.filename:
                    raise ValueError("Invalid ZIP filename")
                name = safe_relative(record.filename.removesuffix("/"))
                identity = unicodedata.normalize("NFC", name).casefold()
                kind = stat.S_IFMT(record.external_attr >> 16)
                if (
                    kind not in (0, stat.S_IFDIR if record.is_dir() else stat.S_IFREG)
                    or identity in seen
                    or record.flag_bits & 1
                ):
                    raise ValueError("Unsafe, encrypted or duplicate ZIP entry")
                seen.add(identity)
                if record.is_dir():
                    continue
                if record.compress_type not in (
                    zipfile.ZIP_STORED,
                    zipfile.ZIP_DEFLATED,
                ):
                    raise ValueError("Use a stored or Deflate-compressed ZIP")
                ext = PurePosixPath(name).suffix.lower()
                if ext in (".zip", ".rar", ".7z", ".tar", ".gz", ".xz", ".bz2"):
                    raise ValueError("Nested archive rejected")
                limit = NOTICE_BYTES if notice_name(name) else MAX_FONT
                if (
                    record.file_size > limit
                    or total + record.file_size > MAX_EXPANDED
                    or record.file_size > MAX_RATIO * max(1, record.compress_size)
                ):
                    raise ValueError("ZIP expansion limit exceeded")
                target = Path(tmp) / str(n)
                with z.open(record) as source, target.open("xb") as dest:
                    written = 0
                    while data := source.read(MB):
                        if not written and data.startswith((b"PK\x03\x04", b"PK\x05\x06")):
                            raise ValueError("Nested ZIP rejected")
                        written += len(data)
                        total += len(data)
                        if (
                            written > min(record.file_size, limit)
                            or total > MAX_EXPANDED
                            or written > MAX_RATIO * max(1, record.compress_size)
                        ):
                            raise ValueError("ZIP expansion limit exceeded")
                        dest.write(data)
                if written != record.file_size:
                    raise ValueError("Truncated ZIP entry")
                if ext in FONT_EXTS or notice_name(name):
                    files.append((target, name))
        if not any(PurePosixPath(n).suffix.lower() in FONT_EXTS for _, n in files):
            raise ValueError("No supported font files in ZIP")
        yield files


def _group(paths: list[tuple[Path, str]], emit: Emit, cancelled: Cancel) -> None:
    docs = [(p, n) for p, n in paths if notice_name(n)]
    memo: dict[PurePosixPath, tuple[list[Item], str]] = {}
    for path, name in paths:
        check_cancelled(cancelled)
        if notice_name(name):
            continue
        try:
            safe_relative(name)
            item = PurePosixPath(name)
            if item.suffix.lower() not in FONT_EXTS:
                raise ValueError("Unsupported font format")
            if item.parent not in memo:
                # A nested family receives its ancestors' notices, never those
                # from a sibling directory or another uploaded ZIP.
                memo[item.parent] = notices(
                    [(p, n) for p, n in docs if PurePosixPath(n).parent in item.parents]
                )
            output = _personal(path, name, memo[item.parent], cancelled)
        except InterruptedError:
            raise
        except ValueError as exc:
            emit({"name": name, "error": str(exc)[:240]})
            continue
        except OSError:
            emit(
                {
                    "name": name,
                    "error": "Cannot read source or store original. Check storage.",
                }
            )
            continue
        for record in output:
            emit(record)


def local_items(paths: list[tuple[Path, str]], emit: Emit, cancelled: Cancel) -> None:
    """Inspect an upload batch, ZIPs in independent scopes, one event per family/file."""
    loose = []
    for path, name in paths:
        path = Path(path)
        check_cancelled(cancelled)
        if path.is_symlink() or not path.is_file():
            emit({"name": name, "error": "Missing source or unsupported link"})
        elif name.lower().endswith(".zip"):
            try:
                safe_relative(name)
                with _archive(path, cancelled) as files:
                    _group(files, emit, cancelled)
            except InterruptedError:
                raise
            except (
                zipfile.BadZipFile,
                OSError,
                RuntimeError,
                EOFError,
                NotImplementedError,
                zlib.error,
            ):
                emit(
                    {
                        "name": name,
                        "error": "Cannot open archive. Check ZIP and available storage.",
                    }
                )
            except ValueError as exc:
                emit({"name": name, "error": str(exc)[:240]})
        else:
            loose.append((path, name))
    if loose and all(notice_name(n) for _, n in loose):
        emit(
            {
                "name": loose[0][1],
                "error": "Upload license files with the matching fonts",
            }
        )
    _group(loose, emit, cancelled)
