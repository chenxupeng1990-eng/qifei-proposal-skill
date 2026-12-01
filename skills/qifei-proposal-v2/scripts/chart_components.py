#!/usr/bin/env python3
"""Reusable commercial chart & layout components for Qifei proposals.

Zero third-party dependencies. Reads colors from deck/design-tokens.json when provided
and emits clean HTML/SVG fragments tagged with semantic `data-motion-anchor` attributes.

Included components:
  1. render_gp_funnel_3col      - 3-channel GP1 -> GP2 -> GP3 -> EBT funnel
  2. render_five_year_combo     - 5-year stacked bars + YoY growth dual-axis line
  3. render_price_tier_bars     - 100% price-tier stacked comparison bars
  4. render_imc_four_step       - 4-stage IMC campaign cadence timeline
  5. render_logo_matrix         - 4x3 / 5x2 channel or brand logo wall
  6. render_consensus_three_cards - 3-column partnership consensus cards with highlight ask
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path


DEFAULT_PALETTE = {
    "bg": "#F7F5F0",
    "surface": "#FFFFFF",
    "ink": "#1F2A24",
    "muted": "#5F6B64",
    "primary": "#2D4739",
    "secondary": "#6B8273",
    "accent": "#B8844A",
    "danger": "#A63A2B",
    "danger_soft": "#FBF0EE",
    "border": "#DDD8CE",
    "series": ["#2D4739", "#6B8273", "#B8844A", "#9FA89E", "#D6CFC2"],
}


def resolve_palette(tokens: dict | None) -> dict:
    p = dict(DEFAULT_PALETTE)
    if not isinstance(tokens, dict):
        return p
    colors = tokens.get("colors") if isinstance(tokens.get("colors"), dict) else {}
    mapping = {
        "bg": ("background", "bg", "canvas"),
        "surface": ("surface", "card", "panel"),
        "ink": ("ink", "text", "text_primary"),
        "muted": ("muted", "text_secondary", "caption"),
        "primary": ("primary", "brand", "brand_primary"),
        "secondary": ("secondary", "brand_secondary"),
        "accent": ("accent", "highlight", "gold"),
        "danger": ("danger", "negative", "alert"),
        "border": ("border", "line", "divider"),
    }
    for target, keys in mapping.items():
        for k in keys:
            val = colors.get(k)
            if isinstance(val, str) and val.strip():
                p[target] = val.strip()
                break
    series = colors.get("series")
    if isinstance(series, list) and len(series) >= 2:
        p["series"] = [str(c) for c in series]
    else:
        p["series"] = [p["primary"], p["secondary"], p["accent"], p["muted"], p["border"]]
    return p


def esc(val: object) -> str:
    return html.escape(str(val if val is not None else ""))


def fmt_pct(val: float, signed: bool = False) -> str:
    if signed:
        sign = "+" if val > 0 else ("−" if val < 0 else "")
        return f"{sign}{abs(val):.1f}%"
    return f"{val:.1f}%"


def render_gp_funnel_3col(
    channels: list[dict],
    tokens: dict | None = None,
    *,
    title: str = "",
    lang: str = "zh",
) -> str:
    """Render a 3-column GP1 -> GP2 -> GP3 channel profitability funnel."""
    pal = resolve_palette(tokens)
    cards_html: list[str] = []
    for idx, ch in enumerate(channels, start=1):
        cid = esc(ch.get("id") or f"ch{idx}")
        name = esc(ch.get("name_en" if lang == "en" else "name") or ch.get("name") or f"Channel {idx}")
        subtitle = esc(ch.get("subtitle_en" if lang == "en" else "subtitle") or ch.get("subtitle") or "")
        badge = esc(ch.get("badge_en" if lang == "en" else "badge") or ch.get("badge") or "")
        gp1 = float(ch.get("gp1_pct", 0.0))
        gp2 = float(ch.get("gp2_pct", 0.0))
        gp3 = float(ch.get("gp3_pct", 0.0))
        net_rev = float(ch.get("net_revenue_pct", 100.0))
        is_loss = gp3 < 0
        gp3_color = pal["danger"] if is_loss else pal["primary"]
        gp3_bg = pal["danger_soft"] if is_loss else "#EDF3EF"
        badge_bg = pal["danger"] if is_loss else pal["primary"]

        rows = ch.get("breakdown") or []
        row_items = []
        for r in rows:
            label = esc(r.get("label_en" if lang == "en" else "label") or r.get("label") or "")
            val_str = esc(r.get("display") or fmt_pct(float(r.get("pct", 0.0)), signed=True))
            hl = bool(r.get("highlight"))
            weight = "700" if hl else "400"
            col = gp3_color if hl else pal["ink"]
            row_items.append(
                f'<div style="display:flex;justify-content:space-between;gap:12px;padding:7px 0;'
                f'border-bottom:1px solid {pal["border"]};font-size:14px;color:{col};font-weight:{weight};">'
                f'<span>{label}</span><span style="font-variant-numeric:tabular-nums;">{val_str}</span></div>'
            )

        takeaway = esc(ch.get("takeaway_en" if lang == "en" else "takeaway") or ch.get("takeaway") or "")
        net_label = "Net Rev" if lang == "en" else "净营收"
        cards_html.append(
            f'<section data-motion-anchor="funnel-{cid}" style="background:{pal["surface"]};'
            f'border:1px solid {pal["border"]};border-top:4px solid {gp3_color};border-radius:8px;'
            f'padding:20px 22px;display:flex;flex-direction:column;gap:12px;">'
            f'<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;">'
            f'<div><div style="font-size:19px;font-weight:700;color:{pal["ink"]};">{idx:02d} {name}</div>'
            f'<div style="font-size:13px;color:{pal["muted"]};margin-top:2px;">{subtitle}</div></div>'
            + (
                f'<span style="background:{badge_bg};color:#FFFFFF;font-size:12px;font-weight:600;'
                f'padding:4px 10px;border-radius:4px;white-space:nowrap;">{badge}</span>'
                if badge else ""
            )
            + f'</div>'
            f'<svg viewBox="0 0 360 156" width="100%" height="156" role="img" aria-label="{name} GP Funnel">'
            f'<polygon points="10,6 350,6 334,40 26,40" fill="{pal["border"]}"/>'
            f'<text x="180" y="28" text-anchor="middle" fill="{pal["ink"]}" font-size="14" font-weight="600">'
            f'{net_label} · {fmt_pct(net_rev)}</text>'
            f'<polygon points="34,48 326,48 310,82 50,82" fill="{pal["primary"]}"/>'
            f'<text x="180" y="70" text-anchor="middle" fill="#FFFFFF" font-size="15" font-weight="700">'
            f'GP1 {fmt_pct(gp1)}</text>'
            f'<polygon points="58,90 302,90 288,124 72,124" fill="{pal["secondary"]}"/>'
            f'<text x="180" y="112" text-anchor="middle" fill="#FFFFFF" font-size="15" font-weight="700">'
            f'GP2 {fmt_pct(gp2)}</text>'
            f'<rect x="74" y="130" width="212" height="24" rx="4" fill="{gp3_bg}" stroke="{gp3_color}" stroke-width="1.5"/>'
            f'<text x="180" y="147" text-anchor="middle" fill="{gp3_color}" font-size="15" font-weight="700">'
            f'GP3 {fmt_pct(gp3, signed=True)}</text>'
            f'</svg>'
            f'<div>{"".join(row_items)}</div>'
            + (
                f'<div style="border-left:3px solid {gp3_color};padding:6px 10px;font-size:13px;'
                f'color:{pal["muted"]};background:{pal["bg"]};">{takeaway}</div>'
                if takeaway else ""
            )
            + "</section>"
        )

    cols = max(1, min(len(channels), 3))
    header = f'<div style="font-size:18px;font-weight:700;color:{pal["ink"]};margin-bottom:12px;">{esc(title)}</div>' if title else ""
    return (
        f'<div class="qifei-chart qifei-gp-funnel" data-motion-anchor="gp-funnel-grid">'
        f'{header}<div style="display:grid;grid-template-columns:repeat({cols},minmax(0,1fr));gap:20px;">'
        f'{"".join(cards_html)}</div></div>'
    )


def render_five_year_combo(
    years: list[str],
    series: list[dict],
    yoy_pct: list[float | None] | None = None,
    tokens: dict | None = None,
    *,
    unit: str = "M RMB",
    lang: str = "zh",
) -> str:
    """Render a 5-year stacked bar chart with optional YoY growth overlay line."""
    pal = resolve_palette(tokens)
    n = max(1, len(years))
    totals = [sum(float(s["values"][i]) for s in series if i < len(s.get("values") or [])) for i in range(n)]
    max_total = max(totals) if totals and max(totals) > 0 else 1.0

    W, H = 920, 380
    pad_l, pad_r, pad_t, pad_b = 58, 58, 52, 56
    plot_w = W - pad_l - pad_r
    plot_h = H - pad_t - pad_b
    slot_w = plot_w / n
    bar_w = min(78.0, slot_w * 0.48)

    svg_parts: list[str] = [
        f'<svg class="qifei-chart qifei-five-year-combo" viewBox="0 0 {W} {H}" width="100%" height="{H}" role="img">',
        f'<line x1="{pad_l}" y1="{pad_t + plot_h}" x2="{W - pad_r}" y2="{pad_t + plot_h}" stroke="{pal["border"]}" stroke-width="1.5"/>',
        f'<text x="{pad_l}" y="22" fill="{pal["muted"]}" font-size="13">{esc(unit)}</text>',
    ]

    # Legend
    lx = W - pad_r
    for s_idx in range(len(series) - 1, -1, -1):
        s = series[s_idx]
        color = s.get("color") or pal["series"][s_idx % len(pal["series"])]
        label = esc(s.get("name_en" if lang == "en" else "name") or s.get("name") or f"S{s_idx+1}")
        est_w = max(68, len(label) * 11 + 22)
        lx -= est_w
        svg_parts.append(
            f'<rect x="{lx:.1f}" y="11" width="12" height="12" rx="2" fill="{color}"/>'
            f'<text x="{lx + 18:.1f}" y="22" fill="{pal["ink"]}" font-size="13">{label}</text>'
        )

    # Stacked bars
    centers: list[float] = []
    for i, yr in enumerate(years):
        cx = pad_l + slot_w * (i + 0.5)
        centers.append(cx)
        y_cursor = pad_t + plot_h
        group_rects = []
        for s_idx, s in enumerate(series):
            val = float(s["values"][i]) if i < len(s.get("values") or []) else 0.0
            h_px = (val / max_total) * (plot_h * 0.86)
            y_cursor -= h_px
            color = s.get("color") or pal["series"][s_idx % len(pal["series"])]
            group_rects.append(
                f'<rect x="{cx - bar_w / 2:.1f}" y="{y_cursor:.1f}" width="{bar_w:.1f}" height="{max(0.0, h_px):.1f}" fill="{color}"/>'
            )
        svg_parts.append(
            f'<g data-motion-anchor="year-{esc(yr)}">'
            + "".join(group_rects)
            + f'<text x="{cx:.1f}" y="{y_cursor - 8:.1f}" text-anchor="middle" fill="{pal["ink"]}" font-size="14" font-weight="700">{totals[i]:.1f}</text>'
            + f'<text x="{cx:.1f}" y="{pad_t + plot_h + 26}" text-anchor="middle" fill="{pal["ink"]}" font-size="14" font-weight="600">{esc(yr)}</text>'
            + "</g>"
        )

    # YoY growth line
    if yoy_pct:
        valid = [float(v) for v in yoy_pct if v is not None]
        if valid:
            lo, hi = min(0.0, min(valid)), max(valid)
            span = max(1.0, hi - lo)
            pts: list[tuple[float, float, float]] = []
            for i, val in enumerate(yoy_pct[:n]):
                if val is None:
                    continue
                fv = float(val)
                py = pad_t + plot_h * 0.65 - ((fv - lo) / span) * (plot_h * 0.52)
                pts.append((centers[i], py, fv))
            if len(pts) >= 2:
                poly = " ".join(f"{x:.1f},{y:.1f}" for x, y, _ in pts)
                svg_parts.append(
                    f'<polyline data-motion-anchor="yoy-line" fill="none" stroke="{pal["accent"]}" stroke-width="2.5" points="{poly}"/>'
                )
            for idx_p, (px, py, fv) in enumerate(pts):
                svg_parts.append(
                    f'<circle data-motion-anchor="yoy-dot-{idx_p}" cx="{px:.1f}" cy="{py:.1f}" r="5" fill="{pal["surface"]}" stroke="{pal["accent"]}" stroke-width="2.5"/>'
                    f'<text x="{px:.1f}" y="{py - 11:.1f}" text-anchor="middle" fill="{pal["accent"]}" font-size="12" font-weight="700">{fmt_pct(fv, signed=True)}</text>'
                )

    svg_parts.append("</svg>")
    return "".join(svg_parts)


def render_price_tier_bars(
    rows: list[dict],
    tiers: list[str],
    tokens: dict | None = None,
    *,
    lang: str = "zh",
) -> str:
    """Render 100% stacked horizontal bars comparing price-tier mix across brands/categories."""
    pal = resolve_palette(tokens)
    legend_items = []
    for t_idx, tier in enumerate(tiers):
        col = pal["series"][t_idx % len(pal["series"])]
        legend_items.append(
            f'<span style="display:inline-flex;align-items:center;gap:6px;font-size:13px;color:{pal["ink"]};">'
            f'<span style="width:12px;height:12px;border-radius:2px;background:{col};display:inline-block;"></span>'
            f'{esc(tier)}</span>'
        )

    bar_rows = []
    for r_idx, row in enumerate(rows):
        label = esc(row.get("name_en" if lang == "en" else "name") or row.get("name") or f"Row {r_idx + 1}")
        shares = [max(0.0, float(v)) for v in (row.get("shares") or [])]
        total = sum(shares) or 100.0
        segs = []
        for s_idx, v in enumerate(shares):
            pct = (v / total) * 100.0
            col = pal["series"][s_idx % len(pal["series"])]
            txt = f"{pct:.0f}%" if pct >= 10 else ""
            segs.append(
                f'<div style="width:{pct:.2f}%;background:{col};color:#FFFFFF;font-size:13px;font-weight:600;'
                f'display:flex;align-items:center;justify-content:center;overflow:hidden;">{txt}</div>'
            )
        bar_rows.append(
            f'<div data-motion-anchor="tier-row-{r_idx + 1}" style="display:grid;grid-template-columns:160px 1fr;gap:14px;align-items:center;">'
            f'<div style="font-size:14px;font-weight:600;color:{pal["ink"]};">{label}</div>'
            f'<div style="display:flex;height:34px;border-radius:6px;overflow:hidden;border:1px solid {pal["border"]};">'
            f'{"".join(segs)}</div></div>'
        )

    return (
        f'<div class="qifei-chart qifei-price-tiers" data-motion-anchor="price-tier-bars" '
        f'style="display:flex;flex-direction:column;gap:14px;">'
        f'<div style="display:flex;flex-wrap:wrap;gap:16px;">{"".join(legend_items)}</div>'
        f'{"".join(bar_rows)}</div>'
    )


def render_imc_four_step(
    steps: list[dict],
    tokens: dict | None = None,
    *,
    lang: str = "zh",
) -> str:
    """Render a 4-stage IMC campaign cadence timeline."""
    pal = resolve_palette(tokens)
    cols = max(1, min(len(steps), 4))
    cards = []
    for idx, step in enumerate(steps, start=1):
        phase_tag = esc(step.get("window_en" if lang == "en" else "window") or step.get("window") or f"Phase {idx}")
        title = esc(step.get("title_en" if lang == "en" else "title") or step.get("title") or "")
        actions = step.get("actions_en" if lang == "en" else "actions") or step.get("actions") or []
        kpi = esc(step.get("kpi_en" if lang == "en" else "kpi") or step.get("kpi") or "")
        bullets = "".join(f'<li style="margin:4px 0;">{esc(a)}</li>' for a in actions)
        cards.append(
            f'<article data-motion-anchor="imc-step-{idx}" style="background:{pal["surface"]};'
            f'border:1px solid {pal["border"]};border-radius:8px;padding:18px;display:flex;flex-direction:column;gap:10px;">'
            f'<div style="display:flex;align-items:center;justify-content:space-between;">'
            f'<span style="background:{pal["primary"]};color:#FFFFFF;font-size:12px;font-weight:700;padding:3px 9px;border-radius:4px;">0{idx}</span>'
            f'<span style="font-size:12px;color:{pal["accent"]};font-weight:600;">{phase_tag}</span></div>'
            f'<div style="font-size:17px;font-weight:700;color:{pal["ink"]};">{title}</div>'
            f'<ul style="margin:0;padding-left:18px;font-size:14px;color:{pal["muted"]};line-height:1.5;">{bullets}</ul>'
            + (
                f'<div style="margin-top:auto;padding-top:8px;border-top:1px solid {pal["border"]};'
                f'font-size:13px;font-weight:600;color:{pal["primary"]};">{kpi}</div>'
                if kpi else ""
            )
            + "</article>"
        )
    return (
        f'<div class="qifei-chart qifei-imc-timeline" data-motion-anchor="imc-timeline" '
        f'style="display:grid;grid-template-columns:repeat({cols},minmax(0,1fr));gap:16px;">'
        f'{"".join(cards)}</div>'
    )


def render_logo_matrix(
    items: list[dict],
    cols: int = 4,
    tokens: dict | None = None,
    *,
    lang: str = "zh",
) -> str:
    """Render a clean channel / partner logo wall (4x3 or 5x2)."""
    pal = resolve_palette(tokens)
    cells = []
    for idx, item in enumerate(items, start=1):
        name = esc(item.get("name_en" if lang == "en" else "name") or item.get("name") or "")
        tag = esc(item.get("tag_en" if lang == "en" else "tag") or item.get("tag") or "")
        src = str(item.get("logo_src") or "").strip()
        media = (
            f'<img src="{esc(src)}" alt="{name}" style="max-width:80%;max-height:48px;object-fit:contain;display:block;"/>'
            if src
            else f'<div style="font-size:18px;font-weight:700;color:{pal["ink"]};letter-spacing:0.04em;">{name}</div>'
        )
        cells.append(
            f'<div data-motion-anchor="logo-cell-{idx}" style="background:{pal["surface"]};'
            f'border:1px solid {pal["border"]};border-radius:8px;padding:16px;min-height:92px;'
            f'display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px;text-align:center;">'
            f'{media}'
            + (f'<div style="font-size:12px;color:{pal["muted"]};">{tag}</div>' if tag else "")
            + "</div>"
        )
    return (
        f'<div class="qifei-chart qifei-logo-matrix" data-motion-anchor="logo-matrix" '
        f'style="display:grid;grid-template-columns:repeat({max(1, cols)},minmax(0,1fr));gap:14px;">'
        f'{"".join(cells)}</div>'
    )


def render_consensus_three_cards(
    cards: list[dict],
    tokens: dict | None = None,
    *,
    lang: str = "zh",
) -> str:
    """Render 3 partnership consensus cards with an optional highlighted negotiation-ask strip."""
    pal = resolve_palette(tokens)
    cols = max(1, min(len(cards), 3))
    rendered = []
    for idx, card in enumerate(cards, start=1):
        title = esc(card.get("title_en" if lang == "en" else "title") or card.get("title") or "")
        points = card.get("points_en" if lang == "en" else "points") or card.get("points") or []
        ask = esc(card.get("highlight_ask_en" if lang == "en" else "highlight_ask") or card.get("highlight_ask") or "")
        is_featured = bool(card.get("featured") or ask)
        border_top = pal["accent"] if is_featured else pal["primary"]
        items_html = "".join(f'<li style="margin:6px 0;">{esc(pt)}</li>' for pt in points)
        rendered.append(
            f'<section data-motion-anchor="consensus-card-{idx}" style="background:{pal["surface"]};'
            f'border:1px solid {pal["border"]};border-top:4px solid {border_top};border-radius:8px;'
            f'padding:22px;display:flex;flex-direction:column;gap:12px;">'
            f'<div style="font-size:13px;font-weight:700;color:{border_top};letter-spacing:0.08em;">0{idx}</div>'
            f'<div style="font-size:20px;font-weight:700;color:{pal["ink"]};">{title}</div>'
            f'<ul style="margin:0;padding-left:18px;font-size:15px;color:{pal["muted"]};line-height:1.55;">{items_html}</ul>'
            + (
                f'<div data-motion-anchor="consensus-ask-{idx}" style="margin-top:auto;background:{pal["bg"]};'
                f'border-left:4px solid {pal["accent"]};padding:10px 12px;font-size:14px;font-weight:700;color:{pal["ink"]};">{ask}</div>'
                if ask else ""
            )
            + "</section>"
        )
    return (
        f'<div class="qifei-chart qifei-consensus-cards" data-motion-anchor="consensus-grid" '
        f'style="display:grid;grid-template-columns:repeat({cols},minmax(0,1fr));gap:20px;">'
        f'{"".join(rendered)}</div>'
    )


REGISTRY = {
    "gp_funnel_3col": lambda d, t, lang: render_gp_funnel_3col(d.get("channels") or [], t, title=d.get("title", ""), lang=lang),
    "five_year_combo": lambda d, t, lang: render_five_year_combo(d.get("years") or [], d.get("series") or [], d.get("yoy_pct"), t, unit=d.get("unit", "M RMB"), lang=lang),
    "price_tier_bars": lambda d, t, lang: render_price_tier_bars(d.get("rows") or [], d.get("tiers") or [], t, lang=lang),
    "imc_four_step": lambda d, t, lang: render_imc_four_step(d.get("steps") or [], t, lang=lang),
    "logo_matrix": lambda d, t, lang: render_logo_matrix(d.get("items") or [], int(d.get("cols", 4)), t, lang=lang),
    "consensus_three_cards": lambda d, t, lang: render_consensus_three_cards(d.get("cards") or [], t, lang=lang),
}


def main() -> int:
    # Windows 旧控制台（cp1252 等）打印中文不报错
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--component", required=True, choices=sorted(REGISTRY.keys()))
    parser.add_argument("--data", required=True, help="JSON input file for the component")
    parser.add_argument("--tokens", help="Optional deck/design-tokens.json path")
    parser.add_argument("--lang", choices=("zh", "en"), default="zh")
    parser.add_argument("--out", help="Write rendered HTML fragment to this file (stdout when omitted)")
    args = parser.parse_args()

    data = json.loads(Path(args.data).read_text(encoding="utf-8"))
    tokens = json.loads(Path(args.tokens).read_text(encoding="utf-8")) if args.tokens else None
    rendered = REGISTRY[args.component](data, tokens, args.lang)
    if args.out:
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(rendered + "\n", encoding="utf-8")
        print(f"Rendered {args.component} → {out_p}")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
