"""One-shot untrusted font worker. Its stdin and stdout must be seekable files."""

from __future__ import annotations

import ctypes
import errno
import json
import logging
import math
import os
import resource
import struct
import sys
import warnings
from typing import Any

# Keep the worker's import path independent of the working directory.
from fontTools import __version__ as ft_version
from fontTools.ttLib import TTFont
from fontTools.unicodedata import script, script_name


def harden(max_size: int) -> None:
    """Fail closed on Linux when the parser cannot be sandboxed."""
    for r, cap in (
        (resource.RLIMIT_CPU, 30),
        (resource.RLIMIT_AS, 768 * 1024**2),
        (resource.RLIMIT_FSIZE, max_size),
        (resource.RLIMIT_CORE, 0),
        (resource.RLIMIT_NOFILE, 64),
    ):
        resource.setrlimit(r, (cap, cap))
    if sys.platform != "linux":
        raise RuntimeError("The parser requires the Linux sandbox")
    sec = ctypes.CDLL("libseccomp.so.2")
    ptr, integer, uint = ctypes.c_void_p, ctypes.c_int, ctypes.c_uint
    sec.seccomp_init.argtypes = [uint]
    sec.seccomp_init.restype = ptr
    sec.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    sec.seccomp_rule_add.argtypes = [ptr, uint, integer, uint]
    sec.seccomp_load.argtypes = [ptr]
    sec.seccomp_release.argtypes = [ptr]
    ctx = sec.seccomp_init(0x7FFF0000)  # SCMP_ACT_ALLOW
    if not ctx:
        raise RuntimeError("seccomp allocation failed")
    deny = 0x00050000 | errno.EPERM
    try:
        # Fonts have no reason to create sockets or processes. The input and
        # output files are opened by the parent before entering this worker.
        for syscall in [
            "socket",
            "socketpair",
            "connect",
            "bind",
            "listen",
            "accept",
            "accept4",
            "sendto",
            "sendmsg",
            "ptrace",
            "execve",
            "execveat",
            "fork",
            "vfork",
            "clone",
            "clone3",
            "process_vm_writev",
            "kill",
            "tgkill",
            "tkill",
            "perf_event_open",
            "mount",
            "unshare",
            "setns",
            "io_uring_setup",
            "unlink",
            "unlinkat",
            "rmdir",
            "mkdir",
            "mkdirat",
            "link",
            "linkat",
            "symlink",
            "symlinkat",
            "truncate",
            "rename",
            "renameat",
            "renameat2",
            "chmod",
            "fchmodat",
            "creat",
            "openat2",
        ]:
            nr = sec.seccomp_syscall_resolve_name(syscall.encode())
            if nr >= 0 and sec.seccomp_rule_add(ctx, deny, nr, 0):
                raise RuntimeError("Cannot configure worker policy")

        class Comparison(ctypes.Structure):
            _fields_ = [
                ("arg", uint),
                ("op", uint),
                ("mask", ctypes.c_uint64),
                ("value", ctypes.c_uint64),
            ]

        sec.seccomp_rule_add_array.argtypes = [
            ptr,
            uint,
            integer,
            uint,
            ctypes.POINTER(Comparison),
        ]
        for syscall_name, flag_arg in ((b"open", 1), (b"openat", 2)):
            nr = sec.seccomp_syscall_resolve_name(syscall_name)
            if nr < 0:
                continue
            for flag in (os.O_WRONLY, os.O_RDWR, os.O_CREAT, os.O_TRUNC):
                comp = Comparison(flag_arg, 7, flag, flag)  # SCMP_CMP_MASKED_EQ
                if sec.seccomp_rule_add_array(ctx, deny, nr, 1, ctypes.byref(comp)):
                    raise RuntimeError("Cannot limit file access")
        if sec.seccomp_load(ctx):
            raise RuntimeError("Cannot activate worker policy")
    finally:
        sec.seccomp_release(ctx)


def clean(value: str, limit: int = 4096) -> str:
    return value.replace("\0", "").encode("utf-8", "replace").decode().strip()[:limit]


def compress(values: set[int]) -> list[list[int]]:
    result: list[list[int]] = []
    for cp in sorted(values):
        if result and result[-1][1] == cp - 1:
            result[-1][1] = cp
        else:
            result.append([cp, cp])
    return result


def numeric(value: Any) -> float:
    x = float(value)
    if not math.isfinite(x):
        raise ValueError("Non-finite axis")
    return x


