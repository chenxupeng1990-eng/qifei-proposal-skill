#!/usr/bin/env python3
"""Generate a self-contained Before vs After makeover comparison board.

Pairs each restructured slide (After PNG or rendered HTML preview) against its
source ugly slide snapshot (or structured ugly-diagnosis card when no Before PNG exists),
highlighting resolved issues, new claim thesis, emotion intensity, and layout archetype.
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import sys
from pathlib import Path


def img_to_data_uri(path: Path) -> str:
    ext = path.suffix.lower().lstrip(".") or "png"
    mime = "image/jpeg" if ext in ("jpg", "jpeg") else f"image/{ext}"
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def render_before_fallback_card(src_data: dict) -> str:
    title = html.escape(src_data.get("title") or "(无标题)")
    body = src_data.get("body") or []
    issues = src_data.get("diagnosis") or []
    issue_tags = "".join(
        f'<span style="background:#FBE9E7;color:#A63A2B;font-size:11px;padding:2px 7px;border-radius:3px;">{html.escape(i["code"])}</span>'
        for i in issues
    )
    body_preview = "".join(f'<p style="margin:4px 0;font-size:12px;color:#555;">• {html.escape(b[:85])}</p>' for b in body[:5])
    if not body_preview:
        body_preview = '<p style="color:#888;font-size:12px;">（原稿无正文段落）</p>'
    return (
        f'<div style="aspect-ratio:16/9;background:#ECECEC;border:2px dashed #BDBDBD;border-radius:6px;'
        f'padding:16px;overflow:hidden;display:flex;flex-direction:column;gap:8px;">'
        f'<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;">'
        f'<strong style="font-size:14px;color:#333;">原稿 {html.escape(src_data.get("source_slide_id", ""))}：{title}</strong>'
        f'<div style="display:flex;gap:4px;flex-wrap:wrap;">{issue_tags}</div></div>'
        f'<div style="flex:1;overflow:hidden;">{body_preview}</div>'
        f'<div style="font-size:11px;color:#777;">字数：{src_data.get("char_count", 0)}｜表格/图：{len(src_data.get("table_ids") or [])}｜图资产：{len(src_data.get("asset_ids") or [])}</div>'
        f'</div>'
    )


def render_after_fallback_card(slide: dict, tokens: dict) -> str:
    c = (tokens.get("colors") or {})
    bg = c.get("bg", "#F5F2EB")
    surface = c.get("surface", "#FFFFFF")
    ink = c.get("ink", "#1C211E")
    primary = c.get("primary", "#2B4035")
    accent = c.get("accent", "#B3834D")
    border = c.get("border", "#DDD7CC")
    pts = "".join(
        f'<li style="margin:4px 0;font-size:12px;color:{ink};">{html.escape(str(p)[:70])}</li>'
        for p in (slide.get("on_screen_points") or [])[:4]
    )
    return (
        f'<div style="aspect-ratio:16/9;background:{bg};border:1px solid {border};border-top:4px solid {primary};'
        f'border-radius:6px;padding:18px;display:flex;flex-direction:column;gap:10px;overflow:hidden;">'
        f'<div style="display:flex;justify-content:space-between;font-size:11px;color:{primary};font-weight:700;">'
        f'<span>{html.escape(slide.get("slide_id", ""))} · {html.escape(slide.get("layout_archetype", ""))}</span>'
        f'<span style="color:{accent};">{html.escape(slide.get("emotion_role", ""))} ({slide.get("emotion_intensity", 3)}/5)</span></div>'
        f'<div style="font-size:16px;font-weight:700;color:{ink};line-height:1.3;">{html.escape(slide.get("title", ""))}</div>'
        f'<div style="background:{surface};border:1px solid {border};border-radius:4px;padding:10px 14px;flex:1;">'
        f'<ul style="margin:0;padding-left:16px;">{pts}</ul></div></div>'
    )


def main() -> int:
    for stream in (sys.stdout, sys.stderr):  # Windows 旧控制台打印中文不报错
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, help="Proposal project directory")
    parser.add_argument("--after-dir", default="exports/png", help="Directory containing after-makeover PNGs (P01.png...)")
    parser.add_argument("--out", default="exports/makeover-before-after.html", help="Output comparison HTML path")
    args = parser.parse_args()

    project = Path(args.project).expanduser().resolve()
    inv_path = project / "evidence" / "source-inventory.json"
    deck_path = project / "deck" / "deck-spec.json"
    if not inv_path.is_file() or not deck_path.is_file():
        print("ERROR: requires evidence/source-inventory.json and deck/deck-spec.json", file=sys.stderr)
        return 1

    inv = json.loads(inv_path.read_text(encoding="utf-8"))
    deck = json.loads(deck_path.read_text(encoding="utf-8"))
    tokens_path = project / "deck" / "design-tokens.json"
    tokens = json.loads(tokens_path.read_text(encoding="utf-8")) if tokens_path.is_file() else {}

    src_map = {s["source_slide_id"]: project / s["slide_json_path"] for s in (inv.get("slides") or [])}
    after_dir = Path(args.after_dir)
    if not after_dir.is_absolute():
        after_dir = (project / after_dir).resolve()

    rows_html: list[str] = []
    for slide in deck.get("slides") or []:
        sid = str(slide.get("slide_id") or "")
        src_ids = slide.get("source_slides") or []
        first_src = src_ids[0] if src_ids else None
        src_data = json.loads(src_map[first_src].read_text(encoding="utf-8")) if (first_src and first_src in src_map and src_map[first_src].is_file()) else None

        # Before pane
        if src_data and src_data.get("before_png") and (project / src_data["before_png"]).is_file():
            before_pane = (
                f'<img src="{img_to_data_uri(project / src_data["before_png"])}" '
                f'alt="Before {html.escape(first_src or "")}" style="width:100%;aspect-ratio:16/9;object-fit:contain;border:1px solid #D8D4CC;border-radius:6px;background:#FFF;"/>'
            )
        elif src_data:
            before_pane = render_before_fallback_card(src_data)
        else:
            before_pane = (
                '<div style="aspect-ratio:16/9;background:#F4F2EE;border:1px dashed #CCC;border-radius:6px;'
                'display:flex;align-items:center;justify-content:center;color:#777;font-size:13px;">新增叙事过渡页（原稿无对应页）</div>'
            )

        # After pane
        after_png = after_dir / f"{sid}.png"
        if after_png.is_file():
            after_pane = (
                f'<img src="{img_to_data_uri(after_png)}" alt="After {html.escape(sid)}" '
                f'style="width:100%;aspect-ratio:16/9;object-fit:contain;border:1px solid #C8D1CC;border-radius:6px;background:#FFF;"/>'
            )
        else:
            after_pane = render_after_fallback_card(slide, tokens)

        meta_badge = (
            f"原稿 {', '.join(src_ids) if src_ids else '新增'} → 新页 {sid}（`{slide.get('slide_key', '')}`）｜"
            f"版式：{slide.get('layout_archetype', '')}｜情绪：{slide.get('emotion_role', '')} ({slide.get('emotion_intensity', 3)}/5)"
        )
        rows_html.append(
            f'<article style="background:#FFFFFF;border:1px solid #E2DDD4;border-radius:10px;padding:20px;margin-bottom:20px;">'
            f'<div style="font-size:13px;color:#5D645F;margin-bottom:12px;font-weight:600;">{html.escape(meta_badge)}</div>'
            f'<div style="display:grid;grid-template-columns:1fr 1fr;gap:18px;align-items:start;">'
            f'<div><div style="font-size:11px;font-weight:700;color:#A63A2B;letter-spacing:0.12em;margin-bottom:6px;">BEFORE · 原稿</div>{before_pane}</div>'
            f'<div><div style="font-size:11px;font-weight:700;color:#2B4035;letter-spacing:0.12em;margin-bottom:6px;">AFTER · 升维重塑</div>{after_pane}</div>'
            f'</div></article>'
        )

    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = (project / out_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    html_doc = (
        "<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'>"
        "<title>Deck Makeover · Before vs After 改造对照板</title></head>"
        "<body style='margin:0;padding:36px;background:#F3F1EC;font-family:\"PingFang SC\",\"Noto Sans SC\",sans-serif;color:#1C211E;'>"
        "<div style='max-width:1280px;margin:0 auto;'>"
        f"<h1 style='margin:0 0 6px;font-size:28px;'>PPT 升维改造对照板（Before vs After）</h1>"
        f"<p style='margin:0 0 24px;color:#5D635E;font-size:14px;'>总核心论点：{html.escape(str(deck.get('core_thesis') or ''))}｜"
        f"视觉系统：{html.escape(str(tokens.get('archetype_name') or '自定义'))}｜共 {len(deck.get('slides') or [])} 页</p>"
        + "".join(rows_html)
        + "</div></body></html>\n"
    )
    out_path.write_text(html_doc, encoding="utf-8")

    state_path = project / "project-state.json"
    if state_path.is_file():
        state = json.loads(state_path.read_text(encoding="utf-8"))
        mk = dict(state.get("makeover") or {})
        try:
            mk["compare_report_path"] = out_path.resolve().relative_to(project.resolve()).as_posix()
        except ValueError:
            mk["compare_report_path"] = str(out_path)
        state["makeover"] = mk
        state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"Generated Before/After comparison board ({len(rows_html)} slide(s)) → {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
