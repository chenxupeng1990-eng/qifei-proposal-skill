#!/usr/bin/env python3
"""把一张浅色墙面的产品陈列图（或一段锁定机位视频）拆成空间动效需要的图层。

储备动效「空间分层」的生产工具，规则见 references/spatial-motion-reserve.md。

  still  一张定稿底图 → 空场底图 plate.webp + 物体层 objects.webp + 深度图 depth.png + layers.json
  video  一段锁定机位视频 → 彩色与物体遮罩上下叠放的 packed.mp4（再加最后一帧的 still 输出）

只适用于浅色、均匀的墙面和台面：遮罩按"偏离墙色"计算，空场按行插值补齐。
复杂背景请让 Image2 直接分别生成空场底图和物体，或用 --mask 传入外部遮罩。

依赖：numpy、opencv-python、Pillow；video 子命令另需 ffmpeg。
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

try:
    import cv2
    import numpy as np
    from PIL import Image
except ImportError as exc:  # pragma: no cover
    sys.exit(f"缺少依赖：{exc.name}。运行 pip install numpy opencv-python Pillow")


def read_image(path: Path, flags: int = cv2.IMREAD_COLOR) -> "np.ndarray | None":
    """cv2.imread 在 Windows 上读不了中文路径，改为先按字节读再解码。"""
    try:
        data = np.fromfile(str(path), dtype=np.uint8)
    except OSError:
        return None
    return cv2.imdecode(data, flags) if data.size else None


def object_mask(bgr: "np.ndarray", top: int, shelf_y: int, sat: int, lum: int, min_area: int) -> "np.ndarray":
    """偏离白墙的像素视为物体（花、瓶、阴影），返回 0/1 的 uint8。"""
    f = bgr.astype(np.int16)
    m = (((f.max(2) - f.min(2)) > sat) | (f.mean(2) < lum)).astype(np.uint8)
    m[:top] = 0
    m[shelf_y:] = 0
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    keep = np.zeros_like(m)
    for i in range(1, n):
        if st[i, 4] > min_area:
            keep[lab == i] = 1
    return keep


def clean_plate(bgr: "np.ndarray", mask: "np.ndarray") -> "np.ndarray":
    """把物体区域补成空墙：先按行横向插值；整行被占满的，再按列上下插值。"""
    img = bgr.astype(np.float32)
    h, w = mask.shape
    m = cv2.dilate((mask > 0).astype(np.uint8), np.ones((25, 25), np.uint8))
    out = img.copy()
    xs = np.arange(w)
    bad = []
    for y in range(h):
        row = m[y] > 0
        if not row.any():
            continue
        if (~row).sum() < w * 0.15:
            bad.append(y)
            continue
        for c in range(3):
            out[y, row, c] = np.interp(xs[row], xs[~row], img[y, ~row, c])
    if bad:
        bad_a = np.array(bad)
        good = np.setdiff1d(np.arange(h), bad_a)
        for c in range(3):
            for x in range(w):
                out[bad_a, x, c] = np.interp(bad_a, good, out[good, x, c])
    smooth = cv2.GaussianBlur(out, (0, 0), sigmaX=0.5, sigmaY=5)
    mm = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 6)[..., None]
    return np.clip(out * (1 - mm) + smooth * mm, 0, 255).astype(np.uint8)


def depth_map(h: int, w: int, shelf_y: int, wall: float, shelf_near: float, shelf_far: float) -> "np.ndarray":
    """墙面一个深度；台面从后沿到前沿逐渐变近。物体单独成层，不写进深度图。"""
    d = np.full((h, w), wall, np.float32)
    yy = np.arange(h)[:, None] * np.ones((1, w))
    s = yy >= shelf_y
    d[s] = shelf_near + (shelf_far - shelf_near) * ((yy[s] - shelf_y) / max(h - shelf_y, 1))
    return cv2.GaussianBlur(d, (0, 0), 4)


def write_still(bgr: "np.ndarray", mask01: "np.ndarray", out: Path, shelf_y: int, alpha: "np.ndarray | None" = None) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    h, w = mask01.shape
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    Image.fromarray(cv2.cvtColor(clean_plate(bgr, mask01), cv2.COLOR_BGR2RGB)).save(out / "plate.webp", quality=86)
    a = alpha if alpha is not None else cv2.GaussianBlur((mask01 * 255).astype(np.uint8), (0, 0), 1.0)
    ys, xs = np.where(a > 8)
    if len(xs) == 0:
        raise SystemExit("遮罩为空：检查 --top / --shelf-y / 阈值，或确认墙面是浅色")
    x0, x1, y0, y1 = int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1
    Image.fromarray(np.dstack([rgb, a])[y0:y1, x0:x1]).save(out / "objects.webp", quality=88)
    d = depth_map(h, w, shelf_y, 0.05, 0.70, 0.95)
    Image.fromarray((d * 255).astype(np.uint8)).resize((w // 2, h // 2), Image.BILINEAR).save(out / "depth.png")
    meta = {
        "size": [w, h],
        "objects_rect": [x0, y0, x1 - x0, y1 - y0],
        "shelf_y": shelf_y,
        "depth": {"wall": 0.05, "title": 0.30, "objects": 0.70, "foreground": 1.35},
        "files": ["plate.webp", "objects.webp", "depth.png"],
    }
    (out / "layers.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def cmd_still(args: argparse.Namespace) -> int:
    bgr = read_image(args.image)
    if bgr is None:
        raise SystemExit(f"读不到图片：{args.image}")
    h = bgr.shape[0]
    shelf_y = args.shelf_y or int(h * 0.91)
    if args.mask:
        ext = read_image(args.mask, cv2.IMREAD_GRAYSCALE)
        if ext is None:
            raise SystemExit(f"读不到遮罩：{args.mask}")
        mask01 = (cv2.resize(ext, (bgr.shape[1], h)) > 127).astype(np.uint8)
    else:
        mask01 = object_mask(bgr, args.top, shelf_y, args.sat, args.lum, args.min_area)
    meta = write_still(bgr, mask01, args.out, shelf_y)
    print(json.dumps(meta, ensure_ascii=False))
    return 0


def cmd_video(args: argparse.Namespace) -> int:
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise SystemExit("video 子命令需要 ffmpeg / ffprobe")
    probe = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate",
         "-of", "json", str(args.video)], capture_output=True, text=True, encoding="utf-8", errors="replace", check=True).stdout)["streams"][0]
    w, h = int(probe["width"]), int(probe["height"])
    fps = probe["r_frame_rate"]
    shelf_y = args.shelf_y or int(h * 0.91)
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(args.video), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                           stdout=subprocess.PIPE)
    frames, masks = [], []
    size = w * h * 3
    while True:
        buf = dec.stdout.read(size)
        if len(buf) < size:
            break
        f = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
        frames.append(f)
        masks.append(object_mask(f, args.top, shelf_y, args.sat, args.lum, args.min_area).astype(np.float32))
    dec.wait()
    if not frames:
        raise SystemExit("视频里没有读到帧")
    args.out.mkdir(parents=True, exist_ok=True)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h * 2}",
                            "-r", fps, "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", str(args.crf),
                            "-preset", "slow", "-movflags", "+faststart", str(args.out / "packed.mp4")], stdin=subprocess.PIPE)
    last_alpha = None
    n = len(frames)
    for i, f in enumerate(frames):
        # 前后帧平滑，减少细枝闪烁
        a = (masks[max(i - 1, 0)] + masks[i] * 2 + masks[min(i + 1, n - 1)]) / 4
        a = np.clip((cv2.GaussianBlur(a, (0, 0), 1.0) - 0.25) / 0.5, 0, 1)
        a8 = (a * 255).astype(np.uint8)
        enc.stdin.write(np.vstack([f, cv2.cvtColor(a8, cv2.COLOR_GRAY2BGR)]).tobytes())
        last_alpha = a8
    enc.stdin.close()
    enc.wait()
    # 定格用：最后一帧按同一张遮罩拆层，保证视频结束时零跳变
    meta = write_still(frames[-1], (last_alpha > 10).astype(np.uint8), args.out / "last", shelf_y, alpha=last_alpha)
    meta["video"] = {"file": "packed.mp4", "layout": "上半彩色、下半遮罩", "frames": n, "fps": fps, "size": [w, h]}
    (args.out / "layers.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    # Windows 旧控制台（cp1252 等）打印中文不报错
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("still", "video"):
        p = sub.add_parser(name)
        p.add_argument("image" if name == "still" else "video", type=Path)
        p.add_argument("--out", type=Path, required=True)
        p.add_argument("--shelf-y", type=int, help="台面后沿所在行（像素），缺省取画面高度的 91%%")
        p.add_argument("--top", type=int, default=200, help="这一行以上不算物体（空墙/标题区）")
        p.add_argument("--sat", type=int, default=12, help="饱和度阈值：高于它视为物体")
        p.add_argument("--lum", type=int, default=218, help="亮度阈值：低于它视为物体")
        p.add_argument("--min-area", type=int, default=150, help="小于这个面积的碎块丢弃")
        if name == "still":
            p.add_argument("--mask", type=Path, help="外部物体遮罩（白=物体），给了就不用阈值")
        else:
            p.add_argument("--crf", type=int, default=21)
    args = ap.parse_args(argv)
    return cmd_still(args) if args.cmd == "still" else cmd_video(args)


if __name__ == "__main__":
    raise SystemExit(main())