def inspect_face(font: TTFont, index: int) -> dict[str, Any]:
    table = font.get("name")
    if not table or not font.get("head") or "maxp" not in font:
        raise ValueError("Missing essential font tables")

    def name(n: int | None, limit: int = 500) -> str:
        value = table.getDebugName(n) if n is not None else None
        return clean(value or "", limit)

    family = name(16) or name(1) or name(21) or name(4) or name(6)
    if not family:
        raise ValueError("Missing family name")
    subfamily = name(17) or name(2) or name(22) or "Regular"
    localized = []
    seen = set()
    for rec in table.names:
        try:
            item = (
                rec.nameID,
                rec.platformID,
                rec.platEncID,
                rec.langID,
                clean(rec.toUnicode(), 65536),
            )
        except (UnicodeError, LookupError, ValueError):
            continue
        if item not in seen:
            seen.add(item)
            localized.append(item)
    os2, head, post = font.get("OS/2"), font["head"], font.get("post")
    weight = int(getattr(os2, "usWeightClass", 0) or (700 if head.macStyle & 1 else 400))
    width = int(getattr(os2, "usWidthClass", 5))
    italic = bool(
        getattr(os2, "fsSelection", 0) & 0x201
        or head.macStyle & 2
        or getattr(post, "italicAngle", 0)
    )
    color_tables = [k for k in ("COLR", "CPAL", "SVG ", "CBDT", "CBLC", "sbix") if k in font]
    outline = next((k for k in ("glyf", "CFF ", "CFF2") if k in font), None)
    if not outline and not any(k in font for k in ("SVG ", "CBDT", "sbix", "EBDT", "bdat")):
        raise ValueError("Missing outlines or bitmap data")
    cmap = font.get("cmap")
    if not cmap:
        raise ValueError("Missing character map")
    glyphs = font.getGlyphOrder()
    if not glyphs:
        raise ValueError("No glyphs")
    allowed = set(glyphs[1:]) - {".notdef"}
    codepoints: set[int] = set()
    variations: dict[int, list[list[int]]] = {}
    for charmap in cmap.tables:
        if charmap.format == 14:
            for selector, pairs in charmap.uvsDict.items():
                variations[selector] = compress(
                    {cp for cp, g in pairs if g is None or g in allowed}
                )
        elif charmap.isUnicode():
            codepoints.update(
                cp
                for cp, g in charmap.cmap.items()
                if 0 <= cp <= 0x10FFFF and not 0xD800 <= cp <= 0xDFFF and g in allowed
            )
    script_codes = sorted({script(cp) for cp in codepoints} - {"Zyyy", "Zinh", "Zzzz"})
    axes, instances, stat = [], [], []
    if "fvar" in font:
        for a in font["fvar"].axes:
            if not a.minValue <= a.defaultValue <= a.maxValue:
                raise ValueError("Invalid variable axis range")
            axes.append(
                {
                    "tag": str(a.axisTag),
                    "name": name(a.axisNameID) or str(a.axisTag),
                    "min": numeric(a.minValue),
                    "max": numeric(a.maxValue),
                    "default": numeric(a.defaultValue),
                    "hidden": bool(a.flags & 1),
                }
            )
        for inst in font["fvar"].instances:
            instances.append(
                {
                    "name": name(inst.subfamilyNameID),
                    "coordinates": {str(tag): numeric(x) for tag, x in inst.coordinates.items()},
                }
            )
    if "STAT" in font:
        records = getattr(font["STAT"].table, "DesignAxisRecord", None)
        for record in getattr(records, "Axis", ()):
            stat.append(
                {
                    "tag": str(record.AxisTag),
                    "name": name(record.AxisNameID),
                    "order": record.AxisOrdering,
                }
            )
    features: set[str] = set()
    feature_map = {}
    for tag in ("GSUB", "GPOS"):
        if tag not in font:
            continue
        layout = font[tag].table
        tags = [str(x.FeatureTag) for x in getattr(layout.FeatureList, "FeatureRecord", ())]
        features.update(tags)
        language_features = {}
        for record in getattr(layout.ScriptList, "ScriptRecord", ()):
            lang = [(str(x.LangSysTag), x.LangSys) for x in record.Script.LangSysRecord]
            if record.Script.DefaultLangSys:
                lang.append(("dflt", record.Script.DefaultLangSys))
            for lang_tag, system in lang:
                ids = list(system.FeatureIndex)
                if system.ReqFeatureIndex != 0xFFFF:
                    ids.append(system.ReqFeatureIndex)
                language_features[f"{record.ScriptTag}/{lang_tag}"] = sorted(
                    {tags[i] for i in ids if 0 <= i < len(tags)}
                )
        feature_map[tag] = language_features

    panose = getattr(os2, "panose", None)
    meta = {
        "os2_family_class": getattr(os2, "sFamilyClass", 0) >> 8,
        "panose_family": getattr(panose, "bFamilyType", 0),
        "panose_serif": getattr(panose, "bSerifStyle", 0),
        "postscript": name(6),
        "full_name": name(4),
        "version": name(5),
        "designer": name(9),
        "foundry": name(8),
        "description": name(10, 65536),
        "copyright": name(0, 65536),
        "license_text": name(13, 65536),
        "license_url": name(14, 2048),
        "designer_url": name(12, 2048),
        "vendor_url": name(11, 2048),
        "vendor_id": str(getattr(os2, "achVendID", "")).strip(),
        "localized_names": localized,
        "units_per_em": head.unitsPerEm,
        "revision": numeric(head.fontRevision),
        "glyph_count": len(glyphs),
        "metrics": {
            k: getattr(os2, k, None)
            for k in (
                "sTypoAscender",
                "sTypoDescender",
                "sTypoLineGap",
                "sCapHeight",
                "sxHeight",
            )
        },
        "italic_angle": getattr(post, "italicAngle", 0),
        "monospaced": bool(getattr(post, "isFixedPitch", 0)),
        "outline": outline,
        "color_tables": color_tables,
        "stat": stat,
        "features_by_language": feature_map,
        "avar": font["avar"].segments if "avar" in font else {},
        "variation_sequences": variations,
        "unicode_count": len(codepoints),
        "script_codes": script_codes,
        "fonttools": ft_version,
    }
    return {
        "family": family,
        "style": subfamily,
        "index": index,
        "weight": min(max(1, weight), 1000),
        "width": min(max(1, width), 9),
        "italic": italic,
        "color": bool(color_tables),
        "axes": axes,
        "instances": instances,
        "features": sorted(features),
        "coverage": compress(codepoints),
        "scripts": sorted(script_name(code) for code in script_codes),
        "fsType": int(getattr(os2, "fsType", 0)),
        "metadata": meta,
    }


