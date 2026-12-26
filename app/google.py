"""Incremental, pinned Google Fonts mirror. No checkout or execution of repo content."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
from html.parser import HTMLParser
from importlib.metadata import version
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO

import httpx
from gfmetadata import FamilyProto
from google.protobuf import json_format, text_format

from . import ingest as io
from .ingest import Cancel, Emit, Item, check_cancelled

REPO = "https://github.com/google/fonts.git"
API = "https://www.googleapis.com/webfonts/v1/webfonts"
ROOTS = ("ofl", "apache", "ufl")
LICENSES = {
    "ofl": (
        "OFL",
        "OFL-1.1",
        "sil open font license",
        "version 1.1",
        "permission is hereby granted",
    ),
    "apache": (
        "APACHE2",
        "Apache-2.0",
        "apache license",
        "version 2.0",
        "redistribution",
    ),
    "ufl": ("UFL", "UFL-1.0", "ubuntu font licence", "version 1.0", "permission"),
}
CATEGORIES = {
    "SANS_SERIF": "Sans serif",
    "MONOSPACE": "Monospace",
    "SERIF": "Serif",
    "DISPLAY": "Display",
    "HANDWRITING": "Handwriting",
}
CATALOG_FIELDS = ("version", "lastModified", "variants", "subsets", "category", "axes")
SCHEMA = "gfmetadata " + version("gfmetadata")


class _PlainText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "iframe", "template"}:
            self.hidden += 1
        if tag in {"p", "br", "li", "div", "h1", "h2"}:
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "iframe", "template"}:
            self.hidden = max(0, self.hidden - 1)
        if tag in {"p", "li", "div"}:
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.parts.append(data)


def _description(raw: str) -> str:
    parser = _PlainText()
    parser.feed(raw)
    parser.close()
    return " ".join("".join(parser.parts).split())[:65536]


def _git(
    repo: Path,
    args: list[str],
    cancelled: Cancel,
    *,
    inputs: bytes = b"",
    timeout: float = 120,
    out: BinaryIO | None = None,
    network: bool = False,
) -> bytes:
    """Never use a shell, follow redirects, or interpolate catalog paths in Git options."""
    command = [
        "git",
        "-c",
        "core.hooksPath=/dev/null",
        "-c",
        "credential.helper=",
        "-c",
        "protocol.ext.allow=never",
        "-c",
        "http.followRedirects=false",
        "-c",
        "http.lowSpeedLimit=128",
        "-c",
        "http.lowSpeedTime=90",
        "-c",
        "maintenance.auto=false",
        "-c",
        "gc.auto=0",
        "-c",
        "fetch.negotiationAlgorithm=noop",
        "--git-dir=" + str(repo),
        *args,
    ]
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        in (
            "PATH",
            "GIT_SSL_CAINFO",
            "SSL_CERT_FILE",
            "HTTPS_PROXY",
            "HTTP_PROXY",
            "NO_PROXY",
            "https_proxy",
            "http_proxy",
            "no_proxy",
        )
    }
    env.update(
        {
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_NO_LAZY_FETCH": "1",
            "LANG": "C.UTF-8",
        }
    )
    attempts = 3 if network else 1
    for attempt in range(attempts):
        if attempt:
            for _ in range(10 * 2**attempt):
                check_cancelled(cancelled)
                time.sleep(0.1)
        check_cancelled(cancelled)
        with tempfile.TemporaryFile() as temp, tempfile.TemporaryFile() as stdin:
            stdin.write(inputs)
            stdin.seek(0)
            target = out if out is not None else temp
            with subprocess.Popen(
                command,
                env=env,
                stdin=stdin,
                stdout=target,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            ) as proc:
                deadline = time.monotonic() + timeout
                try:
                    while True:
                        try:
                            code = proc.wait(timeout=0.5)
                            break
                        except subprocess.TimeoutExpired:
                            check_cancelled(cancelled)
                            if time.monotonic() > deadline:
                                code = -1
                                break
                finally:
                    if proc.poll() is None:
                        try:
                            os.killpg(proc.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                if code == 0:
                    if out is not None:
                        out.seek(0)
                        return b""
                    if temp.tell() > 32 * io.MB:
                        raise ValueError("Unexpected Git index size")
                    temp.seek(0)
                    return temp.read()
    if network:
        raise RuntimeError(
            "Google Fonts fetch failed. Check internet access, GitHub, TLS and free space."
        )
    raise RuntimeError("Cannot read Google Fonts cache. Verify storage and retry.")


def _catalog(
    repo: Path, cancelled: Cancel, fixture: Path | None
) -> tuple[str, dict[str, dict[str, str]]]:
    remote = REPO if fixture is None else fixture.resolve().as_uri()
    if not (repo / "HEAD").exists():
        _git(repo, ["init", "--bare", "--quiet"], cancelled)
    # Set these on every run so a stale cache can't redirect future syncs.
    for key, value in (
        ("remote.origin.url", remote),
        ("remote.origin.promisor", "true"),
        ("remote.origin.partialclonefilter", "blob:none"),
    ):
        _git(repo, ["config", "--local", "--replace-all", key, value], cancelled)
    _git(
        repo,
        [
            "fetch",
            "--quiet",
            "--depth=1",
            "--no-tags",
            "--no-recurse-submodules",
            "--filter=blob:none",
            "origin",
            "+refs/heads/main:refs/fontarium/snapshot",
        ],
        cancelled,
        timeout=600,
        network=True,
    )
    commit = (
        _git(
            repo,
            ["rev-parse", "--verify", "refs/fontarium/snapshot^{commit}"],
            cancelled,
        )
        .decode()
        .strip()
    )
    tree = _git(repo, ["ls-tree", "-r", "-z", commit, "--", *ROOTS], cancelled)
    groups: dict[str, dict[str, str]] = {}
    for entry in tree.split(b"\0"):
        if not entry:
            continue
        attributes, raw_name = entry.split(b"\t", 1)
        mode, kind, oid = attributes.decode("ascii").split()
        parts = raw_name.decode("utf-8").split("/", 2)
        if len(parts) != 3:
            continue
        root, family, name = parts
        if not (
            name in {"METADATA.pb", "DESCRIPTION.en_us.html"}
            or PurePosixPath(name).suffix.lower() in io.FONT_EXTS
            or io.notice_name(name)
        ):
            continue
        io.safe_relative(root + "/" + family + "/" + name)
        if mode not in {"100644", "100755"} or kind != "blob":
            raise ValueError("Unsafe object in source catalog")
        groups.setdefault(root + "/" + family, {})[name] = oid
    families = {
        k: g
        for k, g in groups.items()
        if "METADATA.pb" in g or any(PurePosixPath(f).suffix.lower() in io.FONT_EXTS for f in g)
    }
    if not families or not any("METADATA.pb" in g for g in families.values()):
        raise RuntimeError("Empty or incomplete Google Fonts tree")
    return commit, dict(sorted(families.items()))


def _fetch(repo: Path, wanted: set[str], have: set[str], cancelled: Cancel) -> None:
    """Fetch only missing objects in one Git upload-pack request per batch."""
    missing = sorted(wanted - have)
    if missing:
        _git(
            repo,
            [
                "fetch",
                "--quiet",
                "--no-tags",
                "--no-write-fetch-head",
                "--no-recurse-submodules",
                "--filter=blob:none",
                "--stdin",
                "origin",
            ],
            cancelled,
            inputs=("\n".join(missing) + "\n").encode(),
            timeout=1200,
            network=True,
        )
        have.update(missing)


def _files(repo: Path, entries: dict[str, str], folder: Path, cancelled: Cancel) -> dict[str, Path]:
    """Materialize by object ID into numbered files, never by upstream filename."""
    request = ("\n".join(entries.values()) + "\n").encode("ascii")
    sizes = _git(repo, ["cat-file", "--batch-check"], cancelled, inputs=request).splitlines()
    total = 0
    for (name, oid), header in zip(entries.items(), sizes, strict=True):
        fields = header.decode("ascii").split()
        if len(fields) != 3 or fields[:2] != [oid, "blob"]:
            raise ValueError("Source file unavailable")
        size = int(fields[-1])
        total += size
        if total > io.MAX_EXPANDED or size > (
            io.MAX_FONT if PurePosixPath(name).suffix.lower() in io.FONT_EXTS else io.NOTICE_BYTES
        ):
            raise ValueError("Upstream family exceeds import limits")
    result = {}
    with tempfile.TemporaryFile(dir=folder) as packet:
        _git(repo, ["cat-file", "--batch"], cancelled, inputs=request, out=packet)
        for i, (name, oid) in enumerate(entries.items()):
            header = packet.readline(128).strip()
            if header != sizes[i]:
                raise ValueError("Unexpected Git object")
            target = folder / str(i)
            with target.open("xb") as dest:
                remaining = int(header.split()[-1])
                while remaining:
                    data = packet.read(min(io.MB, remaining))
                    if not data:
                        raise ValueError("Truncated source file")
                    dest.write(data)
                    remaining -= len(data)
            if packet.read(1) != b"\n":
                raise ValueError("Invalid Git packet")
            result[name] = target
    return result


def _family(
    group: dict[str, Path], key: str, commit: str, manifest: str, cancelled: Cancel
) -> Item:
    proto = FamilyProto()
    raw = ""
    if "METADATA.pb" in group:
        raw = group["METADATA.pb"].read_text("utf-8-sig")
        text_format.Parse(raw, proto, allow_unknown_field=True)
        if not proto.name.strip() or not proto.fonts:
            raise ValueError("Incomplete METADATA.pb")
        if any(io.safe_relative(f.filename) not in group for f in proto.fonts):
            raise ValueError("File referenced by METADATA.pb missing from this revision")
    fonts = [n for n in group if PurePosixPath(n).suffix.lower() in io.FONT_EXTS]
    if not fonts or any(f.filename not in fonts for f in proto.fonts):
        raise ValueError("Missing supported font binary")
    files, faces = [], []
    for name in fonts:
        check_cancelled(cancelled)
        record, parsed = io.inspect(group[name], name, cancelled)
        files.append(record)
        faces.extend(parsed)
    notice_files, text = io.notices([(p, n) for n, p in group.items() if io.notice_name(n)])
    files.extend(notice_files)
    declared, identifier, *keywords = LICENSES[key.split("/", 1)[0]]
    normalized_text = " ".join(text.lower().split())
    if (
        proto.license != declared
        or not all(word in normalized_text for word in keywords)
        or any(int(f["fsType"]) & 0x20E for f in faces)
    ):
        identifier = "Unknown"
    details = faces[0]["metadata"]
    description = ""
    if "DESCRIPTION.en_us.html" in group:
        description = _description(
            group["DESCRIPTION.en_us.html"].read_text("utf-8", errors="replace")
        )
    metadata = {
        "provider": "google/fonts",
        "source_path": key,
        "commit": commit,
        "schema": SCHEMA,
        "raw": raw,
        "declared": json_format.MessageToDict(proto, preserving_proto_field_name=True),
        "fonttools": details["fonttools"],
        "catalogued": bool(raw),
    }
    return {
        "name": proto.name.strip() or faces[0]["family"],
        "source": "google",
        "key": key,
        "revision": commit,
        "manifest": manifest,
        "category": CATEGORIES.get(proto.category[-1], "Unknown") if proto.category else "Unknown",
        "designer": proto.designer or details["designer"],
        "foundry": details["foundry"],
        "description": description or details["description"],
        "version": details["version"] or str(details["revision"]),
        "license": identifier,
        "license_text": text,
        "license_url": details["license_url"],
        "metadata": metadata,
        "files": files,
        "faces": faces,
    }


def _api(names: dict[str, str], emit: Emit, cancelled: Cancel) -> None:
    filename = os.getenv("GOOGLE_FONTS_API_KEY_FILE")
    if not filename:
        return
    try:
        secret = Path(filename).read_text().strip()
        if not secret:
            raise ValueError("Missing API key")
        ranks: dict[str, dict[str, Any]] = {}
        # Header keeps keys out of request URLs, histories and proxy logs.
        with httpx.Client(timeout=15.0, headers={"X-Goog-Api-Key": secret}) as client:
            for sort in ("popularity", "trending"):
                check_cancelled(cancelled)
                response = client.get(API, params={"sort": sort})
                response.raise_for_status()
                entries = response.json()["items"]
                if not entries:
                    raise ValueError("Empty API response")
                for i, row in enumerate(entries, 1):
                    values = ranks.setdefault(
                        row["family"],
                        {"live": True, "popularity": None, "trending": None},
                    )
                    values[sort] = i
                    values.update({k: row[k] for k in CATALOG_FIELDS if k in row})
    except InterruptedError:
        raise
    except (httpx.HTTPError, OSError, ValueError, KeyError, TypeError, AttributeError):
        emit({"progress": "Optional Google API unavailable. The Git mirror is unaffected."})
        return
    emit(
        {
            "api": {
                k: ranks.get(n, {"live": False, "popularity": None, "trending": None})
                for k, n in names.items()
            }
        }
    )


def _sync(
    known: dict[str, str],
    emit: Emit,
    cancelled: Cancel,
    *,
    fixture: Path | None = None,
    limit: int | None = None,
) -> dict[str, str]:
    """The fixture/limit switches are private to integration tests, never HTTP inputs."""
    cache, stage = io.config_path() / "google.git", io.config_path() / "staging"
    stage.mkdir(exist_ok=True, parents=True)
    io.library_path().mkdir(exist_ok=True, parents=True)
    if min(shutil.disk_usage(p).free for p in (stage, io.library_path())) < 64 * io.MB:
        raise OSError("Insufficient free space for Google Fonts synchronization")
    emit({"progress": "Reading Google Fonts revision and file index"})
    commit, groups = _catalog(cache, cancelled, fixture)
    if limit is not None:
        groups = dict(list(groups.items())[:limit])
    manifests = {
        k: hashlib.sha256(json.dumps(g, sort_keys=True).encode()).hexdigest()
        for k, g in groups.items()
    }
    emit(
        {
            "progress": "Processing Google Fonts families",
            "total": len(groups),
            "observed": list(groups),
            "revision": commit,
        }
    )
    have = set(
        _git(
            cache,
            [
                "cat-file",
                "--batch-all-objects",
                "--unordered",
                "--batch-check=%(objectname)",
            ],
            cancelled,
        )
        .decode()
        .splitlines()
    )
    want_api = bool(os.getenv("GOOGLE_FONTS_API_KEY_FILE"))
    names: dict[str, str] = {}
    keys = list(groups)
    for start in range(0, len(keys), 32):
        chunk = keys[start : start + 32]
        check_cancelled(cancelled)
        wanted = {
            oid
            for key in chunk
            for filename, oid in groups[key].items()
            if known.get(key) != manifests[key] or (want_api and filename == "METADATA.pb")
        }
        if wanted - have:
            emit({"progress": f"Fetching Google Fonts families {start + 1}–{start + len(chunk)}"})
            _fetch(cache, wanted, have, cancelled)
        for key in chunk:
            check_cancelled(cancelled)
            group, manifest = groups[key], manifests[key]
            if known.get(key) == manifest:
                if want_api and "METADATA.pb" in group:
                    try:
                        record = _git(cache, ["cat-file", "blob", group["METADATA.pb"]], cancelled)
                        family = text_format.Parse(
                            record.decode("utf-8-sig"),
                            FamilyProto(),
                            allow_unknown_field=True,
                        )
                        names[key] = family.name
                    except (ValueError, text_format.ParseError):
                        pass
                emit({"skipped": key})
                continue
            try:
                with tempfile.TemporaryDirectory(dir=stage) as directory:
                    files = _files(cache, group, Path(directory), cancelled)
                    release = _family(files, key, commit, manifest, cancelled)
            except InterruptedError:
                raise
            except (
                ValueError,
                text_format.ParseError,
                OSError,
                UnicodeError,
                RecursionError,
            ) as exc:
                message = (
                    str(exc) if type(exc) is ValueError else "Invalid metadata or inaccessible file"
                )
                emit({"name": key, "error": message[:220]})
                continue
            names[key] = release["name"]
            emit(release)
    check_cancelled(cancelled)
    _api(names, emit, cancelled)
    check_cancelled(cancelled)
    return manifests


def sync(known: dict[str, str], emit: Emit, cancelled: Cancel) -> dict[str, str]:
    return _sync(known, emit, cancelled)
