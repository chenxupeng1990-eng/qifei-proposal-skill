from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_ROOT / "scripts"
SCRIPT = SCRIPTS / "build_spatial_gallery.py"
sys.path.insert(0, str(SCRIPTS))

import build_spatial_gallery as bsg  # noqa: E402

try:
    import cv2  # noqa: F401
    import numpy as np
    from PIL import Image  # noqa: F401
    HAVE_CV = True
except ImportError:  # pragma: no cover - optional dependency
    HAVE_CV = False


def _write_test_mp4(path: Path, frames: list["np.ndarray"], fps: int = 12, crf: int = 18) -> None:
    h, w = frames[0].shape[:2]
    path.parent.mkdir(parents=True, exist_ok=True)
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
            f"{w}x{h}",
            "-r",
            str(fps),
            "-i",
            "-",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            str(crf),
            str(path),
        ],
        stdin=subprocess.PIPE,
    )
    assert enc.stdin is not None
    for fr in frames:
        enc.stdin.write(fr.tobytes())
    enc.stdin.close()
    rc = enc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg failed writing test video {path}")


class ContinuousSpatialGalleryTests(unittest.TestCase):
    def test_reference_routing_sanitization_and_channel_decoupling(self) -> None:
        ref_path = SKILL_ROOT / "references" / "continuous-spatial-gallery.md"
        self.assertTrue(ref_path.is_file())
        ref = ref_path.read_text(encoding="utf-8")
        for key in (
            "零模糊转场",
            "空间连通 2K 锚点",
            "支持首尾帧过渡",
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
            "portal-wipe",
            "build_spatial_gallery.py",
        ):
            self.assertIn(key, ref, key)

        # No client brand names or hardcoded video model names in public rules
        for forbidden in ("Somatoline", "BONDI WASH", "Omni 1.2 Flash"):
            self.assertNotIn(forbidden, ref, f"Public spec must not leak '{forbidden}'")

        presenter = (SKILL_ROOT / "references" / "presenter-html-and-motion.md").read_text(encoding="utf-8")
        p05 = (SKILL_ROOT / "phase-packs" / "05-visual-direction.md").read_text(encoding="utf-8")
        p08 = (SKILL_ROOT / "phase-packs" / "08-speaker-export.md").read_text(encoding="utf-8")
        self.assertIn("continuous-spatial-gallery.md", presenter)
        self.assertNotIn("Omni 1.2 Flash", presenter)
        self.assertIn("continuous-spatial-gallery.md", p05)
        self.assertIn("continuous-spatial-gallery.md", p08)

    def test_script_is_cross_platform_safe_for_images_and_videos(self) -> None:
        src = SCRIPT.read_text(encoding="utf-8")
        self.assertNotIn("cv2.imread(", src)
        self.assertNotIn("cv2.imwrite(", src)
        self.assertNotIn("cv2.VideoCapture(", src)
        self.assertIn('encoding="utf-8"', src)
        # Windows consoles default to GBK; the script must force UTF-8 on stdout
        # so Chinese messages and CJK paths survive for the caller.
        self.assertIn("reconfigure", src)

    def test_child_stdout_is_utf8_decodable_on_legacy_console_encodings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            storyboard = Path(tmp) / "valid.json"
            storyboard.write_text(
                json.dumps(
                    {
                        "selected_direction": "方向 02-R · 真视差归档",
                        "red_team_verdicts": {
                            "dir01": "KILL - 样板间",
                            "dir02": "REVISE -> PASS",
                        },
                        "design_guardrails": {"product_scale_limit_vh": [22, 28]},
                        "acts": [
                            {"act": 1, "keyframe_file": "a1.png", "spatial_connection": "穿门进入第二幕"},
                            {"act": 2, "keyframe_file": "a2.png"},
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            env = dict(os.environ)
            env.pop("PYTHONIOENCODING", None)
            env.pop("PYTHONUTF8", None)
            proc = subprocess.run(
                [sys.executable, str(SCRIPT), "validate-storyboard", str(storyboard)],
                capture_output=True,
                check=False,
                env=env,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", errors="replace"))
            # A Windows parent decoding this child as UTF-8 must not hit a
            # UnicodeDecodeError, and the CJK direction must survive intact.
            stdout = proc.stdout.decode("utf-8")
            self.assertIn("方向 02-R", stdout)

    def test_missing_ffmpeg_exits_cleanly_with_code_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dummy = Path(tmp) / "a.mp4"
            dummy.write_bytes(b"")
            with patch("build_spatial_gallery.shutil.which", return_value=None):
                rc = bsg.main(["track", "--video", str(dummy), "--out", str(Path(tmp) / "t.json")])
            self.assertEqual(rc, 2)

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
                errors="replace",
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
                errors="replace",
                check=False,
            )
            self.assertNotEqual(res_bad.returncode, 0)
            payload = json.loads(res_bad.stdout)
            self.assertEqual(payload["status"], "FAIL")
            self.assertGreaterEqual(len(payload["errors"]), 3)

    @unittest.skipUnless(HAVE_CV, "Requires numpy / opencv-python / Pillow")
    def test_relight_handles_chinese_paths_and_outputs_reflection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "画廊素材"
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
                errors="replace",
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertTrue((out_dir / "官方瓶身_relit.png").is_file())
            self.assertTrue((out_dir / "官方瓶身_reflect.png").is_file())

    @unittest.skipUnless(HAVE_CV and shutil.which("ffmpeg") and shutil.which("ffprobe"), "Requires opencv and ffmpeg")
    def test_stitch_preserves_native_resolution_supports_portal_wipe_and_chinese_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "中文项目"
            seg1 = root / "第一幕.mp4"
            seg2 = root / "第二幕.mp4"
            # Non-720p native size (384x216) to prove stitch follows input native resolution
            _write_test_mp4(seg1, [np.full((216, 384, 3), 200 + k, dtype=np.uint8) for k in range(8)])
            _write_test_mp4(seg2, [np.full((216, 384, 3), 215 + k, dtype=np.uint8) for k in range(8)])

            out_hq = root / "高清母片.mp4"
            out_web = root / "网页母片.mp4"
            qa_jpg = root / "焊点检验.jpg"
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
                    "--fps",
                    "12",
                    "--hold-frames",
                    "4",
                    "--out-hq",
                    str(out_hq),
                    "--out-web",
                    str(out_web),
                    "--qa-joins",
                    str(qa_jpg),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            meta = json.loads(res.stdout)
            self.assertEqual(meta["resolution"], [384, 216])
            self.assertEqual(meta["total_frames"], 18)  # 8 + 8 - 2 + 4
            # QA sheet holds the four frames around each join: j-4, j-1, j+1, j+4
            for j_center, caps in zip(meta["join_frames"], meta["qa_join_frames"]):
                self.assertEqual(caps, [j_center - 4, j_center - 1, j_center + 1, j_center + 4])
            self.assertTrue(out_hq.is_file() and out_web.is_file() and qa_jpg.is_file())
            info_hq = bsg.probe_video(out_hq)
            self.assertEqual((info_hq["width"], info_hq["height"]), (384, 216))

            # Verify documented portal-wipe fallback mode also works
            out_wipe = root / "wipe.mp4"
            res_wipe = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "stitch",
                    "--clips",
                    str(seg1),
                    str(seg2),
                    "--mode",
                    "portal-wipe",
                    "--overlap",
                    "4",
                    "--hold-frames",
                    "0",
                    "--out-hq",
                    str(out_wipe),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            self.assertEqual(res_wipe.returncode, 0, res_wipe.stdout + res_wipe.stderr)
            self.assertEqual(json.loads(res_wipe.stdout)["total_frames"], 12)  # 8 + 8 - 4

    @unittest.skipUnless(HAVE_CV and shutil.which("ffmpeg") and shutil.which("ffprobe"), "Requires opencv and ffmpeg")
    def test_compose_preserves_native_1080p_1px_detail_and_enforces_frame_parity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            master = root / "stripe_1080p.mp4"
            # Build 1920x1080 1px alternating vertical stripes (exact reviewer stress test!)
            stripe = np.zeros((1080, 1920, 3), dtype=np.uint8)
            stripe[:, ::2, :] = 255
            _write_test_mp4(master, [stripe, stripe, stripe], fps=24, crf=10)

            ov_dir = root / "overlays"
            ov_dir.mkdir()
            empty_ov = np.zeros((1080, 1920, 4), dtype=np.uint8)
            ok, buf = cv2.imencode(".png", empty_ov)
            self.assertTrue(ok)
            for idx in range(2):  # Intentionally 2 overlays vs 3 master frames -> must FAIL
                (ov_dir / f"ov_{idx:04d}.png").write_bytes(buf.tobytes())

            out_fail = root / "fail.mp4"
            res_fail = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "compose",
                    "--master",
                    str(master),
                    "--overlays-dir",
                    str(ov_dir),
                    "--tone",
                    "none",
                    "--out",
                    str(out_fail),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            self.assertNotEqual(res_fail.returncode, 0)
            self.assertIn("Frame count mismatch", res_fail.stderr)

            # Add 3rd overlay -> must succeed and retain 1px horizontal detail (>> 83.6 from 720p downscale!)
            (ov_dir / "ov_0002.png").write_bytes(buf.tobytes())
            out_ok = root / "out_1080p.mp4"
            res_ok = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "compose",
                    "--master",
                    str(master),
                    "--overlays-dir",
                    str(ov_dir),
                    "--tone",
                    "none",
                    "--grain-sigma",
                    "0",
                    "--crf",
                    "10",
                    "--out",
                    str(out_ok),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            self.assertEqual(res_ok.returncode, 0, res_ok.stdout + res_ok.stderr)
            out_frames = list(bsg.iter_video_frames(out_ok))
            self.assertEqual(len(out_frames), 3)
            self.assertEqual(out_frames[0].shape[:2], (1080, 1920))
            horiz_diff = float(np.abs(np.diff(out_frames[0][:, :, 0].astype(np.float32), axis=1)).mean())
            self.assertGreater(horiz_diff, 190.0, f"1080p 1px detail lost (horiz_diff={horiz_diff:.1f})")

    @unittest.skipUnless(HAVE_CV and shutil.which("ffmpeg") and shutil.which("ffprobe"), "Requires opencv and ffmpeg")
    def test_track_honors_start_frame_and_fails_loudly_on_dark_scene(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1) Video with expanding bright opening starting from frame 4
            bright_mp4 = root / "opening.mp4"
            frames = []
            for i in range(10):
                fr = np.full((180, 320, 3), 60, dtype=np.uint8)
                half_w = 30 + i * 5
                fr[20:140, 160 - half_w : 160 + half_w] = (245, 240, 235)
                frames.append(fr)
            _write_test_mp4(bright_mp4, frames, fps=12)

            track_json = root / "track.json"
            res = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "track",
                    "--video",
                    str(bright_mp4),
                    "--cue",
                    "bright-opening",
                    "--start-frame",
                    "4",
                    "--out",
                    str(track_json),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            tr = json.loads(track_json.read_text(encoding="utf-8"))
            self.assertEqual(tr["start_frame"], 4)
            self.assertEqual(tr["tracked_frames"], 6)
            self.assertEqual(tr["frame_indices"], [4, 5, 6, 7, 8, 9])
            self.assertLess(tr["scales"][0], tr["scales"][-1])
            self.assertEqual(tr["scales"][-1], 1.0)

            # 2) Uniform dark video (no sky / no bright opening) -> must FAIL loudly, never silently freeze
            dark_mp4 = root / "dark_uniform.mp4"
            _write_test_mp4(dark_mp4, [np.full((180, 320, 3), 24, dtype=np.uint8) for _ in range(6)], fps=12)
            res_dark = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "track",
                    "--video",
                    str(dark_mp4),
                    "--cue",
                    "sky",
                    "--out",
                    str(root / "dark_track.json"),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            self.assertNotEqual(res_dark.returncode, 0)
            self.assertIn("Tracking failed", res_dark.stderr)


if __name__ == "__main__":
    unittest.main()