class Capture(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        if len(self.messages) < 16:
            self.messages.append(clean(record.getMessage(), 250))


def run(mode: str, index: int, max_bytes: int) -> None:
    harden(max_bytes)
    src, dest = sys.stdin.buffer, sys.stdout.buffer
    header = src.read(12)
    sig = header[:4]
    fmt = {
        b"\x00\x01\x00\x00": "TTF",
        b"true": "TTF",
        b"OTTO": "OTF",
        b"wOFF": "WOFF",
        b"wOF2": "WOFF2",
        b"ttcf": "TTC",
    }.get(sig)
    if not fmt or len(header) < 12:
        raise ValueError("Invalid signature")
    count = struct.unpack(">I", header[8:12])[0] if fmt == "TTC" else 1
    if not 1 <= count <= 256:
        raise ValueError("Invalid collection length")
    capture = Capture()
    logging.getLogger("fontTools").addHandler(capture)
    warnings.simplefilter("ignore")
    if mode == "preview":
        if fmt != "TTC" or not 0 <= index < count:
            raise ValueError("Invalid collection face")
        src.seek(0)
        font = TTFont(src, fontNumber=index, recalcTimestamp=False, lazy=True)
        font.flavor = "woff2"
        font.save(dest, reorderTables=False)
        return
    faces = []
    for n in range(count):
        src.seek(0)
        capture.messages.clear()
        font = TTFont(src, fontNumber=n, recalcTimestamp=False, lazy=True)
        record = inspect_face(font, n)
        record["metadata"]["warnings"] = list(capture.messages)
        faces.append(record)
        if fmt == "TTC" and font.sfntVersion == "OTTO":
            fmt = "OTC"
        del font
    json.dump({"format": fmt, "faces": faces}, sys.stdout, ensure_ascii=True, allow_nan=False)


if __name__ == "__main__":
    try:
        run(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
    except Exception as exc:  # noqa: BLE001 - catch library-specific parsing errors at worker boundary
        # Raw font values and process paths should never reach the user on error.
        sys.stderr.write(type(exc).__name__ + "\n")
        raise SystemExit(2)
