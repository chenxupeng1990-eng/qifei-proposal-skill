"""储备动效「D 穿行」：拆层、打包、验收指标，以及讲解台的页内步进。"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_ROOT / "scripts"
SCRIPT = SCRIPTS / "build_walkthrough.py"
sys.path.insert(0, str(SCRIPTS))

try:
    import cv2  # noqa: F401
    import numpy as np
    from PIL import Image
    HAVE_CV = True
except ImportError:  # pragma: no cover - optional dependency
    HAVE_CV = False

ENV = {**os.environ, "PYTHONIOENCODING": "utf-8"}


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), *args], text=True, encoding="utf-8", errors="replace", capture_output=True, env=ENV, check=False)


def green_card(path: Path) -> None:
    """绿幕上一块实心方块 + 一个空心圆环（模拟玻璃瓶身）+ 右半边一根门柱。"""
    img = np.zeros((120, 240, 3), np.uint8)
    img[:] = (0, 255, 0)
    img[20:60, 20:60] = (180, 60, 40)
    cv2.circle(img, (100, 60), 25, (200, 200, 200), 4)
    img[:, 220:236] = (90, 60, 40)
    Image.fromarray(img).save(path)


def mountain(path: Path) -> None:
    """上半平滑天空渐变，下半一座深色三角山。"""
    h, w = 120, 200
    img = np.zeros((h, w, 3), np.uint8)
    for y in range(h):
        img[y] = (150 + y // 3, 190 + y // 4, 240)
    pts = np.array([[0, h], [100, 50], [200, h]], np.int32)
    cv2.fillPoly(img, [pts], (60, 90, 70))
    Image.fromarray(img).save(path)


def spec_for(tmp: Path) -> dict:
    layers = tmp / "layers"
    layers.mkdir(exist_ok=True)
    for name, color in (("a", (200, 220, 240, 255)), ("b", (240, 230, 210, 255)), ("post", (60, 40, 30, 255))):
        Image.new("RGBA", (64, 36), color).save(layers / f"{name}.webp")
    return {
        "slide_key": "origin",
        "planes": 2,
        "scenes": [
            {"id": "one", "layers": [{"src": "layers/a.webp", "plane": 0, "exit": {"s": 1.05}}],
             "text": {"plane": 0, "html": '<h1 data-text-role="display">ONE</h1>'}},
            {"id": "two", "sweeper": {"src": "layers/post.webp", "spine": 5, "from": 105, "to": 0},
             "layers": [{"src": "layers/b.webp", "plane": 1, "enter": {"s": 1.05}}],
             "text": {"plane": 1, "reveal": "lines", "html": '<p data-line data-text-role="body">TWO</p>'}},
        ],
    }


class WalkthroughDocsTests(unittest.TestCase):
    def test_reference_documents_walkthrough_rules(self) -> None:
        ref = (SKILL_ROOT / "references" / "spatial-motion-reserve.md").read_text(encoding="utf-8")
        for key in ("D 穿行", "build_walkthrough.py", "walkthrough_qa.mjs", "canvas", "露底", "门柱", "有头", "slide_key"):
            self.assertIn(key, ref)
        presenter = (SKILL_ROOT / "references" / "presenter-html-and-motion.md").read_text(encoding="utf-8")
        self.assertIn("registerStepper", presenter)
        self.assertIn("穿行", presenter)

    def test_presenter_runtime_has_page_steps_and_motion_toggle(self) -> None:
        from build_presenter_html import build_html
        html = build_html(brand_name="B", subtitle="", chapters=[["CH01", "一", "One", 1, 1]],
                          slides=[{"id": "P01", "key": "P01", "num": 1, "ch_id": "CH01", "img_zh": ""}],
                          langs=["zh"], motion_js="<script></script>")
        for key in ("registerStepper", "function advance(dir)", 'go(ni, false, dir < 0 ? "last" : 0)',
                    "type: \"sync\", idx, lang, blackout, step", "setMotion(!motionOn)", "type === \"motion\""):
            self.assertIn(key, html)


@unittest.skipUnless(HAVE_CV, "需要 numpy / opencv-python / Pillow")
class WalkthroughLayerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="穿行 测试_"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def alpha(self, path: Path) -> "np.ndarray":
        return np.asarray(Image.open(path).convert("RGBA"))[..., 3]

    def test_key_removes_green_and_keeps_solid(self) -> None:
        src = self.tmp / "绿幕.png"
        green_card(src)
        out = self.tmp / "out" / "layer.webp"
        res = run("key", str(src), "--out", str(out))
        self.assertEqual(res.returncode, 0, res.stderr)
        a = self.alpha(out)
        self.assertGreater(a[40, 40], 240)   # 方块中心不透明
        self.assertLess(a[5, 120], 10)        # 绿幕全透
        self.assertLess(a[60, 100], 10)       # 圆环内部默认是透明的
        rgb = np.asarray(Image.open(out).convert("RGB")).astype(int)
        self.assertLess(rgb[40, 40, 1] - max(rgb[40, 40, 0], rgb[40, 40, 2]), 20)  # 没有绿色溢出

    def test_key_fills_enclosed_holes_from_full_image(self) -> None:
        src = self.tmp / "g.png"
        green_card(src)
        full = self.tmp / "full.png"
        Image.new("RGB", (240, 120), (10, 120, 200)).save(full)
        out = self.tmp / "glass.webp"
        res = run("key", str(src), "--out", str(out), "--fill-holes", "4000", "--fill-from", str(full))
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertGreater(json.loads(res.stdout)["filled_hole_px"], 500)
        a = self.alpha(out)
        self.assertGreater(a[60, 100], 240)   # 圆环内部补成不透明
        px = np.asarray(Image.open(out).convert("RGB"))[60, 100].astype(int)
        self.assertLess(abs(px[2] - 200), 30)  # 颜色取自整图
        self.assertLess(a[5, 5], 10)           # 外面的绿幕不会被补

    def test_key_keep_side_splits_posts(self) -> None:
        src = self.tmp / "g.png"
        green_card(src)
        right = self.tmp / "R.webp"
        res = run("key", str(src), "--out", str(right), "--keep", "right")
        self.assertEqual(res.returncode, 0, res.stderr)
        a = self.alpha(right)
        self.assertLess(a[40, 40], 10)
        self.assertGreater(a[60, 228], 240)
        self.assertEqual(json.loads(res.stdout)["solid_x"][0] >= 120, True)

    def test_sky_split_puts_ridge_in_front_and_extends_sky(self) -> None:
        src = self.tmp / "m.png"
        mountain(src)
        front, back = self.tmp / "mid.webp", self.tmp / "sky.webp"
        res = run("sky", str(src), "--out-front", str(front), "--out-back", str(back))
        self.assertEqual(res.returncode, 0, res.stderr)
        a = self.alpha(front)
        self.assertLess(a[20, 100], 10)        # 天空透明
        self.assertGreater(a[110, 100], 240)   # 山体不透明
        sky = np.asarray(Image.open(back).convert("RGB")).astype(int)
        self.assertGreater(sky[110, 100, 2], 200)  # 山的位置被天空色填上，不是深色山体

    def test_pack_validates_and_builds_presenter_bundle(self) -> None:
        spec = spec_for(self.tmp)
        bad = json.loads(json.dumps(spec))
        bad["scenes"][1].pop("sweeper")
        bad["scenes"][0]["text"]["html"] = "<img src=x onerror=alert(1)>"
        (self.tmp / "bad.json").write_text(json.dumps(bad), encoding="utf-8")
        res = run("pack", str(self.tmp / "bad.json"), "--out-dir", str(self.tmp / "bad"))
        self.assertEqual(res.returncode, 1)
        self.assertIn("sweeper", res.stderr)
        self.assertIn("脚本", res.stderr)

        (self.tmp / "ok.json").write_text(json.dumps(spec), encoding="utf-8")
        out = self.tmp / "pack"
        res = run("pack", str(self.tmp / "ok.json"), "--out-dir", str(out))
        self.assertEqual(res.returncode, 0, res.stderr)
        js = (out / "motion.js").read_text(encoding="utf-8")
        self.assertIn("QIFEI_WALKTHROUGHS", js)
        self.assertIn("data:image/webp;base64,", js)
        self.assertIn("registerStepper", js)
        self.assertNotIn("layers/a.webp", js)
        self.assertIn(".wt-root", (out / "motion.css").read_text(encoding="utf-8"))
        self.assertIn("wt-stage", (out / "preview.html").read_text(encoding="utf-8"))

    def test_qa_metrics(self) -> None:
        from build_walkthrough import blank_ratio, contrast_report
        dark_on_white = contrast_report({"color": "rgb(20, 20, 20)", "role": "body"}, np.full((20, 60, 3), 245, np.float32))
        self.assertTrue(dark_on_white["ok"])
        grey_on_white = contrast_report({"color": "rgb(170, 170, 170)", "role": "body"}, np.full((20, 60, 3), 245, np.float32))
        self.assertFalse(grey_on_white["ok"])
        frame = np.full((10, 10, 3), 200, np.uint8)
        frame[:5] = (20, 18, 16)
        self.assertAlmostEqual(blank_ratio(frame), 0.5)

        qa = self.tmp / "qa"
        (qa / "text").mkdir(parents=True)
        Image.new("RGB", (60, 20), (245, 245, 245)).save(qa / "text" / "t.png")
        (qa / "text_boxes.json").write_text(json.dumps([{"file": "text/t.png", "color": "rgb(20,20,20)", "role": "body",
                                                         "view": "1440x900", "p": 0, "text": "正文"}]), encoding="utf-8")
        self.assertEqual(run("qa", str(qa)).returncode, 1)  # 没录帧不算通过
        self.assertEqual(run("qa", str(qa), "--allow-no-cast").returncode, 0)
        (qa / "cast").mkdir()
        Image.fromarray(frame).save(qa / "cast" / "0000.png")
        res = run("qa", str(qa))
        self.assertEqual(res.returncode, 1)
        self.assertIn("露底", res.stdout)


@unittest.skipUnless(
    HAVE_CV and shutil.which("node") and (SKILL_ROOT / "node_modules" / "playwright-core").is_dir(),
    "node runtime dependencies are not installed",
)
class WalkthroughPresenterE2ETests(unittest.TestCase):
    def test_arrow_keys_walk_through_steps_before_turning_page(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="穿行 讲解台_"))
        try:
            (tmp / "spec.json").write_text(json.dumps(spec_for(tmp)), encoding="utf-8")
            self.assertEqual(run("pack", str(tmp / "spec.json"), "--out-dir", str(tmp / "pack")).returncode, 0)
            slides = []
            for sid in ("P01", "P02", "P03"):
                Image.new("RGB", (192, 108), (230, 230, 230)).save(tmp / f"{sid}.png")
                slides.append({"slide_id": sid, "title_zh": sid, "img": str(tmp / f"{sid}.png")})
            slides[1]["slide_key"] = "origin"
            (tmp / "manifest.json").write_text(json.dumps({"brand_name": "B", "subtitle": "", "chapters": [["CH01", "一", "One", 1, 3]], "slides": slides}), encoding="utf-8")
            res = subprocess.run([sys.executable, str(SCRIPTS / "build_presenter_html.py"), "--manifest", str(tmp / "manifest.json"),
                                  "--motion-css", str(tmp / "pack" / "motion.css"), "--motion-js", str(tmp / "pack" / "motion.js"),
                                  "--out", str(tmp / "Presenter.html")], text=True, encoding="utf-8", errors="replace", capture_output=True, env=ENV, check=False)
            self.assertEqual(res.returncode, 0, res.stderr)
            res = subprocess.run(["node", str(Path(__file__).with_name("walkthrough-presenter.e2e.mjs")), str(tmp / "Presenter.html"), "P02"],
                                 text=True, encoding="utf-8", errors="replace", capture_output=True, env=ENV, check=False, timeout=180)
            if res.returncode == 3:
                self.skipTest("no Chromium-based browser available")
            self.assertEqual(res.returncode, 0, res.stderr)
            rep = json.loads(res.stdout)
            self.assertEqual(rep["errors"], [])
            got = [(s["label"], s.get("id"), s["step"]) for s in rep["steps"]]
            self.assertEqual([g[1:] for g in got[:6]], [("P01", 0), ("P02", 0), ("P02", 1), ("P03", 0), ("P02", 1), ("P02", 0)])
            self.assertEqual(rep["steps"][2]["counter"], "2 / 3 · 2/2")
            self.assertEqual(rep["steps"][2]["text"], ["two"])
            self.assertFalse(rep["steps"][6]["motion"])
            self.assertEqual(rep["steps"][6]["step"], 1)
            self.assertEqual(rep["steps"][7]["step"], 0)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
