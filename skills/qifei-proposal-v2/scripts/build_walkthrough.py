#!/usr/bin/env python3
"""储备动效「D 穿行」的生产工具：拆层、打包进讲解台、算验收指标。

规则见 references/spatial-motion-reserve.md 第 7 节。

  key    绿幕图 → 透明层 webp（可只留左/右半边；可用原图补回玻璃等封闭空洞）
  sky    天空平滑的风景底图 → 天空层 + 地景层（让标题夹在天空和群山之间）
  pack   walkthrough.json → 讲解台用的 motion.css / motion.dom.html / motion.js，外加单独预览页 preview.html
  qa     读取 scripts/walkthrough_qa.mjs 的输出，算文字对比度和露底帧；不通过时返回 1

依赖：numpy、opencv-python、Pillow。
"""
from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import re
import sys
from pathlib import Path

try:
    import cv2
    import numpy as np
    from PIL import Image
except ImportError as exc:  # pragma: no cover
    sys.exit(f"缺少依赖：{exc.name}。运行 pip install numpy opencv-python Pillow")

SKILL_ROOT = Path(__file__).resolve().parents[1]
ENGINE = SKILL_ROOT / "assets" / "spatial-motion" / "walkthrough-engine.js"
STAGE_BG = (20, 18, 16)  # 预览页舞台底色；qa 用它判断露底

BASE_CSS = """.wt-root{position:absolute;inset:0;container-type:size;overflow:hidden;display:none;z-index:2}
.wt-root.wt-on{display:block}
.wt-root:not(.wt-ready){visibility:hidden}
.wt-plane,.wt-slot,.wt-text{position:absolute;inset:0;width:100%;height:100%}
.wt-plane{display:block}
.wt-slot{pointer-events:none}
.wt-text{transform-origin:50% 50%}
.wt-line{display:block;overflow:hidden}
.wt-in{display:block}
"""


def read_rgb(path: Path) -> "np.ndarray":
    # 按字节读，兼容 Windows 中文路径
    return np.asarray(Image.open(path).convert("RGB")).astype(np.float32)


