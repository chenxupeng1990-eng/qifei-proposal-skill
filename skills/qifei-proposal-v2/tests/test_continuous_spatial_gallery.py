from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "build_spatial_gallery.py"

try:
    import cv2  # noqa: F401
    import numpy as np
    from PIL import Image  # noqa: F401
    HAVE_CV = True
except ImportError:  # pragma: no cover - optional dependency
    HAVE_CV = False


class ContinuousSpatialGalleryTests(unittest.TestCase):
    def test_reference_and_phase_routing_are_wired(self) -> None:
        ref_path = SKILL_ROOT / "references" / "continuous-spatial-gallery.md"
        self.assertTrue(ref_path.is_file())
        ref = ref_path.read_text(encoding="utf-8")
        for key in (
            "零模糊转场",
            "空间连通 2K 锚点",
            "Omni 1.2 Flash",
            "红蓝创意对抗",
            "样板间测试",
            "遮 Logo 专属度测试",
            "Gate 1",
            "Gate 2",
            "Gate 3",
            "Gate 4",
            "Gate 5",
            "22%–28%",
            "Match-Move",
            "build_spatial_gallery.py",
        ):
            self.assertIn(key, ref, key)

        presenter = (SKILL_ROOT / "references" / "presenter-html-and-motion.md").read_text(encoding="utf-8")
        p05 = (SKILL_ROOT / "phase-packs" / "05-visual-direction.md").read_text(encoding="utf-8")
        p08 = (SKILL_ROOT / "phase-packs" / "08-speaker-export.md").read_text(encoding="utf-8")
        self.assertIn("continuous-spatial-gallery.md", presenter)
        self.assertIn("continuous-spatial-gallery.md", p05)
        self.assertIn("continuous-spatial-gallery.md", p08)

    def test_script_is_cross_platform_safe(self) -> None:
        src = SCRIPT.read_text(encoding="utf-8")
        self.assertNotIn("cv2.imread(", src)
        self.assertNotIn("cv2.imwrite(", src)
        self.assertIn('encoding="utf-8"', src)

    def test_validate_storyboard_enforces_red_team_and_scale_guardrails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            valid = Path(tmp) / "valid.json"
            valid.write_text(
                json.dumps(
                    {
                        "selected_direction": "Direction 02-R · True Parallax Archive",
                        "red_team_verdicts": {
                            "dir01": "KILL - showroom template",
                            "dir02": "REVISE -> PASS",
                        },
                        "design_guardrails": {"product_scale_limit_vh": [22, 28]},
                        "acts": [
                            {
                                "act": 1,
                                "keyframe_file": "assets/anchor01.png",
                                "spatial_connection": "Walk straight through central white plaster arch into Act 02",
                            },
                            {
                                "act": 2,
                                "keyframe_file": "assets/anchor02.png",
                            },
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            res_ok = subprocess.run(
                [sys.executable, str(SCRIPT), "validate-storyboard", str(valid)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(res_ok.returncode, 0, res_ok.stdout + res_ok.stderr)

            bad = Path(tmp) / "bad.json"
            bad.write_text(
                json.dumps(
                    {
                        "selected_direction": "Only one direction",
                        "design_guardrails": {"product_scale_limit_vh": [35, 45]},
                        "acts": [{"act": 1, "keyframe_file": "a1.png"}, {"act": 2}],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            res_bad = subprocess.run(
                [sys.executable, str(SCRIPT), "validate-storyboard", str(bad)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertNotEqual(res_bad.returncode, 0)
            payload = json.loads(res_bad.stdout)
            self.assertEqual(payload["status"], "FAIL")
            self.assertGreaterEqual(len(payload["errors"]), 3)

    @unittest.skipUnless(HAVE_CV, "Requires numpy / opencv-python / Pillow")
    def test_relight_handles_chinese_paths_and_outputs_reflection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "邦迪素材"
            root.mkdir()
            prod = np.zeros((120, 60, 4), dtype=np.uint8)
            prod[10:110, 10:50, :3] = (200, 215, 225)
            prod[10:110, 10:50, 3] = 255
            scene = np.full((180, 320, 3), (235, 228, 220), dtype=np.uint8)

            ok1, b1 = cv2.imencode(".png", prod)
            ok2, b2 = cv2.imencode(".png", scene)
            self.assertTrue(ok1 and ok2)
            prod_path = root / "官方瓶身.png"
            scene_path = root / "终局展厅.png"
            prod_path.write_bytes(b1.tobytes())
            scene_path.write_bytes(b2.tobytes())
            out_dir = root / "光融输出"

            res = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "relight",
                    "--product",
                    str(prod_path),
                    "--scene",
                    str(scene_path),
                    "--tone",
                    "light",
                    "--out-dir",
                    str(out_dir),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertTrue((out_dir / "官方瓶身_relit.png").is_file())
            self.assertTrue((out_dir / "官方瓶身_reflect.png").is_file())

    @unittest.skipUnless(HAVE_CV and shutil.which("ffmpeg"), "Requires opencv-python and ffmpeg")
    def test_zero_blur_stitch_produces_master_and_join_qa(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            seg1 = root / "seg1.mp4"
            seg2 = root / "seg2.mp4"
            for out_p, base_val in ((seg1, 210), (seg2, 225)):
                enc = subprocess.Popen(
                    [
                        "ffmpeg",
                        "-v",
                        "error",
                        "-y",
                        "-f",
                        "rawvideo",
                        "-pix_fmt",
                        "bgr24",
                        "-s",
                        "160x90",
                        "-r",
                        "12",
                        "-i",
                        "-",
                        "-c:v",
                        "libx264",
                        "-pix_fmt",
                        "yuv420p",
                        str(out_p),
                    ],
                    stdin=subprocess.PIPE,
                )
                assert enc.stdin is not None
                for k in range(8):
                    fr = np.full((90, 160, 3), min(255, base_val + k), dtype=np.uint8)
                    enc.stdin.write(fr.tobytes())
                enc.stdin.close()
                enc.wait()

            out_web = root / "master_web.mp4"
            qa_jpg = root / "joins_qa.jpg"
            res = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "stitch",
                    "--clips",
                    str(seg1),
                    str(seg2),
                    "--mode",
                    "zero-blur",
                    "--width",
                    "160",
                    "--height",
                    "90",
                    "--fps",
                    "12",
                    "--hold-frames",
                    "4",
                    "--out-web",
                    str(out_web),
                    "--qa-joins",
                    str(qa_jpg),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            meta = json.loads(res.stdout)
            self.assertEqual(meta["mode"], "zero-blur")
            self.assertEqual(meta["total_frames"], 18)  # 8 + 8 - 2 + 4
            self.assertTrue(out_web.is_file())
            self.assertTrue(qa_jpg.is_file())


if __name__ == "__main__":
    unittest.main()
