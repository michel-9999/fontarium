"""Generate deterministic, original font fixtures. Network access is not required."""

from __future__ import annotations

import hashlib
import os
import stat
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTCollection, TTFont

from app import google, ingest


def make_font(
    path: Path,
    family: str = "Test Book",
    *,
    variable: bool = False,
    color: bool = False,
    italic: bool = False,
    cff: bool = False,
) -> None:
    builder = FontBuilder(1000, isTTF=not cff)
    order = [".notdef", "A", "B", "ampersand", "smile"]
    builder.setupGlyphOrder(order)
    builder.setupCharacterMap({65: "A", 66: "B", 38: "ampersand", 0x1F642: "smile"})
    glyphs = {}
    for g in order:
        pen = T2CharStringPen(600, None) if cff else TTGlyphPen(None)
        pen.moveTo((90, 0))
        pen.lineTo((420, 0))
        pen.lineTo((200, 520))
        pen.closePath()
        glyphs[g] = pen.getCharString() if cff else pen.glyph()
    if cff:
        builder.setupCFF("Test", {}, glyphs, {})
    else:
        builder.setupGlyf(glyphs)
    builder.setupHorizontalMetrics({g: (600, 90) for g in order})
    builder.setupHorizontalHeader(ascent=800, descent=-200)
    builder.setupNameTable(
        {
            "familyName": family,
            "styleName": "Italic" if italic else "Regular",
            "manufacturer": "Test Foundry",
            "designer": "Local designer",
            "version": "Version 1.0",
            "psName": family.replace(" ", ""),
        }
    )
    builder.setupOS2(
        fsType=0,
        sTypoAscender=800,
        sTypoDescender=-200,
        usWinAscent=800,
        usWinDescent=200,
    )
    builder.setupPost(italicAngle=-12 if italic else 0)
    if variable:
        builder.setupFvar(
            [("wght", 200, 400, 900, "Weight")],
            [{"location": {"wght": 700}, "stylename": "Bold"}],
        )
    if color:
        builder.setupCPAL([[(1.0, 0.1, 0.4, 1.0)]])
        builder.setupCOLR({"A": [("B", 0)]})
    addOpenTypeFeaturesFromString(builder.font, "feature liga { sub A B by ampersand; } liga;")
    builder.save(path)


def never() -> bool:
    return False


class IngestTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(
            os.environ,
            {
                "FONTARIUM_CONFIG_DIR": str(self.root / "cfg"),
                "FONTARIUM_LIBRARY_DIR": str(self.root / "library"),
                "GOOGLE_FONTS_API_KEY_FILE": "",
            },
        )
        env.start()
        self.addCleanup(env.stop)
        self.ttf = self.root / "source.ttf"
        make_font(self.ttf)

    def imports(self, *files: Path) -> list[dict]:
        out: list[dict] = []
        ingest.local_items([(f, f.name) for f in files], out.append, never)
        return out

    def test_metadata_coverage_and_real_file_types(self) -> None:
        src = self.root / "variable.ttf"
        make_font(src, variable=True, italic=True, color=True)
        for flavor in (None, "woff", "woff2"):
            path = self.root / ("font." + (flavor or "ttf"))
            with TTFont(src) as f:
                f.flavor = flavor
                f.save(path)
            item = self.imports(path)[0]
            self.assertEqual(item["name"], "Test Book", item)
            face = item["faces"][0]
            self.assertEqual(item["license"], "Unknown")
            self.assertEqual(item["files"][0]["format"], (flavor or "TTF").upper())
            self.assertEqual(face["coverage"], [[38, 38], [65, 66], [0x1F642, 0x1F642]])
            self.assertEqual(face["axes"][0]["tag"], "wght")
            self.assertEqual(face["instances"][0]["coordinates"]["wght"], 700)
            self.assertTrue(face["italic"])
            self.assertTrue(face["color"])
            self.assertIn("liga", face["features"])
            self.assertIn("Latin", face["scripts"])
            self.assertIn("GSUB", face["metadata"]["features_by_language"])
            self.assertEqual(face["hash"], hashlib.sha256(path.read_bytes()).hexdigest())
            output, _ = ingest.preview(face["hash"], 0, (flavor or "TTF").upper(), False)
            self.assertEqual(output.read_bytes(), path.read_bytes())

    def test_foundry_classification(self) -> None:
        src = self.root / "example.ttf"
        make_font(src)
        self.assertEqual(self.imports(src)[0]["category"], "Unknown")
        with TTFont(src) as f:
            f["OS/2"].panose.bFamilyType = 2
            f["OS/2"].panose.bSerifStyle = 11
            f.save(self.root / "sans.ttf")
            f["OS/2"].sFamilyClass = 3 << 8
            f.save(self.root / "serif.ttf")
            f["post"].isFixedPitch = 1
            f.save(self.root / "mono.ttf")
        for name, expect in [("mono", "Monospace"), ("sans", "Sans serif"), ("serif", "Serif")]:
            self.assertEqual(self.imports(self.root / (name + ".ttf"))[0]["category"], expect)

    def test_collection_privacy_and_preview(self) -> None:
        for cff in (False, True):
            ext = "otc" if cff else "ttc"
            source = self.root / ("second.otf" if cff else "second.ttf")
            make_font(source, "Other Family", cff=cff)
            if cff:
                self.assertEqual(self.imports(source)[0]["files"][0]["format"], "OTF")
            collection = TTCollection()
            collection.fonts = [TTFont(self.ttf), TTFont(source)]
            path = self.root / ("family." + ext)
            collection.save(path)
            collection.close()
            first, second = self.imports(path)
            self.assertEqual(first["files"][0]["format"], ext.upper())
            self.assertEqual(second["name"], "Other Family")
            self.assertEqual(second["faces"][0]["index"], 1)
            digest = second["faces"][0]["hash"]
            with self.assertRaises(PermissionError):
                ingest.preview(digest, 1, ext.upper(), False)
            cached, mime = ingest.preview(digest, 1, ext.upper(), True)
            self.assertEqual(mime, "font/woff2")
            with TTFont(cached) as converted:
                self.assertEqual(converted["name"].getBestFamilyName(), "Other Family")
            with self.assertRaises(PermissionError):
                ingest.preview(digest, 1, ext.upper(), False)

    def test_duplicate_invalid_and_archive_scope(self) -> None:
        bad = self.root / "invalid.ttf"
        bad.write_bytes(b"invalid")
        package = self.root / "personal.zip"
        with zipfile.ZipFile(package, "w") as archive:
            archive.write(self.ttf, "folder/test.ttf")
            archive.write(bad, "bad.ttf")
            archive.writestr("folder/OFL.txt", "License for sample")
            archive.writestr("other/OFL.txt", "A different notice")
        a, b, c = self.imports(package, self.ttf)
        self.assertIn("error", b)
        self.assertIn("License for sample", a["license_text"])
        self.assertNotIn("A different notice", a["license_text"])
        self.assertEqual(a["files"][0]["hash"], c["files"][0]["hash"])
        self.assertEqual(c["manifest"], self.imports(self.ttf)[0]["manifest"])
        self.assertEqual(len(list((self.root / "library").glob("blobs/sha256/*/*"))), 2)
        corrupted = ingest.blob_path(c["files"][0]["hash"])
        corrupted.write_bytes(b"corrupted")
        self.assertIn("error", self.imports(self.ttf)[0])
        self.assertEqual(corrupted.read_bytes(), b"corrupted")

    def test_archive_rejection_and_cleanup(self) -> None:
        archive = self.root / "fonts.zip"
        link = zipfile.ZipInfo("link.ttf")
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for n in ("../file.ttf", "/file.ttf", "C:\\foundry.ttf", "inner.zip", link):
            with zipfile.ZipFile(archive, "w") as z:
                z.write(self.ttf, "valid.ttf")
                z.writestr(n, b"unsafe")
            self.assertIn("error", self.imports(archive)[0])
            self.assertFalse(any((self.root / "cfg" / "staging").iterdir()))
            self.assertFalse((self.root / "library" / "blobs").exists())
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("huge.ttf", b"x" * 1000000)
        self.assertIn("limit", self.imports(archive)[0]["error"])
        with self.assertRaises(InterruptedError):
            ingest.local_items([(self.ttf, self.ttf.name)], lambda _: None, lambda: True)

    def git(self, *args: str) -> None:
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.invalid",
                "-C",
                str(self.root / "upstream"),
                *args,
            ],
            check=True,
            capture_output=True,
        )

    def mirror(self, known: dict[str, str]) -> tuple[dict[str, str], list[dict]]:
        events: list[dict] = []
        manifests = google._sync(known, events.append, never, fixture=self.root / "upstream")
        return manifests, [item for item in events if "progress" not in item]

    def commit(self, msg: str) -> None:
        self.git("add", "-A")
        self.git("commit", "-m", msg)

    def test_provider_repeats_versions_rejections_and_removals(self) -> None:
        repo = self.root / "upstream"
        repo.mkdir()
        self.git("init", "-b", "main")
        self.git("config", "uploadpack.allowFilter", "true")
        self.git("config", "uploadpack.allowAnySHA1InWant", "true")
        paths = []
        for name in ("lavender", "reseda"):
            group = repo / "ofl" / name
            group.mkdir(parents=True)
            make_font(group / "Test.ttf", family=name)
            (group / "METADATA.pb").write_text(
                f'name: "{name}" designer: "A" category: "SERIF" license: "OFL" '
                'fonts {name:"Test" filename: "Test.ttf" style:"normal" weight:400} new_field: "test"'
            )
            (group / "OFL.txt").write_text(
                "SIL OPEN FONT LICENSE Version 1.1 Permission is hereby granted."
            )
            paths.append(group)
        self.commit("First set")
        initial, loaded = self.mirror({})
        self.assertEqual(len(initial), 2)
        self.assertEqual([x.get("license") for x in loaded], ["OFL-1.1", "OFL-1.1"], loaded)
        repeated, events = self.mirror(initial)
        self.assertEqual(repeated, initial)
        self.assertEqual(events, [{"skipped": "ofl/lavender"}, {"skipped": "ofl/reseda"}])
        (paths[0] / "DESCRIPTION.en_us.html").write_text("<p>A &amp; B</p><script>hidden</script>")
        self.commit("Description only")
        changed, items = self.mirror(initial)
        self.assertNotEqual(changed, initial)
        self.assertEqual(items[0]["description"], "A & B")
        self.assertEqual(items[1]["skipped"], "ofl/reseda")
        (paths[0] / "Test.ttf").unlink()
        self.commit("Incomplete release")
        _, items = self.mirror(changed)
        self.assertIn("error", items[0])
        self.git("rm", "-r", "ofl/lavender")
        self.commit("Removal")
        available, _ = self.mirror(changed)
        self.assertEqual(set(available), {"ofl/reseda"})
        with self.assertRaises(InterruptedError):
            google._sync({}, lambda _: None, lambda: True, fixture=repo)


if __name__ == "__main__":
    unittest.main()