def bleed(rgb: "np.ndarray", alpha: "np.ndarray") -> "np.ndarray":
    """透明区填上最近实体像素的颜色，缩放时边缘不会带出绿边或黑边。"""
    known = (alpha > 0.5).astype(np.uint8)
    if known.all() or not known.any():
        return rgb
    _, labels = cv2.distanceTransformWithLabels(1 - known, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    ys, xs = np.nonzero(known)
    lut = np.zeros((labels.max() + 1, 3), np.float32)
    lut[labels[ys, xs]] = rgb[ys, xs]
    out = lut[labels]
    out[known.astype(bool)] = rgb[known.astype(bool)]
    return out


def save_rgba(rgb: "np.ndarray", alpha: "np.ndarray", out: Path, quality: int = 82) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    rgba = np.dstack([bleed(rgb, alpha), alpha * 255]).clip(0, 255).astype(np.uint8)
    Image.fromarray(rgba, "RGBA").save(out, quality=quality, method=6)


def chroma_alpha(rgb: "np.ndarray", lo: float = 40, hi: float = 120, erode: int = 2) -> "tuple[np.ndarray, np.ndarray]":
    """绿色优势 = G - max(R,B)。lo 以下实体，hi 以上全透；腐蚀 erode 像素吃掉绿色描边。返回 (alpha, 实体掩码)。"""
    green = rgb[..., 1] - np.maximum(rgb[..., 0], rgb[..., 2])
    soft = 1 - np.clip((green - lo) / (hi - lo), 0, 1)
    solid = (soft > 0.5).astype(np.uint8)
    if erode:
        padded = cv2.copyMakeBorder(solid, erode, erode, erode, erode, cv2.BORDER_CONSTANT, value=1)
        solid = cv2.erode(padded, np.ones((3, 3), np.uint8), iterations=erode)[erode:-erode, erode:-erode]
    return solid.astype(np.float32), green < lo


def fill_small_holes(solid: "np.ndarray", max_area: int) -> "np.ndarray":
    """实体包围、面积小于 max_area 的空洞（玻璃瓶身内部）。"""
    s = solid.astype(np.uint8)
    h, w = s.shape
    flood = np.pad(1 - s, 1, constant_values=1).astype(np.uint8)
    mask = np.zeros((h + 4, w + 4), np.uint8)
    cv2.floodFill(flood, mask, (0, 0), 2)
    holes = (flood[1:-1, 1:-1] == 1).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(holes, connectivity=4)
    keep = np.zeros(n, bool)
    keep[1:] = stats[1:, cv2.CC_STAT_AREA] < max_area
    return keep[lab]


def cmd_key(a: argparse.Namespace) -> int:
    rgb = read_rgb(a.image)
    alpha, raw_solid = chroma_alpha(rgb, a.lo, a.hi, a.erode)
    holes = np.zeros(alpha.shape, bool)
    if a.fill_holes:
        # 用腐蚀前的掩码找洞：腐蚀会把薄玻璃壁吃穿，瓶身内部就和外面连通了
        holes = fill_small_holes(raw_solid, a.fill_holes)
        alpha = np.maximum(alpha, holes.astype(np.float32))
    alpha = cv2.GaussianBlur(alpha, (0, 0), 0.8)
    rgb[..., 1] = np.minimum(rgb[..., 1], np.maximum(rgb[..., 0], rgb[..., 2]) + 8)  # 去绿溢色
    if a.fill_from is not None and holes.any():
        src = read_rgb(a.fill_from)
        if src.shape != rgb.shape:
            sys.exit(f"--fill-from 尺寸 {src.shape[:2]} 与绿幕图 {rgb.shape[:2]} 不同，不能逐像素补洞")
        zone = cv2.dilate(holes.astype(np.uint8), np.ones((3, 3), np.uint8), iterations=3).astype(bool)
        rgb[zone] = src[zone]
    w = alpha.shape[1]
    if a.keep == "left":
        alpha[:, w // 2:] = 0
    elif a.keep == "right":
        alpha[:, : w // 2] = 0
    save_rgba(rgb, alpha, a.out)
    solid_cols = np.nonzero(alpha.max(0) > 0.99)[0]
    print(json.dumps({"out": str(a.out), "filled_hole_px": int(holes.sum()),
                      "solid_x": [int(solid_cols.min()), int(solid_cols.max())] if solid_cols.size else None,
                      "width": int(w)}, ensure_ascii=False))
    return 0


def sky_top(rgb: "np.ndarray", thr: float) -> "np.ndarray":
    """每一列从上往下，第一处亮度梯度超过 thr 的行 = 山脊线。"""
    lum = cv2.GaussianBlur(rgb.mean(-1), (0, 0), 1.2)
    grad = np.abs(cv2.Sobel(lum, cv2.CV_32F, 0, 1, ksize=3)) + np.abs(cv2.Sobel(lum, cv2.CV_32F, 1, 0, ksize=3))
    edge = grad > thr * 4
    h, w = edge.shape
    top = np.where(edge.any(0), edge.argmax(0), h - 1).astype(np.float32)
    return cv2.medianBlur(top.reshape(1, -1), 5).reshape(-1).astype(int)


def cmd_sky(a: argparse.Namespace) -> int:
    rgb = read_rgb(a.image)
    h, w, _ = rgb.shape
    top = sky_top(rgb, a.threshold)
    rows = np.arange(h)[:, None]
    alpha = cv2.GaussianBlur((rows >= top[None, :] + a.inset).astype(np.float32), (0, 0), 0.7)
    save_rgba(rgb, alpha, a.out_front)
    sky = rgb.copy()  # 山线以下用山线处的天空色向下延展，前景移动时露出的是天空而不是山的残影
    for c in range(w):
        t = max(int(top[c]) - 4, 0)
        sky[t:, c] = rgb[t, c]
    sky = cv2.GaussianBlur(sky, (0, 0), 3)
    a.out_back.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(sky.clip(0, 255).astype(np.uint8)).save(a.out_back, quality=80, method=6)
    print(json.dumps({"ridge_min_y": int(top.min()), "ridge_max_y": int(top.max()), "height": h}, ensure_ascii=False))
    return 0


def data_uri(path: Path) -> str:
    mime = mimetypes.guess_type(path.name)[0] or "image/webp"
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


def validate_spec(spec: dict) -> list[str]:
    errs = []
    scenes = spec.get("scenes") or []
    if not spec.get("slide_key"):
        errs.append("缺 slide_key（要和讲解台 manifest 里这一页的 key 一致）")
    if len(scenes) < 2:
        errs.append("至少两幕：穿行的意义在于从一幕走进下一幕")
    planes = spec.get("planes", 1)
    for i, sc in enumerate(scenes):
        if not sc.get("layers"):
            errs.append(f"第 {i + 1} 幕没有图层")
        for L in sc.get("layers") or []:
            if not 0 <= L.get("plane", 0) < planes:
                errs.append(f"第 {i + 1} 幕图层 {L.get('src')} 的 plane 超出 0..{planes - 1}")
        if i > 0:
            sw = sc.get("sweeper")
            if not sw or not sw.get("src"):
                errs.append(f"第 {i + 1} 幕缺 sweeper：转场只用实体遮挡物扫过换场，不做叠化")
            elif not sw.get("from", 105) > sw.get("to", 0):
                errs.append(f"第 {i + 1} 幕 sweeper 要从右往左扫（from > to）")
        text = sc.get("text") or {}
        if text.get("html") and re.search(r"<script|on\w+=", text["html"], re.I):
            errs.append(f"第 {i + 1} 幕文字里不允许脚本")
    if planes > 3:
        errs.append("planes 不超过 3：每张画布是一整屏显存")
    return errs


def cmd_pack(a: argparse.Namespace) -> int:
    spec_path = a.spec.resolve()
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    errs = validate_spec(spec)
    if errs:
        print("\n".join("✗ " + e for e in errs), file=sys.stderr)
        return 1
    base = spec_path.parent
    for sc in spec["scenes"]:
        for L in [*sc.get("layers", []), sc.get("sweeper")]:
            if L:
                src = (base / L["src"]).resolve()
                if not src.is_file():
                    print(f"✗ 找不到图层 {L['src']}", file=sys.stderr)
                    return 1
                L["src"] = data_uri(src)
    css = BASE_CSS + spec.pop("css", "")
    payload = json.dumps(spec, ensure_ascii=False).replace("</", "<\\/")
    engine = ENGINE.read_text(encoding="utf-8")
    js = f"<script>\nwindow.QIFEI_WALKTHROUGHS=(window.QIFEI_WALKTHROUGHS||[]).concat([{payload}]);\n</script>\n<script>\n{engine}\n</script>\n"
    out = a.out_dir
    out.mkdir(parents=True, exist_ok=True)
    (out / "motion.css").write_text(css, encoding="utf-8")
    (out / "motion.dom.html").write_text("", encoding="utf-8")  # 引擎自己往 .slide-frame 里挂节点
    (out / "motion.js").write_text(js, encoding="utf-8")
    title = spec.get("title", spec["slide_key"])
    preview = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} · 穿行预览</title>
<style>
html,body{{margin:0;height:100%;background:#000;overflow:hidden}}
/* 舞台底色只出现在"该有画面却没画出来"的地方；qa 靠它数露底，所以和页面黑边分开 */
#wt-stage{{position:fixed;left:50%;top:50%;width:min(100vw,177.78vh);height:min(56.25vw,100vh);transform:translate(-50%,-50%);background:rgb{STAGE_BG}}}
.hint{{position:fixed;right:16px;bottom:12px;font:12px/1 -apple-system,sans-serif;color:#fff8}}
body.shot .hint{{display:none}}
{css}
</style></head>
<body><div id="wt-stage"></div><div class="hint">→ / 空格 下一步　← 上一步</div>
<script>if(new URLSearchParams(location.search).has('screenshot'))document.body.classList.add('shot');</script>
{js}</body></html>
"""
    (out / "preview.html").write_text(preview, encoding="utf-8")
    size = (out / "motion.js").stat().st_size / 1e6
    print(json.dumps({"out_dir": str(out), "steps": len(spec["scenes"]), "motion_js_mb": round(size, 2)}, ensure_ascii=False))
    if size > 15:
        print(f"⚠ motion.js {size:.1f} MB，超过 15 MB：把图层降到 2K 或减少幕数", file=sys.stderr)
    return 0


def _lin(c: "np.ndarray") -> "np.ndarray":
    c = c / 255
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def luminance(rgb: "np.ndarray") -> "np.ndarray":
    r = _lin(rgb)
    return 0.2126 * r[..., 0] + 0.7152 * r[..., 1] + 0.0722 * r[..., 2]


def contrast_report(box: dict, bg: "np.ndarray") -> dict:
    """box: walkthrough_qa.mjs 写出的文字框；bg: 去掉文字后同一位置的背景截图。"""
    tc = np.array([float(v) for v in re.findall(r"[\d.]+", box["color"])[:3]])
    lb, lt = luminance(bg), luminance(tc[None, None, :])
    c = (np.maximum(lb, lt) + 0.05) / (np.minimum(lb, lt) + 0.05)
    need = 3.0 if box.get("role") == "display" else 4.5
    h, w = c.shape
    cells = [float(np.median(c[r * h // 2:(r + 1) * h // 2, k * w // 3:(k + 1) * w // 3])) for r in range(2) for k in range(3)]
    med, p15 = float(np.median(c)), float(np.percentile(c, 15))
    ok = med >= need and min(cells) >= need * 0.85 and p15 >= need * 0.7
    return {"ok": ok, "need": need, "median": round(med, 2), "p15": round(p15, 2), "worst_cell": round(min(cells), 2)}


def blank_ratio(frame: "np.ndarray", bg: tuple = STAGE_BG, tol: int = 12) -> float:
    return float((np.abs(frame.astype(int) - np.array(bg)).sum(-1) < tol).mean())


def cmd_qa(a: argparse.Namespace) -> int:
    qa = a.qa_dir
    bad = 0
    boxes = json.loads((qa / "text_boxes.json").read_text(encoding="utf-8")) if (qa / "text_boxes.json").is_file() else []
    for b in boxes:
        r = contrast_report(b, read_rgb(qa / b["file"]))
        bad += not r["ok"]
        print(f"{'OK  ' if r['ok'] else 'FAIL'} 对比度 {b['view']:>9} p={b['p']} {b.get('role','body'):7} {b['text'][:14]:<14} 中位 {r['median']:5.2f} 最差15% {r['p15']:5.2f} 最差格 {r['worst_cell']:5.2f} 要求 {r['need']}")
    cast = sorted((qa / "cast").glob("*.png")) if (qa / "cast").is_dir() else []
    if cast:
        ratios = [blank_ratio(read_rgb(f)) for f in cast]
        blank = sum(r > a.blank_limit for r in ratios)
        worst = int(np.argmax(ratios))
        print(f"{'OK  ' if blank == 0 else 'FAIL'} 露底 {len(cast)} 帧中 {blank} 帧露底超过 {a.blank_limit:.0%}，最严重 {ratios[worst]:.1%}（{cast[worst].name}）")
        bad += blank > 0
    elif not a.allow_no_cast:
        print("FAIL 露底 没有 cast/ 录帧：用 walkthrough_qa.mjs --cast 在有头 GPU 浏览器里按实际屏幕尺寸录一遍")
        bad += 1
    return 1 if bad else 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    k = sub.add_parser("key", help="绿幕图 → 透明层")
    k.add_argument("image", type=Path)
    k.add_argument("--out", type=Path, required=True)
    k.add_argument("--lo", type=float, default=40)
    k.add_argument("--hi", type=float, default=120)
    k.add_argument("--erode", type=int, default=2)
    k.add_argument("--keep", choices=["all", "left", "right"], default="all", help="门柱这类左右各一根时，拆成两层")
    k.add_argument("--fill-holes", type=int, default=0, metavar="PX", help="补上面积小于 PX 的封闭空洞（玻璃瓶身）")
    k.add_argument("--fill-from", type=Path, help="补洞像素取自这张图（与绿幕图同尺寸、已对位的整图）")
    k.set_defaults(fn=cmd_key)
    s = sub.add_parser("sky", help="风景底图 → 天空层 + 地景层")
    s.add_argument("image", type=Path)
    s.add_argument("--out-front", type=Path, required=True)
    s.add_argument("--out-back", type=Path, required=True)
    s.add_argument("--threshold", type=float, default=10)
    s.add_argument("--inset", type=int, default=2, help="山脊线往下收几像素，避免带进一圈天空")
    s.set_defaults(fn=cmd_sky)
    p = sub.add_parser("pack", help="walkthrough.json → 讲解台动效包 + 预览页")
    p.add_argument("spec", type=Path)
    p.add_argument("--out-dir", type=Path, required=True)
    p.set_defaults(fn=cmd_pack)
    q = sub.add_parser("qa", help="算 walkthrough_qa.mjs 输出的对比度和露底")
    q.add_argument("qa_dir", type=Path)
    q.add_argument("--blank-limit", type=float, default=0.02)
    q.add_argument("--allow-no-cast", action="store_true", help="只看对比度（例如没有显示器的 CI）")
    q.set_defaults(fn=cmd_qa)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    raise SystemExit(main())
