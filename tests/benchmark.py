"""Offline production search benchmark. Run as a new process with python tests/benchmark.py."""

from __future__ import annotations

import contextlib
import hashlib
import io
import math
import os
import platform
import sqlite3
import statistics
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

FAMILIES = 3000
RUNS = 20
WARMUPS = 3
PAGE = 36
ROOT = Path(__file__).resolve().parents[1]
CATEGORIES = ("Serif", "Sans serif", "Monospace", "Display", "Handwriting")
GROUPS = (
    "Aster",
    "Ember",
    "Cedar",
    "Mistral",
    "Empress",
    "Sable",
    "Ruby",
    "Atlas",
    "Amber",
    "Briar",
    "Sky",
)
CUTS = ("Regular", "Italic", "Bold", "Bold Italic", "Variable", "Variable Italic")
SCRIPTS = (
    ((0x20, 0x7F),),
    ((0x20, 0x2AF),),
    ((0x20, 0x2AF), (0x370, 0x3FF)),
    ((0x20, 0x2AF), (0x400, 0x4FF)),
    ((0x20, 0x2AF), (0x370, 0x4FF)),
)
CASES: dict[str, dict[str, Any]] = {
    "Newest page": {},
    "Name sort, offset 2000": {"sort": "name", "offset": 2000},
    "FTS prefix em": {"q": "em", "sort": "name"},
    "Tag and rating": {
        "sort": "rating",
        "rules": {
            "all": [
                {"field": "tag", "value": 2},
                {"field": "rating", "op": "gte", "value": 3},
                {"not": {"field": "favorite", "value": True}},
                {
                    "any": [
                        {"field": "category", "value": "Serif"},
                        {"field": "category", "value": "Sans serif"},
                    ]
                },
            ]
        },
    },
    "Greek italic 700 liga": {
        "rules": {
            "all": [
                {"field": "script", "value": "Greek"},
                {"field": "italic", "value": True},
                {"field": "weight", "value": 700},
                {"field": "feature", "value": "liga"},
            ]
        }
    },
    "Required characters": {"rules": {"field": "characters", "value": "é€Ж"}},
}


def fixture(path: Path, group: int, cut: int) -> None:
    """Tiny synthetic typefaces for query timing, with varied character coverage."""
    fb = FontBuilder(1000, isTTF=True)
    order = [".notdef", "mark", "pair"]
    fb.setupGlyphOrder(order)
    # Produce many small coverage intervals while retaining the characters in CASES.
    chars = {i: "mark" for start, end in SCRIPTS[group] for i in range(start, end) if i % 11}
    if group:
        chars[ord("€")] = chars[ord("é")] = "mark"
    if group in (3, 4):
        chars[ord("Ж")] = "mark"
    fb.setupCharacterMap(chars)
    outlines = {}
    for i, g in enumerate(order):
        pen = TTGlyphPen(None)
        pen.moveTo((30, 0))
        pen.lineTo((240 + i * 22, 590))
        pen.lineTo((470, 0))
        pen.closePath()
        outlines[g] = pen.glyph()
    fb.setupGlyf(outlines)
    fb.setupHorizontalMetrics({g: (500, 30) for g in order})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable(
        {
            "familyName": f"Synthetic {group}",
            "styleName": CUTS[cut],
            "manufacturer": "Benchmark",
            "version": "Version 1.0",
        }
    )
    fb.setupOS2(
        fsType=0,
        sTypoAscender=800,
        sTypoDescender=-200,
        usWinAscent=800,
        usWinDescent=200,
        usWeightClass=700 if cut in (2, 3) else 400,
    )
    fb.setupPost(italicAngle=-12 if cut % 2 else 0)
    if cut >= 4:
        fb.setupFvar(
            [("wght", 200, 400, 900, "Weight")], [{"location": {"wght": 700}, "stylename": "Bold"}]
        )
    addOpenTypeFeaturesFromString(fb.font, "feature liga { sub mark mark by pair; } liga;")
    fb.save(path)


