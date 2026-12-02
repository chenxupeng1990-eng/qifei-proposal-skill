#!/usr/bin/env python3
"""
Continuous Spatial Gallery Toolkit for qifei-proposal-v2:
  - validate-storyboard : Enforce Gate 1 rules (Red-Team Devil's Advocate verdicts,
                          spatial continuity links, 22-28vh product scale guardrail).
  - stitch              : Streaming zero-blur direct stitching of shared-2K-anchor
                          First-to-Last Frame video segments (Route A primary) +
                          optional fallback portal-glass / portal-wipe modes, keeping
                          native input resolution for HQ master and scrub-ready H.264
                          (-g 8 -bf 0) for web master.
  - relight             : Automatic finale ambient light sampling + edge light-wrap &
                          soft tabletop reflection for real official product cutouts.
  - track               : Match-Move scale curve tracker honoring --start-frame,
                          supporting bright-opening / sky / optical-scale cues, with
                          explicit failure when tracking is unreliable.
  - compose             : Streaming 1080p (or native master resolution) 24fps alpha
                          compositing of transparent overlays with unified 35mm grain
                          and strict frame-count parity enforcement.

Cross-platform Unicode safety (Windows & macOS):
  - Never calls cv2.imread, cv2.imwrite, or cv2.VideoCapture.
  - Reads/writes images via Path.read_bytes()/write_bytes() + cv2.imdecode/imencode.
  - Decodes/encodes videos via streaming ffmpeg/ffprobe pipes (O(1) memory).
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterator

# Windows consoles default to GBK (cp936). Every command here prints Chinese
# messages and CJK file paths, so force UTF-8 on the standard streams before
# anything is written. Without this the output is unreadable in a Windows
# terminal and breaks callers that decode the child's stdout as UTF-8.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):  # pragma: no cover - very old/odd streams
        pass

try:
    import cv2
    import numpy as np
    from PIL import Image
except ImportError:  # pragma: no cover - optional when only running validate-storyboard
    cv2 = None  # type: ignore[assignment]
    np = None  # type: ignore[assignment]
    Image = None  # type: ignore[assignment]


class DependencyError(RuntimeError):
    """Raised when required external CLI or Python packages are missing."""


def _require_cv() -> None:
    if cv2 is None or np is None or Image is None:
        raise DependencyError(
            "缺少图像处理依赖（opencv-python / numpy / Pillow）。请先安装："
            " python3 -m pip install opencv-python-headless numpy Pillow"
        )


def _require_ffmpeg() -> tuple[str, str]:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    missing = [name for name, path in (("ffmpeg", ffmpeg), ("ffprobe", ffprobe)) if not path]
    if missing:
        raise DependencyError(
            f"未找到系统命令：{', '.join(missing)}。请先安装 FFmpeg 并确保其位于 PATH 中"
            "（macOS: brew install ffmpeg；Windows: winget install Gyan.FFmpeg）。"
        )
    assert ffmpeg is not None and ffprobe is not None
    return ffmpeg, ffprobe


def read_image_unicode(path: Path, flags: int) -> "np.ndarray":
    _require_cv()
    raw = np.frombuffer(path.read_bytes(), dtype=np.uint8)
    img = cv2.imdecode(raw, flags)
    if img is None:
        raise ValueError(f"Failed to decode image: {path}")
    return img


def write_image_unicode(path: Path, img: "np.ndarray", ext: str = ".png", params: list[int] | None = None) -> None:
    _require_cv()
    path.parent.mkdir(parents=True, exist_ok=True)
    ok, buf = cv2.imencode(ext, img, params or [])
    if not ok:
        raise RuntimeError(f"Failed to encode image ({ext}): {path}")
    path.write_bytes(buf.tobytes())


def probe_video(mp4_path: Path) -> dict[str, Any]:
    _, ffprobe = _require_ffmpeg()
    if not mp4_path.is_file():
        raise FileNotFoundError(f"Video file not found: {mp4_path}")
    res = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-count_frames",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,r_frame_rate,nb_read_frames,nb_frames",
            "-of",
            "json",
            str(mp4_path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(f"ffprobe failed on {mp4_path}: {res.stderr.strip()}")
    payload = json.loads(res.stdout)
    streams = payload.get("streams") or []
    if not streams:
        raise RuntimeError(f"No video stream found in {mp4_path}")
    st = streams[0]
    w, h = int(st["width"]), int(st["height"])
    rate_str = str(st.get("r_frame_rate", "24/1"))
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        fps = float(num) / max(float(den), 1.0)
    else:
        fps = float(rate_str)
    nb_str = st.get("nb_read_frames") or st.get("nb_frames")
    nb_frames = int(nb_str) if nb_str and str(nb_str).isdigit() else 0
    return {"width": w, "height": h, "fps": fps, "nb_frames": nb_frames}


def iter_video_frames(mp4_path: Path, size: tuple[int, int] | None = None) -> Iterator["np.ndarray"]:
    """Stream BGR24 frames via ffmpeg pipe (Unicode path safe & O(1) memory)."""
    _require_cv()
    ffmpeg, _ = _require_ffmpeg()
    info = probe_video(mp4_path)
    out_w, out_h = size if size is not None else (info["width"], info["height"])
    cmd = [ffmpeg, "-v", "error", "-i", str(mp4_path)]
    if (out_w, out_h) != (info["width"], info["height"]):
        cmd += ["-vf", f"scale={out_w}:{out_h}:flags=lanczos"]
    cmd += ["-f", "rawvideo", "-pix_fmt", "bgr24", "-"]

    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdout is not None
    frame_bytes = out_w * out_h * 3
    try:
        while True:
            buf = proc.stdout.read(frame_bytes)
            if not buf or len(buf) < frame_bytes:
                break
            yield np.frombuffer(buf, dtype=np.uint8).reshape((out_h, out_w, 3)).copy()
    finally:
        proc.stdout.close()
        err = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
        if proc.stderr:
            proc.stderr.close()
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"ffmpeg decode failed on {mp4_path} (code {rc}): {err.strip()}")


class VideoStreamWriter:
    """Streaming H.264 writer via ffmpeg stdin pipe (O(1) memory, optional resize)."""

    def __init__(self, out_path: Path, width: int, height: int, fps: int = 24, crf: int = 18, scrub: bool = False):
        _require_cv()
        ffmpeg, _ = _require_ffmpeg()
        self.out_path = out_path
        self.width = width
        self.height = height
        out_path.parent.mkdir(parents=True, exist_ok=True)
        extra = ["-g", "8", "-keyint_min", "8", "-bf", "0"] if scrub else []
        self._proc = subprocess.Popen(
            [
                ffmpeg,
                "-y",
                "-v",
                "error",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "bgr24",
                "-s",
                f"{width}x{height}",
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
                "-preset",
                "medium",
                *extra,
                "-movflags",
                "+faststart",
                str(out_path),
            ],
            stdin=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

    def write(self, frame: "np.ndarray") -> None:
        assert self._proc.stdin is not None
        if frame.shape[1] != self.width or frame.shape[0] != self.height:
            frame = cv2.resize(frame, (self.width, self.height), interpolation=cv2.INTER_LANCZOS4)
        self._proc.stdin.write(frame.tobytes())

    def close(self) -> None:
        if self._proc.stdin:
            self._proc.stdin.close()
        err = self._proc.stderr.read().decode("utf-8", errors="replace") if self._proc.stderr else ""
        if self._proc.stderr:
            self._proc.stderr.close()
        rc = self._proc.wait()
        if rc != 0:
            raise RuntimeError(f"ffmpeg encode failed for {self.out_path} (code {rc}): {err.strip()}")


def build_tone_lut(tone: str) -> "np.ndarray | None":
    _require_cv()
    if tone == "none":
        return None
    x = np.linspace(0.0, 1.0, 256, dtype=np.float32)
    if tone == "light":
        sh = np.where(x < 0.84, x, 0.84 + 0.145 * np.tanh((x - 0.84) / 0.18))
        return np.clip((0.55 * x + 0.45 * sh) * 255.0, 0, 255).astype(np.uint8)
    if tone == "dark":
        sh = np.where(x < 0.78, x * 0.96 + 0.015, 0.7638 + 0.21 * np.tanh((x - 0.78) / 0.24))
        return np.clip((0.50 * x + 0.50 * sh) * 255.0, 0, 255).astype(np.uint8)
    return None


# ---------------------------------------------------------------------------
# 1. Gate 1 Storyboard & Red-Team Validator
# ---------------------------------------------------------------------------
def validate_storyboard_data(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["storyboard root must be a JSON object"]

    if not data.get("selected_direction"):
        errors.append("missing 'selected_direction' (must lock one Owner-approved creative direction)")

    verdicts = data.get("red_team_verdicts") or data.get("gate1_red_team_verdicts")
    if not isinstance(verdicts, dict) or len(verdicts) < 2:
        errors.append(
            "missing or incomplete 'red_team_verdicts' (Devil's Advocate Gate requires >= 2 evaluated directions)"
        )

    guardrails = data.get("design_guardrails") or {}
    scale_lim = guardrails.get("product_scale_limit_vh")
    if not (
        isinstance(scale_lim, list)
        and len(scale_lim) == 2
        and all(isinstance(v, (int, float)) for v in scale_lim)
        and 18 <= scale_lim[0] <= scale_lim[1] <= 30
    ):
        errors.append(
            "design_guardrails.product_scale_limit_vh must be a 2-number range within [18, 30] (recommended [22, 28])"
        )

    acts = data.get("acts")
    if not isinstance(acts, list) or len(acts) < 2:
        errors.append("'acts' must contain at least 2 connected rooms/acts")
        return errors

    for idx, act in enumerate(acts):
        if not isinstance(act, dict):
            errors.append(f"acts[{idx}] must be an object")
            continue
        if not act.get("keyframe_file"):
            errors.append(f"acts[{idx}] missing 'keyframe_file' (2K anchor plate required before Gate 2)")
        if idx < len(acts) - 1:
            conn = act.get("spatial_connection") or act.get("portal_out")
            if not conn:
                errors.append(
                    f"acts[{idx}] missing 'spatial_connection' (or 'portal_out') describing physical travel to next room"
                )

    return errors


def cmd_validate_storyboard(args: argparse.Namespace) -> int:
    path = Path(args.storyboard)
    data = json.loads(path.read_text(encoding="utf-8"))
    errors = validate_storyboard_data(data)
    if errors:
        print(json.dumps({"status": "FAIL", "errors": errors}, ensure_ascii=False, indent=2))
        return 1
    print(
        json.dumps(
            {"status": "PASS", "acts": len(data.get("acts", [])), "direction": data.get("selected_direction")},
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


# ---------------------------------------------------------------------------
# 2. Streaming Stitcher: Zero-Blur (Primary) + Portal-Glass / Portal-Wipe (Fallback)
# ---------------------------------------------------------------------------
def _zoom_crop(frame: "np.ndarray", scale: float, cx: float = 0.5, cy: float = 0.5) -> "np.ndarray":
    if abs(scale - 1.0) < 1e-4:
        return frame
    h, w = frame.shape[:2]
    nw, nh = int(round(w * scale)), int(round(h * scale))
    up = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_LINEAR)
    x0 = int(np.clip(round(cx * nw - w * 0.5), 0, max(nw - w, 0)))
    y0 = int(np.clip(round(cy * nh - h * 0.5), 0, max(nh - h, 0)))
    return up[y0 : y0 + h, x0 : x0 + w]


def _shift_frame(frame: "np.ndarray", dx_px: float = 0.0, dy_px: float = 0.0, zoom: float = 1.0) -> "np.ndarray":
    h, w = frame.shape[:2]
    mat = np.array(
        [
            [zoom, 0.0, (1.0 - zoom) * w * 0.5 + dx_px],
            [0.0, zoom, (1.0 - zoom) * h * 0.5 + dy_px],
        ],
        dtype=np.float32,
    )
    return cv2.warpAffine(frame, mat, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT101)


def _radial_glass_refract(frame: "np.ndarray", strength: float, cx: float = 0.5, cy: float = 0.5) -> "np.ndarray":
    if strength <= 1e-4:
        return frame
    h, w = frame.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = xx / w - cx
    ny = yy / h - cy
    r2 = nx * nx + ny * ny
    k = strength * 0.22
    map_x = np.clip((cx + nx * (1.0 - k * r2)) * w, 0, w - 1)
    map_y = np.clip((cy + ny * (1.0 - k * r2)) * h, 0, h - 1)
    warped = cv2.remap(frame, map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT101)
    sigma = strength * 7.0
    if sigma > 0.4:
        warped = cv2.GaussianBlur(warped, (0, 0), sigmaX=sigma, sigmaY=sigma)
    return warped


def _blend_seam_pair(
    tail_a: list["np.ndarray"],
    head_b: list["np.ndarray"],
    mode: str,
) -> list["np.ndarray"]:
    ov = min(len(tail_a), len(head_b))
    if ov == 0:
        return tail_a + head_b
    if mode == "zero-blur":
        # 2-frame micro pixel alignment only absorbs H.264 delta across identical 2K anchors (0 blur, 0 zoom)
        if ov >= 2:
            return [
                cv2.addWeighted(tail_a[-2], 0.67, head_b[0], 0.33, 0),
                cv2.addWeighted(tail_a[-1], 0.33, head_b[1], 0.67, 0),
            ]
        return [cv2.addWeighted(tail_a[0], 0.5, head_b[0], 0.5, 0)]

    bloom = np.array([239.0, 243.0, 245.0], dtype=np.float32)[None, None, :]
    seam: list[np.ndarray] = []
    if mode == "portal-glass":
        for k in range(ov):
            t = (k + 0.5) / float(ov)
            s = t * t * (3.0 - 2.0 * t)
            bell = float(np.sin(t * np.pi)) ** 1.25
            fa = _radial_glass_refract(_zoom_crop(tail_a[k], 1.0 + 0.45 * (t ** 1.35)), bell * 1.05).astype(np.float32)
            fb = _radial_glass_refract(_zoom_crop(head_b[k], 1.0 + 0.20 * ((1.0 - t) ** 1.35)), bell * 0.85).astype(
                np.float32
            )
            mixed = fa * (1.0 - s) + fb * s
            vw = bell * 0.26
            mixed = mixed * (1.0 - vw) + bloom * vw
            seam.append(np.clip(mixed, 0, 255).astype(np.uint8))
        return seam

    if mode == "portal-wipe":
        h, w = tail_a[0].shape[:2]
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        coord = (1.0 - xx / w) * 0.82 + (yy / h) * 0.18
        for k in range(ov):
            t = (k + 0.5) / float(ov)
            s = t * t * (3.0 - 2.0 * t)
            bell = float(np.sin(t * np.pi)) ** 1.3
            fa = _shift_frame(tail_a[k], dx_px=-90.0 * (t ** 1.25), zoom=1.0 + 0.08 * t)
            fb = _shift_frame(head_b[k], dx_px=60.0 * ((1.0 - t) ** 1.25), zoom=1.0 + 0.05 * (1.0 - t))
            if bell > 0.12:
                sig = bell * 4.0
                fa = cv2.GaussianBlur(fa, (0, 0), sigmaX=sig * 1.4, sigmaY=sig * 0.5)
                fb = cv2.GaussianBlur(fb, (0, 0), sigmaX=sig * 1.1, sigmaY=sig * 0.4)
            edge = -0.35 + s * 1.70
            mask = np.clip((edge - coord) / 0.55 + 0.5, 0.0, 1.0)
            mask = mask * mask * (3.0 - 2.0 * mask)
            alpha = (0.55 * mask + 0.45 * s)[..., None].astype(np.float32)
            mixed = fa.astype(np.float32) * (1.0 - alpha) + fb.astype(np.float32) * alpha
            vw = bell * 0.16
            mixed = mixed * (1.0 - vw) + bloom * vw
            seam.append(np.clip(mixed, 0, 255).astype(np.uint8))
        return seam

    raise ValueError(f"Unsupported stitch mode: {mode}")


def cmd_stitch(args: argparse.Namespace) -> int:
    _require_cv()
    _require_ffmpeg()
    clip_paths = [Path(p) for p in args.clips]
    first_info = probe_video(clip_paths[0])
    target_w = args.width if args.width is not None else first_info["width"]
    target_h = args.height if args.height is not None else first_info["height"]
    size = (target_w, target_h)

    web_w = args.web_width if args.web_width is not None else min(target_w, 1280)
    web_h = args.web_height if args.web_height is not None else int(round(web_w * target_h / target_w))
    # Keep even dimensions for yuv420p
    web_w -= web_w % 2
    web_h -= web_h % 2

    lut = build_tone_lut(args.tone)
    ov = 2 if args.mode == "zero-blur" else max(2, int(args.overlap))

    writers: list[VideoStreamWriter] = []
    if args.out_hq:
        writers.append(VideoStreamWriter(Path(args.out_hq), target_w, target_h, fps=args.fps, crf=17, scrub=False))
    if args.out_web:
        writers.append(VideoStreamWriter(Path(args.out_web), web_w, web_h, fps=args.fps, crf=22, scrub=True))

    total_written = 0
    join_frames: list[int] = []
    # QA snapshots: frames j-4, j-1, j+1, j+4 around each join centre j. Earlier frames come from a
    # small ring of recently emitted frames, later ones are caught as they are emitted.
    qa_offsets = (-4, -1, 1, 4)
    recent_ring: list[tuple[int, np.ndarray]] = []
    qa_captures: dict[int, dict[int, np.ndarray]] = {}
    last_frame_emitted: np.ndarray | None = None

    def emit(frame: "np.ndarray") -> None:
        nonlocal total_written, last_frame_emitted
        out_f = cv2.LUT(frame, lut) if lut is not None else frame
        for wr in writers:
            wr.write(out_f)
        last_frame_emitted = out_f
        if args.qa_joins:
            recent_ring.append((total_written, out_f.copy()))
            if len(recent_ring) > 8:
                recent_ring.pop(0)
            for j_center, caps in qa_captures.items():
                if total_written - j_center in qa_offsets:
                    caps[total_written] = out_f.copy()
        total_written += 1

    def register_join(j_center: int) -> None:
        join_frames.append(j_center)
        if args.qa_joins:
            qa_captures[j_center] = {
                idx_f: f.copy() for idx_f, f in recent_ring if idx_f - j_center in qa_offsets
            }

    pending_tail: list[np.ndarray] = []

    try:
        for clip_idx, cpath in enumerate(clip_paths):
            is_last_clip = clip_idx == len(clip_paths) - 1
            head_buf: list[np.ndarray] = []
            tail_buf: list[np.ndarray] = []
            joined_this_clip = clip_idx == 0

            for fr in iter_video_frames(cpath, size=size):
                if not joined_this_clip:
                    head_buf.append(fr)
                    if len(head_buf) == len(pending_tail):
                        seam = _blend_seam_pair(pending_tail, head_buf, args.mode)
                        register_join(total_written + len(seam) // 2)
                        for sf in seam:
                            emit(sf)
                        pending_tail = []
                        head_buf = []
                        joined_this_clip = True
                    continue

                if is_last_clip:
                    emit(fr)
                else:
                    tail_buf.append(fr)
                    if len(tail_buf) > ov:
                        emit(tail_buf.pop(0))

            # Handle edge case where next clip had fewer frames than pending_tail
            if not joined_this_clip:
                seam = _blend_seam_pair(pending_tail, head_buf, args.mode)
                register_join(total_written + len(seam) // 2)
                for sf in seam:
                    emit(sf)
                pending_tail = []
            if not is_last_clip:
                pending_tail = tail_buf

        if last_frame_emitted is not None and args.hold_frames > 0:
            hold_src = last_frame_emitted.copy()
            for _ in range(args.hold_frames):
                emit(hold_src)
    finally:
        for wr in writers:
            wr.close()

    if args.qa_joins and join_frames:
        tw = 420
        th = int(round(tw * target_h / target_w))
        grid = Image.new("RGB", (tw * 4, th * len(join_frames)), (244, 242, 238))
        for r, j_center in enumerate(join_frames):
            caps = qa_captures.get(j_center, {})
            for c, idx_f in enumerate(sorted(caps)[:4]):
                fr = caps[idx_f]
                im = Image.fromarray(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB)).resize((tw, th), Image.LANCZOS)
                grid.paste(im, (c * tw, r * th))
        qa_path = Path(args.qa_joins)
        qa_path.parent.mkdir(parents=True, exist_ok=True)
        grid.save(qa_path, quality=92)

    meta = {
        "mode": args.mode,
        "resolution": [target_w, target_h],
        "total_frames": total_written,
        "duration_s": round(total_written / float(args.fps), 3),
        "join_frames": join_frames,
    }
    if args.qa_joins:
        meta["qa_join_frames"] = [sorted(qa_captures.get(j, {})) for j in join_frames]
    print(json.dumps(meta, ensure_ascii=False, indent=2))
    return 0


# ---------------------------------------------------------------------------
# 3. Finale Ambient Relighting & Tabletop Reflection
# ---------------------------------------------------------------------------
def relight_product(
    product_bgra: "np.ndarray",
    scene_bgr: "np.ndarray",
    tone: str = "light",
) -> tuple["np.ndarray", "np.ndarray", list[float]]:
    _require_cv()
    if product_bgra.ndim != 3 or product_bgra.shape[2] != 4:
        raise ValueError("Product image must have 4 channels (RGBA/BGRA with transparent background).")

    sh, sw = scene_bgr.shape[:2]
    patch = scene_bgr[int(sh * 0.25) : int(sh * 0.72), int(sw * 0.30) : int(sw * 0.70)]
    amb_bgr = patch.reshape(-1, 3).mean(axis=0).astype(np.float32)

    rgb = product_bgra[:, :, :3].astype(np.float32)
    tint_strength = 0.08 if tone == "light" else 0.14
    relit = rgb * (1.0 - tint_strength) + amb_bgr[None, None, :] * tint_strength

    a_u8 = product_bgra[:, :, 3]
    eroded = cv2.erode(a_u8, np.ones((7, 7), np.uint8), iterations=1)
    edge = np.clip((a_u8.astype(np.float32) - eroded.astype(np.float32)) / 255.0, 0.0, 1.0)
    edge = cv2.GaussianBlur(edge, (9, 9), 2.5)[..., None]
    wrap_strength = 0.24 if tone == "light" else 0.32
    relit = relit * (1.0 - edge * wrap_strength) + amb_bgr[None, None, :] * (edge * wrap_strength)

    relit_bgra = np.concatenate([np.clip(relit, 0, 255).astype(np.uint8), product_bgra[:, :, 3:4]], axis=2)

    ph = relit_bgra.shape[0]
    strip_h = max(16, int(ph * 0.28))
    refl = cv2.flip(relit_bgra[ph - strip_h :, :, :], 0).astype(np.float32)
    fade = np.linspace(0.55, 0.0, strip_h, dtype=np.float32)[:, None, None] ** 1.6
    refl[:, :, 3:4] = refl[:, :, 3:4] * fade
    refl_u8 = np.clip(refl, 0, 255).astype(np.uint8)
    refl_u8 = cv2.GaussianBlur(refl_u8, (0, 0), sigmaX=1.8, sigmaY=2.4)

    return relit_bgra, refl_u8, [round(float(c), 1) for c in amb_bgr]


def cmd_relight(args: argparse.Namespace) -> int:
    _require_cv()
    prod = read_image_unicode(Path(args.product), cv2.IMREAD_UNCHANGED)
    scene = read_image_unicode(Path(args.scene), cv2.IMREAD_COLOR)
    relit_bgra, refl_bgra, amb_bgr = relight_product(prod, scene, tone=args.tone)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(args.product).stem
    relit_path = out_dir / f"{stem}_relit.png"
    refl_path = out_dir / f"{stem}_reflect.png"
    write_image_unicode(relit_path, relit_bgra, ".png")
    write_image_unicode(refl_path, refl_bgra, ".png")

    print(
        json.dumps(
            {
                "relit": str(relit_path),
                "reflect": str(refl_path),
                "ambient_bgr": amb_bgr,
                "recommended_height_vh": [22.0, 28.0],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


# ---------------------------------------------------------------------------
# 4. Pinhole Match-Move Scale Curve Tracker (Honors --start-frame & Fails Loudly)
# ---------------------------------------------------------------------------
def _largest_run(mask_1d: "np.ndarray") -> tuple[int, int]:
    """Return (start_x, end_x) of the widest contiguous True run, or (0, 0) if none."""
    idx = np.where(mask_1d)[0]
    if len(idx) == 0:
        return 0, 0
    splits = np.where(np.diff(idx) > 1)[0] + 1
    runs = np.split(idx, splits)
    best = max(runs, key=len)
    return int(best[0]), int(best[-1])


def cmd_track(args: argparse.Namespace) -> int:
    _require_cv()
    _require_ffmpeg()
    vpath = Path(args.video)
    info = probe_video(vpath)
    total_video_frames = info["nb_frames"]
    if args.start_frame < 0 or (total_video_frames > 0 and args.start_frame >= total_video_frames):
        raise ValueError(f"--start-frame ({args.start_frame}) out of range for video with {total_video_frames} frames.")

    widths: list[int | None] = []
    centers: list[float | None] = []
    frame_indices: list[int] = []
    prev_gray: np.ndarray | None = None
    cum_scale = 1.0
    optical_scales: list[float] = []

    for idx, f in enumerate(iter_video_frames(vpath)):
        if idx < args.start_frame:
            continue
        h, w = f.shape[:2]
        frame_indices.append(idx)

        if args.cue == "optical-scale":
            gray = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
            if prev_gray is not None:
                pts = cv2.goodFeaturesToTrack(prev_gray, maxCorners=160, qualityLevel=0.02, minDistance=12)
                if pts is not None and len(pts) >= 8:
                    nxt, st, _ = cv2.calcOpticalFlowPyrLK(prev_gray, gray, pts, None)
                    ok = (st.reshape(-1) == 1)
                    p0 = pts.reshape(-1, 2)[ok]
                    p1 = nxt.reshape(-1, 2)[ok]
                    if len(p0) >= 6:
                        cx, cy = w * 0.5, h * 0.5
                        r0 = np.hypot(p0[:, 0] - cx, p0[:, 1] - cy)
                        r1 = np.hypot(p1[:, 0] - cx, p1[:, 1] - cy)
                        valid = r0 > min(w, h) * 0.08
                        if np.sum(valid) >= 6:
                            ratio = float(np.median(r1[valid] / r0[valid]))
                            ratio = float(np.clip(ratio, 0.95, 1.05))
                            cum_scale *= ratio
            optical_scales.append(cum_scale)
            prev_gray = gray
            continue

        scan_y = int(np.clip(h * args.scan_y_ratio, 0, h - 1))
        row = f[scan_y, :]
        if args.cue == "sky":
            mask = (row[:, 0].astype(int) - row[:, 2].astype(int)) > args.blue_diff
        else:  # bright-opening (works for sunlit arches & backlit dark-gallery portals)
            lum = 0.114 * row[:, 0] + 0.587 * row[:, 1] + 0.299 * row[:, 2]
            med = float(np.median(lum))
            hi_thresh = max(med + 22.0, float(np.percentile(lum, 72)))
            mask = lum >= hi_thresh

        x0, x1 = _largest_run(mask)
        span = x1 - x0
        if span >= max(16, int(w * 0.05)) and span <= int(w * 0.85):
            widths.append(span)
            centers.append((x0 + x1) / (2.0 * w))
        else:
            widths.append(None)
            centers.append(None)

    if not frame_indices:
        raise ValueError(f"--start-frame ({args.start_frame}) skipped all frames in {vpath}.")

    if args.cue == "optical-scale":
        end_s = optical_scales[-1] if optical_scales[-1] > 1e-4 else 1.0
        raw = [float(np.clip(s / end_s, 0.45, 1.05)) for s in optical_scales]
        smoothed = [round(float(np.mean(raw[max(0, i - 3) : min(len(raw), i + 4)])), 4) for i in range(len(raw))]
        smoothed[-1] = 1.0
        result = {
            "cue": args.cue,
            "start_frame": args.start_frame,
            "tracked_frames": len(frame_indices),
            "frame_indices": frame_indices,
            "center_x_settled": 0.5,
            "scales": smoothed,
        }
    else:
        valid_pairs = [(i, wv, cv) for i, (wv, cv) in enumerate(zip(widths, centers)) if wv is not None and cv is not None]
        coverage = len(valid_pairs) / float(len(frame_indices))
        if coverage < 0.5:
            raise RuntimeError(
                f"Tracking failed for cue='{args.cue}' on {vpath}: only {len(valid_pairs)}/{len(frame_indices)} frames "
                f"({coverage*100:.1f}%) detected a valid arch/opening. Use --cue optical-scale for dark/no-opening scenes "
                f"or adjust --scan-y-ratio / --start-frame."
            )
        # Linearly interpolate occasional missed single frames; never silently freeze on 0 detections
        v_idx = np.array([p[0] for p in valid_pairs], dtype=np.float32)
        v_w = np.array([p[1] for p in valid_pairs], dtype=np.float32)
        v_c = np.array([p[2] for p in valid_pairs], dtype=np.float32)
        all_i = np.arange(len(frame_indices), dtype=np.float32)
        interp_w = np.interp(all_i, v_idx, v_w)
        interp_c = np.interp(all_i, v_idx, v_c)

        ref_w = float(np.max(interp_w[-min(5, len(interp_w)) :]))
        raw = [float(np.clip(ww / ref_w, 0.45, 1.05)) for ww in interp_w]
        smoothed = [round(float(np.mean(raw[max(0, i - 3) : min(len(raw), i + 4)])), 4) for i in range(len(raw))]
        smoothed[-1] = 1.0
        result = {
            "cue": args.cue,
            "start_frame": args.start_frame,
            "tracked_frames": len(frame_indices),
            "detection_coverage": round(coverage, 3),
            "ref_opening_width_px": int(round(ref_w)),
            "center_x_settled": round(float(interp_c[-1]), 4),
            "frame_indices": frame_indices,
            "scales": smoothed,
        }

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"out": str(out_path), "tracked_frames": len(frame_indices), "cue": args.cue}, ensure_ascii=False))
    return 0


# ---------------------------------------------------------------------------
# 5. Streaming 1080p/Native Alpha Compositor + Unified 35mm Grain
# ---------------------------------------------------------------------------
def cmd_compose(args: argparse.Namespace) -> int:
    _require_cv()
    _require_ffmpeg()
    master_path = Path(args.master)
    info = probe_video(master_path)
    ov_files = sorted(Path(args.overlays_dir).glob("ov_*.png"))
    if not ov_files:
        raise RuntimeError(f"No ov_*.png overlay frames found in {args.overlays_dir}")

    master_count = info["nb_frames"]
    if master_count > 0 and len(ov_files) != master_count and not args.allow_truncate:
        raise ValueError(
            f"Frame count mismatch: master has {master_count} frames but overlays-dir has {len(ov_files)} frames. "
            "Fix overlay export count or pass --allow-truncate explicitly."
        )

    target_w = args.width if args.width is not None else info["width"]
    target_h = args.height if args.height is not None else info["height"]
    n_expected = min(master_count, len(ov_files)) if master_count > 0 else len(ov_files)

    sigma = args.grain_sigma
    if sigma is None:
        sigma = 2.0 if args.tone == "light" else (3.0 if args.tone == "dark" else 0.0)

    grain_bank: list[np.ndarray] | None = None
    if sigma > 0.0:
        rng = np.random.default_rng(2026)
        grain_bank = [
            cv2.resize(
                cv2.GaussianBlur(rng.normal(0.0, sigma, (target_h // 2, target_w // 2)).astype(np.float32), (3, 3), 0.5),
                (target_w, target_h),
                interpolation=cv2.INTER_LINEAR,
            )[..., None]
            for _ in range(8)
        ]

    writer = VideoStreamWriter(Path(args.out), target_w, target_h, fps=args.fps, crf=args.crf, scrub=False)
    sample_idxs = set(int(round(k * max(n_expected - 1, 0) / 11)) for k in range(min(12, max(n_expected, 1))))
    samples: list[np.ndarray] = []

    written = 0
    try:
        # Stream directly at target resolution (zero 720p intermediate downscale!)
        for i, bg_hd in enumerate(iter_video_frames(master_path, size=(target_w, target_h))):
            if i >= len(ov_files):
                if not args.allow_truncate:
                    raise ValueError(
                        f"Master video yielded more frames than overlays ({len(ov_files)}). Pass --allow-truncate to truncate."
                    )
                break
            ov = read_image_unicode(ov_files[i], cv2.IMREAD_UNCHANGED)
            if ov.shape[1] != target_w or ov.shape[0] != target_h:
                ov = cv2.resize(ov, (target_w, target_h), interpolation=cv2.INTER_LANCZOS4)
            alpha = ov[:, :, 3:4].astype(np.float32) / 255.0
            comp = bg_hd.astype(np.float32) * (1.0 - alpha) + ov[:, :, :3].astype(np.float32) * alpha
            if grain_bank is not None:
                comp = comp + grain_bank[i % 8]
            comp_u8 = np.clip(comp, 0, 255).astype(np.uint8)
            writer.write(comp_u8)
            if i in sample_idxs:
                samples.append(cv2.cvtColor(comp_u8, cv2.COLOR_BGR2RGB))
            written += 1

        if written != len(ov_files) and not args.allow_truncate:
            raise ValueError(
                f"Frame count mismatch after streaming decode: master yielded {written} frames, overlays had {len(ov_files)}."
            )
    finally:
        writer.close()

    if args.qa_grid and samples:
        cols, rows = 4, max(1, (len(samples) + 3) // 4)
        tw, th = 480, int(round(480 * target_h / target_w))
        grid = Image.new("RGB", (tw * cols, th * rows), (244, 242, 238))
        for k, fr in enumerate(samples):
            grid.paste(Image.fromarray(fr).resize((tw, th), Image.LANCZOS), ((k % cols) * tw, (k // cols) * th))
        qa_path = Path(args.qa_grid)
        qa_path.parent.mkdir(parents=True, exist_ok=True)
        grid.save(qa_path, quality=92)

    print(
        json.dumps(
            {"out": str(args.out), "resolution": [target_w, target_h], "frames": written, "duration_s": round(written / float(args.fps), 2)},
            ensure_ascii=False,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Continuous Spatial Gallery toolkit (Route A Zero-Blur True Parallax)")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_val = sub.add_parser("validate-storyboard", help="Validate Gate 1 gallery-storyboard.json")
    p_val.add_argument("storyboard", help="Path to gallery-storyboard.json")
    p_val.set_defaults(func=cmd_validate_storyboard)

    p_st = sub.add_parser("stitch", help="Stream-stitch multi-room video segments with zero-blur anchor join")
    p_st.add_argument("--clips", nargs="+", required=True, help="Ordered list of segment MP4 files")
    p_st.add_argument("--mode", choices=["zero-blur", "portal-glass", "portal-wipe"], default="zero-blur")
    p_st.add_argument("--overlap", type=int, default=14, help="Overlap frames (only used for fallback portal modes)")
    p_st.add_argument("--tone", choices=["light", "dark", "none"], default="light")
    p_st.add_argument("--hold-frames", type=int, default=60, help="Final settle hold frames")
    p_st.add_argument("--width", type=int, default=None, help="Target HQ width (default: follow first clip native width)")
    p_st.add_argument("--height", type=int, default=None, help="Target HQ height (default: follow first clip native height)")
    p_st.add_argument("--web-width", type=int, default=None, help="Optional web scrub master width (default: <=1280)")
    p_st.add_argument("--web-height", type=int, default=None, help="Optional web scrub master height")
    p_st.add_argument("--fps", type=int, default=24)
    p_st.add_argument("--out-hq", help="High-quality master MP4 path (native resolution for 1080p compose)")
    p_st.add_argument("--out-web", help="Scrub-ready master MP4 path (-g 8 -bf 0, for HTML embed)")
    p_st.add_argument("--qa-joins", help="Optional join verification contact sheet JPG")
    p_st.set_defaults(func=cmd_stitch)

    p_rl = sub.add_parser("relight", help="Sample finale ambient color and relight official transparent product PNG")
    p_rl.add_argument("--product", required=True, help="Transparent RGBA product PNG")
    p_rl.add_argument("--scene", required=True, help="Finale 2K anchor plate PNG/JPG")
    p_rl.add_argument("--tone", choices=["light", "dark"], default="light")
    p_rl.add_argument("--out-dir", required=True, help="Output directory")
    p_rl.set_defaults(func=cmd_relight)

    p_tr = sub.add_parser("track", help="Measure Match-Move scale curve from --start-frame onward")
    p_tr.add_argument("--video", required=True, help="Finale segment MP4")
    p_tr.add_argument("--cue", choices=["bright-opening", "sky", "optical-scale"], default="bright-opening")
    p_tr.add_argument("--start-frame", type=int, default=0, help="0-based first frame index to begin tracking")
    p_tr.add_argument("--scan-y-ratio", type=float, default=0.30, help="Scanline height ratio for opening/sky cue")
    p_tr.add_argument("--blue-diff", type=int, default=32, help="B-R threshold when --cue sky")
    p_tr.add_argument("--out", required=True, help="Output tracking JSON")
    p_tr.set_defaults(func=cmd_track)

    p_cp = sub.add_parser("compose", help="Stream-composite transparent overlays + unified 35mm grain at native/1080p")
    p_cp.add_argument("--master", required=True, help="Master MP4 from stitch")
    p_cp.add_argument("--overlays-dir", required=True, help="Directory containing ov_0000.png..ov_NNNN.png")
    p_cp.add_argument("--tone", choices=["light", "dark", "none"], default="light")
    p_cp.add_argument("--grain-sigma", type=float, default=None, help="Override 35mm grain sigma (0 disables grain)")
    p_cp.add_argument("--width", type=int, default=1920)
    p_cp.add_argument("--height", type=int, default=1080)
    p_cp.add_argument("--fps", type=int, default=24)
    p_cp.add_argument("--crf", type=int, default=18)
    p_cp.add_argument("--allow-truncate", action="store_true", help="Allow frame count mismatch by truncating to shorter")
    p_cp.add_argument("--out", required=True, help="Output MP4")
    p_cp.add_argument("--qa-grid", help="Optional 12-frame QA contact sheet JPG")
    p_cp.set_defaults(func=cmd_compose)

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except DependencyError as exc:
        print(f"[DEPENDENCY_ERROR] {exc}", file=sys.stderr)
        return 2
    except (ValueError, FileNotFoundError, RuntimeError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
