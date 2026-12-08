"""Editable delivery HTML: built from approved pages after final assembly, and edits that come back are listed."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build_editable_deck.py"


def png(width: int = 4, height: int = 4) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return len(data).to_bytes(4, "big") + kind + data + zlib.crc32(kind + data).to_bytes(4, "big")
    rows = b"".join(b"\x00" + b"\x20\x40\x60" * width for _ in range(height))
    header = width.to_bytes(4, "big") + height.to_bytes(4, "big") + bytes([8, 2, 0, 0, 0])
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


PIXEL = png()

CHAPTER_A = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<title>测试提案</title>
<link rel="stylesheet" href="../review-editor/editor.css" data-review-hook>
<style>
:root { --accent: #C98B4B; }
body { display: flex; flex-direction: column; gap: 40px; color: #eee; font-family: serif; }
.slide-canvas { width: 1920px; height: 1080px; position: relative; background: url(../../assets/bg.png); }
h1 { color: var(--accent); animation: rise 1s; }
@keyframes rise { from { opacity: 0 } to { opacity: 1 } }
@media print { h1 { color: black } }
</style>
<script type="module" src="../review-editor/loader.js" data-review-hook></script>
</head>
<body>
<section class="slide-canvas" data-slide-id="P01"><h1 data-edit-id="P01.t01">规模 &amp; 信任</h1><img src="../../assets/logo.png" alt="" />
<svg viewBox="0 0 10 10"><path d="M0 0L10 10" /></svg><p data-edit-id="P01.t02">第一段<br/>第二行</p></section>
<section class="slide-canvas" data-slide-id="P03"><h1>收尾</h1></section>
</body>
</html>
"""


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class EditableDeckTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name) / "提案 项目"
        p = self.project
        for d in ("deck/chapters", "deck/assembly-ready/pages", "assets", "content"):
            (p / d).mkdir(parents=True)
        (p / "assets/bg.png").write_bytes(PIXEL)
        (p / "assets/logo.png").write_bytes(PIXEL)
        (p / "deck/assembly-ready/pages/P02.png").write_bytes(PIXEL)
        a = p / "deck/chapters/a.html"
        a.write_text(CHAPTER_A, encoding="utf-8")
        b = p / "deck/chapters/b.html"
        b.write_text(CHAPTER_A.replace("#C98B4B", "#E2483D").replace('data-slide-id="P01"', 'data-slide-id="X01"'),
                     encoding="utf-8")
        (p / "content/speaker-notes.md").write_text(
            "# 讲稿\n\n## P01 | 开场\n- **先讲规模**，再讲方法。\n\n## P02 | 图片页\n- 停三秒。\n", encoding="utf-8")
        pages = [
            {"slide_id": "P01", "status": "ready", "ready_png_path": "deck/assembly-ready/pages/P02.png",
             "review_html_path": "deck/chapters/a.html", "review_html_sha256": sha(a)},
            {"slide_id": "P02", "status": "ready", "ready_png_path": "deck/assembly-ready/pages/P02.png"},
            {"slide_id": "P03", "status": "ready", "ready_png_path": "deck/assembly-ready/pages/P02.png",
             "review_html_path": "deck/chapters/b.html", "review_html_sha256": sha(b)},
        ]
        self.write("deck/assembly-ready/manifest.json", {"status": "final_approved", "pages": pages})
        self.write("deck/deck-spec.json", {"slides": [{"slide_id": s} for s in ("P01", "P02", "P03")]})
        self.write("project-state.json", {"assembly": {"status": "final_approved"}})

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def write(self, rel: str, data: dict) -> None:
        (self.project / rel).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def run_cmd(self, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        res = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True)
        out = res.stdout.decode("utf-8", errors="replace") + res.stderr.decode("utf-8", errors="replace")
        if check:
            self.assertEqual(res.returncode, 0, out)
        res.out = out  # type: ignore[attr-defined]
        return res

    def build(self) -> str:
        self.run_cmd("build", str(self.project))
        return (self.project / "exports/proposal-editable.html").read_text(encoding="utf-8")

    def test_needs_final_assembly_approval(self) -> None:
        self.write("project-state.json", {"assembly": {"status": "collecting"}})
        res = self.run_cmd("build", str(self.project), check=False)
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("final_approved", res.out)

    def test_build_puts_approved_pages_in_one_editable_file(self) -> None:
        doc = self.build()
        ids = re.findall(r'<section[^>]*data-slide-id="([^"]+)"', doc)
        self.assertEqual(ids, ["P01", "P02", "P03"])
        self.assertTrue(re.search(r'<meta charset="utf-8">\n<script data-oe-editor>', doc))
        for tag in re.findall(r"<section[^>]*>", doc):
            self.assertIn("slide", re.search(r'class="([^"]*)"', tag).group(1).split())
        self.assertNotIn("data-edit-id", doc)
        self.assertNotIn("data-review-hook", doc)
        self.assertNotIn("../../assets", doc)  # every image is inside the file
        self.assertIn('src="data:image/', doc)
        self.assertIn('url("data:image/', doc)
        self.assertIn("<aside data-notes hidden>先讲规模，再讲方法。</aside>", doc)
        self.assertIn('class="slide qf-image-page" data-slide-id="P02"', doc)  # P02 was approved as a PNG
        self.assertIn("▶ 放映", doc)  # a visible present button, not only F5
        self.assertIn("从当前页", doc)

    def test_different_page_styles_are_kept_apart(self) -> None:
        doc = self.build()
        self.assertEqual(re.sub(r"<script data-oe-editor>.*?</script>", "", doc, flags=re.S).count("@scope ("), 2)
        self.assertIn('data-qf-src="0"', doc)
        self.assertIn('data-qf-src="1"', doc)
        page = re.sub(r"<script data-oe-editor>.*?</script>", "", doc, flags=re.S)
        css = page[page.index("<style>"):page.index("</style>")]
        self.assertLess(css.index("@keyframes rise"), css.index("@scope ("))  # hoisted out of the scope
        self.assertIn(":scope{color: #eee;font-family: serif}", css)  # body layout rules do not land on the page
        self.assertNotIn("flex-direction", css)

    def test_diff_ignores_serializer_noise_and_lists_real_edits(self) -> None:
        doc = self.build()
        returned = Path(self.tmp.name) / "改回来.html"
        # what the editor's Ctrl+S produces: same document, different markup spelling
        noisy = doc.replace('<path d="M0 0L10 10" />', '<path d="M0 0L10 10"></path>')
        noisy = noisy.replace(" />", ">").replace("<br/>", "<br>").replace("&amp;", "&#38;")
        returned.write_text(noisy, encoding="utf-8")
        self.assertIn("没有改动", self.run_cmd("diff", str(self.project), str(returned)).out)

        edited = noisy.replace("第二行", "第二行（改）").replace("停三秒。", "停五秒。")
        edited = edited.replace('<h1>收尾</h1>', '<h1 style="translate:40px 0">收尾</h1>')
        returned.write_text(edited, encoding="utf-8")
        out = self.run_cmd("diff", str(self.project), str(returned)).out
        self.assertIn("## P01", out)
        self.assertIn("+ 第二行（改）", out)
        self.assertIn("## P02", out)
        self.assertIn("讲稿改了", out)
        self.assertIn("## P03", out)
        self.assertIn("版式或样式改了", out)

        returned.write_text(re.sub(r'<section class="slide qf-image-page".*?</section>', "", edited, flags=re.S),
                            encoding="utf-8")
        self.assertIn("P02：这一页被删掉了", self.run_cmd("diff", str(self.project), str(returned)).out)


    def test_files_written_on_windows(self) -> None:
        """BOM + CRLF files, backslash and percent-encoded image paths, and a GBK console."""
        p = self.project
        for rel in ("deck/assembly-ready/manifest.json", "deck/deck-spec.json", "project-state.json",
                    "content/speaker-notes.md"):
            text = (p / rel).read_text(encoding="utf-8").replace("\n", "\r\n")
            (p / rel).write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))
        (p / "assets/产品 图.png").write_bytes(PIXEL)
        a = p / "deck/chapters/a.html"
        html_text = CHAPTER_A.replace('src="../../assets/logo.png"', r'src="..\..\assets\logo.png"')
        html_text = html_text.replace("font-family: serif", 'font-family: "PingFang SC", serif')
        html_text = html_text.replace("<h1>收尾</h1>", "<h1>收尾</h1><img src=\"../../assets/%E4%BA%A7%E5%93%81%20%E5%9B%BE.png\">")
        a.write_bytes(b"\xef\xbb\xbf" + html_text.replace("\n", "\r\n").encode("utf-8"))
        manifest = json.loads((p / "deck/assembly-ready/manifest.json").read_text(encoding="utf-8-sig"))
        manifest["pages"][0]["review_html_sha256"] = sha(a)
        self.write("deck/assembly-ready/manifest.json", manifest)
        b = p / "deck/chapters/b.html"
        b.write_bytes(html_text.replace('data-slide-id="P01"', 'data-slide-id="X01"').replace("\n", "\r\n").encode("utf-8"))
        manifest["pages"][2]["review_html_sha256"] = sha(b)
        self.write("deck/assembly-ready/manifest.json", manifest)

        env = {**os.environ, "PYTHONIOENCODING": "gbk", "PYTHONUTF8": "0"}
        res = subprocess.run([sys.executable, str(SCRIPT), "build", str(p)], capture_output=True, env=env)
        out = res.stdout.decode("utf-8")  # the script prints UTF-8 even on a legacy console
        self.assertEqual(res.returncode, 0, out + res.stderr.decode("utf-8", errors="replace"))
        self.assertIn("可改版 HTML", out)
        self.assertIn("Mac 专有字体（PingFang SC）", out)  # Windows will substitute it
        raw = (p / "exports/proposal-editable.html").read_bytes()
        self.assertNotIn(b"\r\n", raw)
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        doc = raw.decode("utf-8")
        self.assertNotIn("assets", re.sub(r"<script data-oe-editor>.*?</script>", "", doc, flags=re.S))
        self.assertIn("<aside data-notes hidden>先讲规模，再讲方法。</aside>", doc)

        returned = Path(self.tmp.name) / "Edge 存回.html"
        returned.write_bytes(b"\xef\xbb\xbf" + doc.replace("\n", "\r\n").encode("utf-8"))
        res = subprocess.run([sys.executable, str(SCRIPT), "diff", str(p), str(returned)], capture_output=True, env=env)
        self.assertIn("没有改动", res.stdout.decode("utf-8"))

if __name__ == "__main__":
    unittest.main()
