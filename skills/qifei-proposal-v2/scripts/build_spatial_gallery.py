#!/usr/bin/env python3
"""
Continuous Spatial Gallery Toolkit for qifei-proposal-v2:
  - validate-storyboard : Enforce Gate 1 rules (Red-Team Devil's Advocate verdicts,
                          spatial continuity links, 22-28vh product scale guardrail).
  - stitch              : Zero-blur direct stitching of shared-2K-anchor First-to-Last
                          Frame video segments (Route A primary) + optional fallback
                          optical glass/organic wipe portals, with scrub-ready H.264
                          output (-g 8 -bf 0) and seam QA grid.
  - relight             : Automatic finale ambient light sampling + edge light-wrap &
                          soft tabletop reflection for real official product cutouts.
  - track               : Pinhole camera arch/opening width tracker outputting smoothed
                          per-frame Match-Move scale curves.
  - compose             : Deterministic 1080p 24fps alpha compositing of transparent
                          editorial overlays over video master with unified 35mm grain.

Windows/macOS cross-platform safe: uses Path.read_bytes()/write_bytes() + cv2.imdecode/imencode
so Chinese/Unicode paths always work on Windows without touching cv2.imread/imwrite.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

try:
    import cv2
    import numpy as np
    from PIL import Image
except ImportError:  # pragma: no cover - optional when only running validate-storyboard
    cv2 = None  # type: ignore[assignment]
    np = None  # type: ignore[assignment]
    Image = None  # type: ignore[assignment]


def _require_cv() -> None:
    if cv2 is None or np is None or Image is None:
        raise RuntimeError("Missing dependencies: install opencv-python, numpy, and Pillow.")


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


def load_video_frames(mp4_path: Path, size: tuple[int, int] = (1280, 720)) -> list["np.ndarray"]:
    _require_cv()
    cap = cv2.VideoCapture(str(mp4_path))
    if not cap.isOpened():
        raise FileNotFoundError(f"Cannot open video: {mp4_path}")
    frames: list[np.ndarray] = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if frame.shape[1] != size[0] or frame.shape[0] != size[1]:
            frame = cv2.resize(frame, size, interpolation=cv2.INTER_LANCZOS4)
        frames.append(frame)
    cap.release()
    if not frames:
        raise RuntimeError(f"Video contains zero frames: {mp4_path}")
    return frames


def write_video_mp4(
    frames: list["np.ndarray"],
    out_path: Path,
    fps: int = 24,
    crf: int = 18,
    scrub: bool = False,
) -> None:
    _require_cv()
    h, w = frames[0].shape[:2]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    extra = ["-g", "8", "-keyint_min", "8", "-bf", "0"] if scrub else []
    enc = subprocess.Popen(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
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
            "-preset",
            "medium",
            *extra,
            "-movflags",
            "+faststart",
            str(out_path),
        ],
        stdin=subprocess.PIPE,
    )
    assert enc.stdin is not None
    for fr in frames:
        enc.stdin.write(fr.tobytes())
    enc.stdin.close()
    rc = enc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg exited with code {rc} writing {out_path}")


def apply_tone_lut(frames: list["np.ndarray"], tone: str) -> list["np.ndarray"]:
    _require_cv()
    x = np.linspace(0.0, 1.0, 256, dtype=np.float32)
    if tone == "light":
        # High-key shoulder roll-off preserves bright plaster texture without clipping whites
        sh = np.where(x < 0.84, x, 0.84 + 0.145 * np.tanh((x - 0.84) / 0.18))
        lut = np.clip((0.55 * x + 0.45 * sh) * 255.0, 0, 255).astype(np.uint8)
    elif tone == "dark":
        # Cinematic dark-gallery shadow floor & gentle highlight roll-off
        sh = np.where(x < 0.78, x * 0.96 + 0.015, 0.7638 + 0.21 * np.tanh((x - 0.78) / 0.24))
        lut = np.clip((0.50 * x + 0.50 * sh) * 255.0, 0, 255).astype(np.uint8)
    else:
        return frames
    return [cv2.LUT(fr, lut) for fr in frames]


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
        errors.append("missing or incomplete 'red_team_verdicts' (Devil's Advocate Gate requires >= 2 evaluated directions)")

    guardrails = data.get("design_guardrails") or {}
    scale_lim = guardrails.get("product_scale_limit_vh")
    if not (
        isinstance(scale_lim, list)
        and len(scale_lim) == 2
        and all(isinstance(v, (int, float)) for v in scale_lim)
        and 18 <= scale_lim[0] <= scale_lim[1] <= 30
    ):
        errors.append("design_guardrails.product_scale_limit_vh must be a 2-number range within [18, 30] (recommended [22, 28])")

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
                errors.append(f"acts[{idx}] missing 'spatial_connection' (or 'portal_out') describing physical travel to next room")

    return errors


def cmd_validate_storyboard(args: argparse.Namespace) -> int:
    path = Path(args.storyboard)
    data = json.loads(path.read_text(encoding="utf-8"))
    errors = validate_storyboard_data(data)
    if errors:
        print(json.dumps({"status": "FAIL", "errors": errors}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps({"status": "PASS", "acts": len(data.get("acts", [])), "direction": data.get("selected_direction")}, ensure_ascii=False, indent=2))
    return 0


# ---------------------------------------------------------------------------
# 2. Zero-Blur Anchor Stitcher (Primary Route A) + Optional Fallback Portals
# ---------------------------------------------------------------------------
def _micro_anchor_join(a: list["np.ndarray"], b: list["np.ndarray"]) -> tuple[list["np.ndarray"], int]:
    """Zero-blur direct join on shared 2K anchor frame (2-frame micro blend only absorbs H.264 delta)."""
    if len(a) < 3 or len(b) < 3:
        return a + b, len(a)
    j1 = cv2.addWeighted(a[-2], 0.67, b[0], 0.33, 0)
    j2 = cv2.addWeighted(a[-1], 0.33, b[1], 0.67, 0)
    join_idx = len(a) - 1
    return a[:-2] + [j1, j2] + b[2:], join_idx


def _zoom_crop(frame: "np.ndarray", scale: float, cx: float = 0.5, cy: float = 0.5) -> "np.ndarray":
    if abs(scale - 1.0) < 1e-4:
        return frame
    h, w = frame.shape[:2]
    nw, nh = int(round(w * scale)), int(round(h * scale))
    up = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_LINEAR)
    x0 = int(np.clip(round(cx * nw - w * 0.5), 0, max(nw - w, 0)))
    y0 = int(np.clip(round(cy * nh - h * 0.5), 0, max(nh - h, 0)))
    return up[y0 : y0 + h, x0 : x0 + w]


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


def _fallback_portal_glass(a: list["np.ndarray"], b: list["np.ndarray"], overlap: int = 14) -> tuple[list["np.ndarray"], int]:
    """Fallback-only optical glass refraction weld (used when First-to-Last Frame video model is unavailable)."""
    ov = min(overlap, len(a) // 2, len(b) // 2)
    head = a[: len(a) - ov]
    tail = b[ov:]
    bloom = np.array([239.0, 243.0, 245.0], dtype=np.float32)[None, None, :]
    seam = []
    for k in range(ov):
        t = (k + 0.5) / float(ov)
        s = t * t * (3.0 - 2.0 * t)
        bell = float(np.sin(t * np.pi)) ** 1.25
        fa = _radial_glass_refract(_zoom_crop(a[len(a) - ov + k], 1.0 + 0.45 * (t ** 1.35)), bell * 1.05).astype(np.float32)
        fb = _radial_glass_refract(_zoom_crop(b[k], 1.0 + 0.20 * ((1.0 - t) ** 1.35)), bell * 0.85).astype(np.float32)
        mixed = fa * (1.0 - s) + fb * s
        vw = bell * 0.26
        mixed = mixed * (1.0 - vw) + bloom * vw
        seam.append(np.clip(mixed, 0, 255).astype(np.uint8))
    return head + seam + tail, len(head) + ov // 2


def cmd_stitch(args: argparse.Namespace) -> int:
    _require_cv()
    size = (args.width, args.height)
    clips = [load_video_frames(Path(p), size=size) for p in args.clips]
    seq = clips[0]
    join_indices: list[int] = []
    for nxt in clips[1:]:
        if args.mode == "zero-blur":
            seq, j_idx = _micro_anchor_join(seq, nxt)
        else:
            seq, j_idx = _fallback_portal_glass(seq, nxt, overlap=args.overlap)
        join_indices.append(j_idx)

    if args.hold_frames > 0:
        last_fr = seq[-1].copy()
        for _ in range(args.hold_frames):
            seq.append(last_fr.copy())

    seq = apply_tone_lut(seq, args.tone)

    if args.out_hq:
        write_video_mp4(seq, Path(args.out_hq), fps=args.fps, crf=17, scrub=False)
    if args.out_web:
        write_video_mp4(seq, Path(args.out_web), fps=args.fps, crf=22, scrub=True)

    if args.qa_joins and join_indices:
        tw, th = 420, int(round(420 * size[1] / size[0]))
        grid = Image.new("RGB", (tw * 4, th * len(join_indices)), (244, 242, 238))
        for r, center in enumerate(join_indices):
            for c, delta in enumerate((-4, -1, 1, 4)):
                fr = seq[max(0, min(len(seq) - 1, center + delta))]
                im = Image.fromarray(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB)).resize((tw, th), Image.LANCZOS)
                grid.paste(im, (c * tw, r * th))
        qa_path = Path(args.qa_joins)
        qa_path.parent.mkdir(parents=True, exist_ok=True)
        grid.save(qa_path, quality=92)

    meta = {
        "mode": args.mode,
        "total_frames": len(seq),
        "duration_s": round(len(seq) / float(args.fps), 3),
        "join_frames": join_indices,
    }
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
    # Sample ambient light color around pedestal center-top
    patch = scene_bgr[int(sh * 0.25) : int(sh * 0.72), int(sw * 0.30) : int(sw * 0.70)]
    amb_bgr = patch.reshape(-1, 3).mean(axis=0).astype(np.float32)

    rgb = product_bgra[:, :, :3].astype(np.float32)
    alpha = product_bgra[:, :, 3:4].astype(np.float32) / 255.0

    # Gentle ambient tint + soft edge light-wrap so real studio cutout melts into gallery light
    tint_strength = 0.08 if tone == "light" else 0.14
    relit = rgb * (1.0 - tint_strength) + amb_bgr[None, None, :] * tint_strength

    # Compute inner-edge mask for physical light-wrap
    a_u8 = product_bgra[:, :, 3]
    eroded = cv2.erode(a_u8, np.ones((7, 7), np.uint8), iterations=1)
    edge = np.clip((a_u8.astype(np.float32) - eroded.astype(np.float32)) / 255.0, 0.0, 1.0)
    edge = cv2.GaussianBlur(edge, (9, 9), 2.5)[..., None]
    wrap_strength = 0.24 if tone == "light" else 0.32
    relit = relit * (1.0 - edge * wrap_strength) + amb_bgr[None, None, :] * (edge * wrap_strength)

    relit_bgra = np.concatenate([np.clip(relit, 0, 255).astype(np.uint8), product_bgra[:, :, 3:4]], axis=2)

    # Generate soft vertical flipped reflection from bottom 28% of product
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
# 4. Pinhole Match-Move Scale Curve Tracker
# ---------------------------------------------------------------------------
def cmd_track(args: argparse.Namespace) -> int:
    _require_cv()
    frames = load_video_frames(Path(args.video), size=(1280, 720))
    h, w = frames[0].shape[:2]
    scan_y = int(h * args.scan_y_ratio)
    widths: list[int] = []
    centers: list[float] = []
    for f in frames:
        row = f[scan_y, :]
        # Bright sky/arch contrast cue (B - R > threshold)
        mask = (row[:, 0].astype(int) - row[:, 2].astype(int)) > args.blue_diff
        xs = np.where(mask)[0]
        if len(xs) > 10:
            widths.append(int(xs[-1] - xs[0]))
            centers.append(float((xs[0] + xs[-1]) / (2.0 * w)))
        else:
            widths.append(widths[-1] if widths else 0)
            centers.append(centers[-1] if centers else 0.5)

    ref_w = float(max(widths[-5:])) if max(widths) > 0 else 1.0
    raw = [min(1.0, max(0.45, ww / ref_w)) for ww in widths]
    smoothed = [
        round(float(np.mean(raw[max(0, i - 3) : min(len(raw), i + 4)])), 4)
        for i in range(len(raw))
    ]
    smoothed[-1] = 1.0
    result = {
        "total_frames": len(frames),
        "start_frame": args.start_frame,
        "ref_arch_width_px": int(ref_w),
        "center_x_settled": round(centers[-1], 4),
        "scales": smoothed,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"out": str(out_path), "frames": len(frames), "ref_arch_width_px": int(ref_w)}, ensure_ascii=False))
    return 0


# ---------------------------------------------------------------------------
# 5. Deterministic 1080p 24fps Alpha Compositor + Unified 35mm Grain
# ---------------------------------------------------------------------------
def cmd_compose(args: argparse.Namespace) -> int:
    _require_cv()
    bg_frames = load_video_frames(Path(args.master), size=(1280, 720))
    ov_files = sorted(Path(args.overlays_dir).glob("ov_*.png"))
    n = min(len(bg_frames), len(ov_files))
    if n == 0:
        raise RuntimeError("No matching background frames and ov_*.png overlays found.")

    w, h = args.width, args.height
    sigma = 2.0 if args.tone == "light" else 3.0
    rng = np.random.default_rng(2026)
    grain_bank = [
        cv2.resize(
            cv2.GaussianBlur(rng.normal(0.0, sigma, (h // 2, w // 2)).astype(np.float32), (3, 3), 0.5),
            (w, h),
            interpolation=cv2.INTER_LINEAR,
        )[..., None]
        for _ in range(8)
    ]

    out_mp4 = Path(args.out)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    enc = subprocess.Popen(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgr24",
            "-s",
            f"{w}x{h}",
            "-r",
            str(args.fps),
            "-i",
            "-",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            str(args.crf),
            "-preset",
            "medium",
            "-movflags",
            "+faststart",
            str(out_mp4),
        ],
        stdin=subprocess.PIPE,
    )
    assert enc.stdin is not None

    sample_idxs = sorted({int(round(k * (n - 1) / 11)) for k in range(min(12, n))})
    samples: list[np.ndarray] = []

    for i in range(n):
        bg_hd = cv2.resize(bg_frames[i], (w, h), interpolation=cv2.INTER_LANCZOS4)
        ov = read_image_unicode(ov_files[i], cv2.IMREAD_UNCHANGED)
        if ov.shape[1] != w or ov.shape[0] != h:
            ov = cv2.resize(ov, (w, h), interpolation=cv2.INTER_LANCZOS4)
        alpha = ov[:, :, 3:4].astype(np.float32) / 255.0
        comp = bg_hd.astype(np.float32) * (1.0 - alpha) + ov[:, :, :3].astype(np.float32) * alpha
        comp = np.clip(comp + grain_bank[i % 8], 0, 255).astype(np.uint8)
        enc.stdin.write(comp.tobytes())
        if i in sample_idxs:
            samples.append(cv2.cvtColor(comp, cv2.COLOR_BGR2RGB))

    enc.stdin.close()
    rc = enc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg failed with code {rc}")

    if args.qa_grid and samples:
        cols, rows = 4, max(1, (len(samples) + 3) // 4)
        tw, th = 480, int(round(480 * h / w))
        grid = Image.new("RGB", (tw * cols, th * rows), (244, 242, 238))
        for k, fr in enumerate(samples):
            grid.paste(Image.fromarray(fr).resize((tw, th), Image.LANCZOS), ((k % cols) * tw, (k // cols) * th))
        qa_path = Path(args.qa_grid)
        qa_path.parent.mkdir(parents=True, exist_ok=True)
        grid.save(qa_path, quality=92)

    print(json.dumps({"out": str(out_mp4), "frames": n, "duration_s": round(n / float(args.fps), 2)}, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Continuous Spatial Gallery toolkit (Route A Zero-Blur True Parallax)")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_val = sub.add_parser("validate-storyboard", help="Validate Gate 1 gallery-storyboard.json")
    p_val.add_argument("storyboard", help="Path to gallery-storyboard.json")
    p_val.set_defaults(func=cmd_validate_storyboard)

    p_st = sub.add_parser("stitch", help="Stitch multi-room video segments with zero-blur anchor join")
    p_st.add_argument("--clips", nargs="+", required=True, help="Ordered list of segment MP4 files")
    p_st.add_argument("--mode", choices=["zero-blur", "portal-glass"], default="zero-blur")
    p_st.add_argument("--overlap", type=int, default=14, help="Overlap frames (only used for fallback portal-glass)")
    p_st.add_argument("--tone", choices=["light", "dark", "none"], default="light")
    p_st.add_argument("--hold-frames", type=int, default=60, help="Final settle hold frames")
    p_st.add_argument("--width", type=int, default=1280)
    p_st.add_argument("--height", type=int, default=720)
    p_st.add_argument("--fps", type=int, default=24)
    p_st.add_argument("--out-hq", help="High-quality master MP4 path (for 1080p compose)")
    p_st.add_argument("--out-web", help="Scrub-ready master MP4 path (-g 8 -bf 0, for HTML embed)")
    p_st.add_argument("--qa-joins", help="Optional join verification contact sheet JPG")
    p_st.set_defaults(func=cmd_stitch)

    p_rl = sub.add_parser("relight", help="Sample finale ambient color and relight official transparent product PNG")
    p_rl.add_argument("--product", required=True, help="Transparent RGBA product PNG")
    p_rl.add_argument("--scene", required=True, help="Finale 2K anchor plate PNG/JPG")
    p_rl.add_argument("--tone", choices=["light", "dark"], default="light")
    p_rl.add_argument("--out-dir", required=True, help="Output directory")
    p_rl.set_defaults(func=cmd_relight)

    p_tr = sub.add_parser("track", help="Measure pinhole camera arch scale curve for finale Match-Move")
    p_tr.add_argument("--video", required=True, help="Finale segment MP4")
    p_tr.add_argument("--start-frame", type=int, default=80)
    p_tr.add_argument("--scan-y-ratio", type=float, default=0.30)
    p_tr.add_argument("--blue-diff", type=int, default=32)
    p_tr.add_argument("--out", required=True, help="Output tracking JSON")
    p_tr.set_defaults(func=cmd_track)

    p_cp = sub.add_parser("compose", help="Composite transparent overlays + unified 35mm grain into 1080p MP4")
    p_cp.add_argument("--master", required=True, help="Master MP4 from stitch")
    p_cp.add_argument("--overlays-dir", required=True, help="Directory containing ov_0000.png..ov_NNNN.png")
    p_cp.add_argument("--tone", choices=["light", "dark"], default="light")
    p_cp.add_argument("--width", type=int, default=1920)
    p_cp.add_argument("--height", type=int, default=1080)
    p_cp.add_argument("--fps", type=int, default=24)
    p_cp.add_argument("--crf", type=int, default=18)
    p_cp.add_argument("--out", required=True, help="Output 1080p MP4")
    p_cp.add_argument("--qa-grid", help="Optional 12-frame QA contact sheet JPG")
    p_cp.set_defaults(func=cmd_compose)

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
