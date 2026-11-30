from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "build_spatial_layers.py"

try:
    import cv2  # noqa: F401
    import numpy as np
    from PIL import Image
    HAVE_CV = True
except ImportError:  # pragma: no cover - optional dependency
    HAVE_CV = False


def _scene(w: int = 320, h: int = 180, x: int = 140) -> "np.ndarray":
    """白墙 + 台面 + 一个黄色"瓶子"。"""
    img = np.full((h, w, 3), 240, np.uint8)
    img[164:] = (205, 208, 210)
    img[90:160, x:x + 30] = (40, 190, 235)  # BGR 黄
    return img


@unittest.skipUnless(HAVE_CV, "需要 numpy / opencv-python / Pillow")
class SpatialLayersTests(unittest.TestCase):
    def test_reference_documents_rules_and_routes_from_presenter(self) -> None:
        ref = (SKILL_ROOT / "references" / "spatial-motion-reserve.md").read_text(encoding="utf-8")
        for key in ("储备", "视频负责", "空场底图", "同一支撑面", "build_spatial_layers.py", "字体", "冻帧"):
            self.assertIn(key, ref)
        presenter = (SKILL_ROOT / "references" / "presenter-html-and-motion.md").read_text(encoding="utf-8")
        self.assertIn("spatial-motion-reserve.md", presenter)

    def test_still_splits_object_out_of_clean_plate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "plate.png"
            cv2.imwrite(str(src), _scene())
            out = Path(tmp) / "layers"
            res = subprocess.run([sys.executable, str(SCRIPT), "still", str(src), "--out", str(out),
                                  "--shelf-y", "162", "--top", "20", "--min-area", "20"],
                                 capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            meta = json.loads((out / "layers.json").read_text(encoding="utf-8"))
            x, y, w, h = meta["objects_rect"]
            self.assertLessEqual(abs(x - 140), 3)
            self.assertLessEqual(abs(w - 30), 6)
            # 空场底图里物体被补成墙色
            plate = np.array(Image.open(out / "plate.webp").convert("RGB")).astype(int)
            self.assertLess(abs(plate[125, 155] - 240).max(), 14)
            # 物体层保留了物体颜色和不透明度
            obj = np.array(Image.open(out / "objects.webp").convert("RGBA"))
            self.assertGreater(obj[obj.shape[0] // 2, obj.shape[1] // 2, 3], 200)
            # 深度：墙远、台面近
            d = np.array(Image.open(out / "depth.png"))
            self.assertLess(d[10, 10], d[-1, 10])

    def test_still_reads_image_under_chinese_path(self) -> None:
        # cv2.imread 在 Windows 上读不了中文路径；脚本改用字节读取 + imdecode
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "提案素材" / "封面"
            folder.mkdir(parents=True)
            ok, buf = cv2.imencode(".png", _scene())
            self.assertTrue(ok)
            src = folder / "底图.png"
            src.write_bytes(buf.tobytes())
            out = folder / "图层"
            res = subprocess.run([sys.executable, str(SCRIPT), "still", str(src), "--out", str(out),
                                  "--shelf-y", "162", "--top", "20", "--min-area", "20"],
                                 capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertTrue((out / "objects.webp").is_file())

    def test_script_avoids_platform_specific_io(self) -> None:
        src = SCRIPT.read_text(encoding="utf-8")
        self.assertNotIn("cv2.imread(", src)
        self.assertIn('encoding="utf-8"', src)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "需要 ffmpeg")
    def test_video_packs_color_over_matte_and_last_frame_layers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "clip.mp4"
            enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "320x180",
                                    "-r", "12", "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(src)],
                                   stdin=subprocess.PIPE)
            for i in range(12):
                enc.stdin.write(_scene(x=100 + i * 4).tobytes())
            enc.stdin.close()
            enc.wait()
            out = Path(tmp) / "v"
            res = subprocess.run([sys.executable, str(SCRIPT), "video", str(src), "--out", str(out),
                                  "--shelf-y", "162", "--top", "20", "--min-area", "20"],
                                 capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            meta = json.loads((out / "layers.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["video"]["size"], [320, 180])
            self.assertTrue((out / "packed.mp4").is_file())
            self.assertTrue((out / "last" / "objects.webp").is_file())
            probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                               "stream=width,height", "-of", "json", str(out / "packed.mp4")],
                                              capture_output=True, text=True, check=True).stdout)["streams"][0]
            self.assertEqual((probe["width"], probe["height"]), (320, 360))


if __name__ == "__main__":
    unittest.main()
