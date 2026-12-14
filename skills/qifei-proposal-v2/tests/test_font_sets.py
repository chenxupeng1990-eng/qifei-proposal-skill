"""场景字体套：清单、写入 tokens、子集嵌入、组件样式、可改版内联和 PPTX 字体名。"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib
from contextlib import redirect_stdout
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import build_components  # noqa: E402
import font_sets  # noqa: E402

try:
    import brotli  # noqa: F401
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    HAVE_FT = True
except ImportError:  # pragma: no cover - optional dependency
    HAVE_FT = False


def make_font(path: Path, family: str, style_name: str, weight: int, chars: str) -> None:
    """A tiny TrueType font with a square glyph for each of these characters."""
    names = [".notdef"] + [f"g{ord(c):04x}" for c in chars]
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder(names)
    fb.setupCharacterMap({ord(c): f"g{ord(c):04x}" for c in chars})
    glyphs = {}
    for name in names:
        pen = TTGlyphPen(None)
        pen.moveTo((100, 0)); pen.lineTo((100, 700)); pen.lineTo((600, 700)); pen.lineTo((600, 0)); pen.closePath()
        glyphs[name] = pen.glyph()
    fb.setupGlyf(glyphs)
    fb.setupHorizontalMetrics({n: (700, 100) for n in names})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": family, "styleName": style_name})
    fb.setupOS2(usWeightClass=weight)
    fb.setupPost()
    fb.save(str(path))


def png(path: Path) -> None:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + b"\xff\xff\xff" * 4 for _ in range(4))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


TEST_MANIFEST = {
    "fonts": {
        "test-sans": {
            "family": "Test Sans", "aliases": ["测试黑"], "author": "test", "license": "OFL-1.1",
            "license_url": "", "redistribute": True,
            "files": [{"weight": "400", "style": "normal", "file": "TestSans-Regular.ttf"},
                      {"weight": "500", "style": "normal", "file": "TestSans-Medium.ttf"}],
        },
        "test-latin": {
            "family": "Test Latin", "author": "test", "license": "OFL-1.1", "license_url": "", "redistribute": True,
            "files": [{"weight": "100 900", "style": "normal", "file": "TestLatin[wght].ttf"}],
        },
    },
    "sets": {
        "t": {"name": "T 测试", "scene": "测试", "avoid": "无", "rules": "无",
              "roles": {"display": "test-sans", "body": "test-sans", "latin": "test-latin", "numeric": "test-latin"}},
    },
}


class ManifestTests(unittest.TestCase):
    def test_every_set_is_complete_and_points_at_known_fonts(self) -> None:
        manifest = font_sets.load_manifest()
        self.assertEqual(set(manifest["sets"]), {"luxe", "oriental", "business", "lifestyle", "impact"})
        for set_id, spec in manifest["sets"].items():
            for key in ("name", "scene", "avoid", "rules", "roles"):
                self.assertTrue(spec.get(key), f"{set_id} 缺 {key}")
            self.assertTrue({"display", "body", "latin", "numeric"} <= set(spec["roles"]), set_id)
            for font_id in spec["roles"].values():
                self.assertIn(font_id, manifest["fonts"], set_id)
            for font_id in (spec.get("weights") or {}):
                self.assertIn(font_id, spec["roles"].values(), f"{set_id} 的 weights 指向没用到的字体")
        for font_id, font in manifest["fonts"].items():
            for key in ("family", "license", "license_url", "author"):
                self.assertTrue(font.get(key), f"{font_id} 缺 {key}")
            self.assertIsInstance(font.get("redistribute"), bool, font_id)
            for entry in font["files"]:
                font_sets.weight_range(entry["weight"])
                self.assertIn(entry["style"], {"normal", "italic"})
                self.assertTrue(entry.get("url") or font.get("manual") or entry.get("local"), f"{font_id} 没有来源")

    def test_lifestyle_set_titles_in_brush_kaishu(self) -> None:
        # 坐标 2026-12-14 定稿：D 生活种草的标题用马善政毛笔楷书，正文霞鹜文楷
        roles = font_sets.load_manifest()["sets"]["lifestyle"]["roles"]
        self.assertEqual((roles["display"], roles["body"]), ("ma-shan-zheng", "lxgw-wenkai"))


class ApplyAndComponentsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.project = self.tmp / "p"
        shutil.copytree(SKILL_ROOT / "assets" / "project-template", self.project)
        tokens_path = self.project / "deck" / "design-tokens.json"
        tokens = json.loads(tokens_path.read_text(encoding="utf-8"))
        tokens["type_scale"] = {"title": {"px": 72, "line_height": 1.2}, "body": {"px": 28, "line_height": 1.6},
                                "source": {"px": 18, "line_height": 1.4}, "hero": {"px": 200, "line_height": 1}}
        tokens_path.write_text(json.dumps(tokens, ensure_ascii=False), encoding="utf-8")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_apply_writes_role_stacks_with_a_chinese_fallback_for_latin_fonts(self) -> None:
        with redirect_stdout(io.StringIO()):
            self.assertEqual(font_sets.cmd_apply(font_sets.load_manifest(), self.project, "business"), 0)
        tokens = json.loads((self.project / "deck" / "design-tokens.json").read_text(encoding="utf-8"))
        self.assertEqual(tokens["font_set"], "business")
        self.assertTrue(tokens["fonts"]["display"].startswith('"HarmonyOS Sans SC"'))
        self.assertTrue(tokens["fonts"]["numeric"].startswith('"Inter Tight", "HarmonyOS Sans SC"'))
        self.assertIn('"IBM Plex Mono"', tokens["fonts"]["mono"])
        self.assertTrue(tokens["fonts"]["mono"].endswith("monospace"))

    def test_components_carry_faces_and_role_classes(self) -> None:
        tokens = {"type_scale": {"title": {"px": 72}}, "fonts": {"display": '"A"', "numeric": '"N", "A"', "mono": '"M"'}}
        faces = '/* Generated */\n@font-face {\n  font-family: "A";\n  src: url("a-400.woff2") format("woff2");\n}'
        css = build_components.build(tokens, faces)
        self.assertIn('url("fonts/a-400.woff2")', css)
        self.assertLess(css.index("@font-face"), css.index(":root"))
        self.assertIn('--q-font-numeric: "N", "A";', css)
        self.assertIn(".q-num { font-family: var(--q-font-numeric); font-variant-numeric: lining-nums tabular-nums; }", css)
        self.assertIn(".q-mono", css)
        self.assertNotIn(".q-latin", css)

    def test_page_text_skips_scripts_styles_and_tags(self) -> None:
        text = font_sets.page_text('<style>.a{content:"样"}</style><p class="x">山&amp;水</p><script>var 脚="本"</script>')
        self.assertIn("山&水", text)
        self.assertNotIn("样", text)
        self.assertNotIn("脚", text)


@unittest.skipUnless(HAVE_FT, "fontTools/brotli not installed")
class EmbedTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.fonts = self.tmp / "cache"
        self.fonts.mkdir()
        self.old_env = os.environ.get("QIFEI_FONT_DIR")
        os.environ["QIFEI_FONT_DIR"] = str(self.fonts)
        make_font(self.fonts / "TestSans-Regular.ttf", "Test Sans", "Regular", 400, "山水中AB12")
        make_font(self.fonts / "TestSans-Medium.ttf", "Test Sans Medium", "Regular", 500, "山水中AB12")
        make_font(self.fonts / "TestLatin[wght].ttf", "Test Latin", "Regular", 400, "AB12")
        self.project = self.tmp / "p"
        shutil.copytree(SKILL_ROOT / "assets" / "project-template", self.project)
        tokens_path = self.project / "deck" / "design-tokens.json"
        tokens = json.loads(tokens_path.read_text(encoding="utf-8"))
        tokens["type_scale"] = {"title": {"px": 72, "line_height": 1.2}, "body": {"px": 28, "line_height": 1.6}}
        tokens_path.write_text(json.dumps(tokens, ensure_ascii=False), encoding="utf-8")
        with redirect_stdout(io.StringIO()):
            font_sets.cmd_apply(TEST_MANIFEST, self.project, "t")
        pages = self.project / "deck" / "pages"
        pages.mkdir(parents=True)
        (pages / "p01.html").write_text('<!doctype html><html><head><link rel="stylesheet" href="../components.css" data-components>'
                                        '</head><body><section data-slide-id="s01"><h1 class="q-title">山水 AB</h1>'
                                        '<p class="q-body">文 12</p></section></body></html>', encoding="utf-8")
        # files under review-editor are tooling, not deck text
        (self.project / "deck" / "review-editor").mkdir()
        (self.project / "deck" / "review-editor" / "x.html").write_text("<p>编辑器</p>", encoding="utf-8")

    def tearDown(self) -> None:
        if self.old_env is None:
            os.environ.pop("QIFEI_FONT_DIR", None)
        else:
            os.environ["QIFEI_FONT_DIR"] = self.old_env
        shutil.rmtree(self.tmp, ignore_errors=True)

    def embed(self) -> str:
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(font_sets.cmd_embed(TEST_MANIFEST, self.project, []), 0, out.getvalue())
        return out.getvalue()

    def test_embed_subsets_reports_gaps_and_recompiles_components(self) -> None:
        log = self.embed()
        deck = self.project / "deck"
        report = json.loads((deck / "fonts" / "fonts.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(f["file"] for f in report["files"]),
                         ["test-latin-100-900.woff2", "test-sans-400.woff2", "test-sans-500.woff2"])
        self.assertEqual(report["missing"]["display"], "文")  # in the page, not in the font
        self.assertIn("缺 1 个字", log)
        self.assertNotIn("编", report["missing"].get("body", ""))  # review-editor text was not collected
        self.assertEqual(report["pptx_faces"]["Test Sans"]["normal"], {"400": "Test Sans", "500": "Test Sans Medium"})
        self.assertEqual(report["pptx_faces"]["Test Latin"]["normal"]["700"], "Test Latin")
        css = (deck / "components.css").read_text(encoding="utf-8")
        self.assertIn('src: url("fonts/test-sans-400.woff2") format("woff2")', css)
        self.assertIn("font-weight: 100 900", css)
        for item in report["files"]:
            self.assertEqual((deck / "fonts" / item["file"]).read_bytes()[:4], b"wOF2")

    def test_editable_html_inlines_the_subsets(self) -> None:
        self.embed()
        from build_editable_deck import Inliner, Source
        inliner = Inliner()
        css = Source(self.project / "deck" / "pages" / "p01.html", "0").styles(inliner)
        self.assertEqual(inliner.missing, [])
        self.assertEqual(len(re.findall(r'url\("data:font/woff2;base64,', css)), 3)

    def test_pack_copies_installable_files_and_names_the_ones_to_download(self) -> None:
        manifest = json.loads(json.dumps(TEST_MANIFEST))
        manifest["fonts"]["test-latin"]["redistribute"] = False
        manifest["fonts"]["test-latin"]["license_url"] = "https://example.com/latin"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(font_sets.cmd_pack(manifest, self.project), 0)
        out = self.project / "exports" / "fonts"
        self.assertTrue((out / "TestSans-Medium.ttf").is_file())
        self.assertFalse((out / "TestLatin[wght].ttf").exists())
        self.assertIn("https://example.com/latin", (out / "README.txt").read_text(encoding="utf-8"))

    def test_pptx_uses_the_name_each_installed_file_goes_by(self) -> None:
        node = shutil.which("node")
        if not node or not (SKILL_ROOT / "node_modules" / "pptxgenjs").is_dir():
            self.skipTest("node / pptxgenjs not installed")
        self.embed()
        layout = self.project / "deck" / "editable-layout"
        layout.mkdir(parents=True)
        png(layout / "bg.png")
        import hashlib
        style = {"fontFamily": "Test Sans", "fontSizePx": 40, "fontWeight": 500, "fontStyle": "normal", "colorRgb": [0, 0, 0]}
        manifest = {"slides": [{"slide_id": "s01", "background": "deck/editable-layout/bg.png",
                                "background_sha256": hashlib.sha256((layout / "bg.png").read_bytes()).hexdigest(),
                                "text": [{"id": "t1", "text": "山水", "box": {"x": 0, "y": 0, "width": 400, "height": 80}, "style": style},
                                         {"id": "t2", "text": "AB", "box": {"x": 0, "y": 100, "width": 400, "height": 80},
                                          "style": {**style, "fontFamily": "Test Latin", "fontWeight": 700}}]}]}
        (layout / "editable-layout-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        result = subprocess.run([node, str(SCRIPTS / "compile_editable_pptx.mjs"), str(self.project)], cwd=SKILL_ROOT,
                                capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        with zipfile.ZipFile(self.project / "exports" / "proposal-editable.pptx") as pptx:
            xml = pptx.read("ppt/slides/slide1.xml").decode("utf-8")
        self.assertIn('typeface="Test Sans Medium"', xml)
        self.assertRegex(xml, r'<a:rPr[^>]*b="1"[^>]*>(?:(?!</a:rPr>).)*typeface="Test Latin"')

    def test_fetch_takes_a_font_out_of_a_release_zip(self) -> None:
        archive = self.tmp / "release.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("smiley-sans-v2/SmileySans-Oblique.ttf", b"font-bytes")
        dest = self.tmp / "out" / "SmileySans-Oblique.ttf"
        font_sets.download(archive.as_uri(), dest, "SmileySans-Oblique.ttf")
        self.assertEqual(dest.read_bytes(), b"font-bytes")

    def test_status_fails_when_a_font_is_missing(self) -> None:
        (self.fonts / "TestSans-Medium.ttf").unlink()
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(font_sets.cmd_status(TEST_MANIFEST, ["t"]), 1)
        self.assertIn("Test Sans 500 normal: 缺", out.getvalue())


if __name__ == "__main__":
    unittest.main()