def populate(root: Path) -> int:
    from app import catalog, core, http, ingest

    records = {}
    for group in range(len(SCRIPTS)):
        for cut in range(len(CUTS)):
            path = root / f"sample-{group}-{cut}.ttf"
            fixture(path, group, cut)
            records[group, cut] = ingest.inspect(path, path.name, lambda: False)

    with core.db(True) as c:
        c.execute("INSERT INTO users VALUES (1,'Synthetic','Disabled',?)", (core.now(),))
        for name in ("Compact", "Decorative", "Games", "Signage", "Posters", "Print", "Books"):
            c.execute(
                "INSERT INTO tags(name,normalized,color) VALUES(?,?,?)",
                (name, name.casefold(), "#7d3445"),
            )
        members: list[list[int]] = [[] for _ in range(7)]
        for i in range(FAMILIES):
            cuts = ((0,), (0, 1, 2, 3), (4, 5))[i % 3]
            parts = [records[i % 5, cut] for cut in cuts]
            key = f"synthetic/{i:04}"
            name = f"{GROUPS[i % len(GROUPS)]} Type {i:04}"
            item = {
                "name": name,
                "manifest": hashlib.sha256(key.encode()).hexdigest(),
                "source": "local",
                "key": key,
                "foundry": f"Studio {i % 83}",
                "designer": f"Designer {i % 193}",
                "description": "Original benchmark fixture",
                "category": CATEGORIES[(i // 5) % 5],
                "license": "Unknown",
                "version": "1.0",
                # Give each family a distinct synthetic coverage signature, even
                # though the underlying parser fixtures are shared. This prevents
                # an unrealistic five-key cache from satisfying 3,000 lookups.
                "faces": [
                    dict(
                        faces[0],
                        family=name,
                        coverage=[*faces[0]["coverage"], [0xE000 + i, 0xE000 + i]],
                    )
                    for _, faces in parts
                ],
                "files": [file for file, _ in parts],
            }
            result = catalog.store_item(c, item, 0, {"preview": True})
            if result != "added":
                raise RuntimeError(f"Unexpected storage result {result}")
            fid = c.execute("SELECT id FROM families WHERE provider_key=?", (key,)).fetchone()[0]
            c.execute(
                "UPDATE personal SET rating=?, favorite=? WHERE family_id=?",
                ((i // 11) % 5 + 1, i % 13 == 0, fid),
            )
            members[i % len(members)].append(fid)
        for tag_id, fids in enumerate(members, 1):
            http.edit_members(c, fids, "add_tag", tag_id)
        return int(c.execute("SELECT count(*) FROM faces").fetchone()[0])


def machine() -> None:
    print(
        f"{platform.system()} {platform.release()}, {platform.machine()}, "
        f"Python {platform.python_version()}, SQLite {sqlite3.sqlite_version}"
    )
    cpus = len(os.sched_getaffinity(0))
    model = next(
        (
            line.split(":", 1)[1].strip()
            for line in Path("/proc/cpuinfo").read_text().splitlines()
            if line.startswith("model name")
        ),
        "Unreported CPU",
    )
    mib = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") // 1024**2
    print(f"{model}, {cpus} logical CPU(s) visible, {mib} MiB RAM reported")


def benchmark(root: Path) -> None:
    # Configure the throwaway paths before the first app import. Refuse to run
    # inside a serving process or any previously initialized application.
    if "app.core" in sys.modules:
        raise RuntimeError("Run as a standalone process")
    for label in ("config", "library", "inbox"):
        os.environ[f"FONTARIUM_{label.upper()}_DIR"] = str(root / label)
    sys.path.insert(0, str(ROOT))
    from app import core, http

    if not all(path.is_relative_to(root) for path in (core.DB, core.CONFIG, core.LIB, core.INBOX)):
        raise RuntimeError("Not using a disposable benchmark directory")
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            core.init()
        face_count = populate(root)
        with core.db() as c:
            db_bytes = (
                c.execute("PRAGMA page_size").fetchone()[0]
                * c.execute("PRAGMA page_count").fetchone()[0]
            )
        print(
            f"{FAMILIES} synthetic families, {face_count} faces, {db_bytes / 1024**2:.2f} MiB database"
        )
        print(f"{WARMUPS} warm-ups, {RUNS} timed runs per case, {PAGE} items/page")
        print("Case | Matches | First ms | Median ms | P95 ms | Maximum ms")
        for label, criteria in CASES.items():
            samples = []
            first = 0.0
            reference = None
            query = {"limit": PAGE, **criteria}
            for run in range(WARMUPS + RUNS):
                begin = time.perf_counter_ns()
                response = http.search(query)
                elapsed = (time.perf_counter_ns() - begin) / 1e6
                fingerprint = response["total"], [row["id"] for row in response["items"]]
                if reference is None:
                    first = elapsed
                    reference = fingerprint
                if fingerprint != reference or len(response["items"]) != PAGE:
                    raise RuntimeError(f"Unexpected results for {label}")
                if run >= WARMUPS:
                    samples.append(elapsed)
            p95 = sorted(samples)[math.ceil(0.95 * RUNS) - 1]
            print(
                f"{label} | {response['total']} | {first:.2f} | {statistics.median(samples):.2f} | {p95:.2f} | {max(samples):.2f}"
            )
    finally:
        core.engine.dispose()


if __name__ == "__main__":
    machine()
    with tempfile.TemporaryDirectory(prefix="fontarium-benchmark-") as directory:
        benchmark(Path(directory).resolve())
