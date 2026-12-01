#!/usr/bin/env python3
"""Deterministic anti-AI-slop palette, typography floor, and shared-background auditor.

Checks deck/design-tokens.json (and optional rendered HTML slides) to prevent:
  1. AI_TEAL_ORANGE_CLASH: competing cyan/teal + orange/copper accents (classic AI cyber/fintech slop)
  2. AI_NEON_CLASH: neon/high-saturation bright accents or purple+cyan clashes on dark backgrounds
  3. MULTI_SATURATED_ACCENTS: >1 chromatic accent hue family (enforces 60-30-10 single restrained accent)
  4. ALL_DARK_NO_BREATHING: all-dark deck without light editorial surfaces or explicit dark rationale
  5. TYPOGRAPHY_FLOOR: body/title/source below 1920x1080 readability floor (EN vs ZH aware)
  6. AI_NEON_GLOW / SHARED_GENERIC_BACKGROUND: glowing CSS shadows or reusing the same background
     image across multiple content slides (enforces qifei-proposal-v2 carrier-per-slide discipline)
"""

from __future__ import annotations

import argparse
import colorsys
import json
import re
import sys
from collections import Counter
from pathlib import Path


HEX_RE = re.compile(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
CSS_VAR_RE = re.compile(r"--([a-zA-Z0-9_-]+)\s*:\s*(#[0-9a-fA-F]{3,6})\b")
BG_URL_RE = re.compile(r"""url\(\s*['"]?([^'")]+)['"]?\s*\)""", re.IGNORECASE)
IMG_TAG_RE = re.compile(r"""<img\b[^>]*>""", re.IGNORECASE)
SVG_TAG_RE = re.compile(r"""<svg\b[^>]*>.*?</svg>""", re.IGNORECASE | re.DOTALL)
STYLE_SCRIPT_RE = re.compile(r"""<(?:style|script)\b[^>]*>.*?</(?:style|script)>""", re.IGNORECASE | re.DOTALL)
HTML_TAG_RE = re.compile(r"""<[^>]+>""")
SRC_ATTR_RE = re.compile(r"""src\s*=\s*['"]([^'"]+)['"]""", re.IGNORECASE)
DATA_LOGO_RE = re.compile(r"""data-logo\s*=""", re.IGNORECASE)
CLASS_LOGO_RE = re.compile(r"""class\s*=\s*['"][^'"]*logo[^'"]*['"]""", re.IGNORECASE)
CLASS_BG_RE = re.compile(r"""class\s*=\s*['"][^'"]*(?:bg|background|hero-bg|full-bleed)[^'"]*['"]""", re.IGNORECASE)
BORDER_COLOR_RE = re.compile(
    r"border(?:-[a-z]+)?\s*:\s*\d+(?:\.\d+)?px\s+solid\s+(#[0-9a-fA-F]{3,6}|rgba?\([^)]+\))",
    re.IGNORECASE,
)
NEON_SHADOW_RE = re.compile(
    r"box-shadow\s*:\s*0(?:px)?\s+0(?:px)?\s+(\d+)px[^;]*rgba\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)",
    re.IGNORECASE,
)

ACCENT_KEY_HINTS = (
    "accent",
    "secondary",
    "highlight",
    "teal",
    "cyan",
    "blue",
    "orange",
    "copper",
    "amber",
    "gold",
    "purple",
    "violet",
    "neon",
    "chart",
    "stroke",
    "line",
    "cta",
    "primary",
)
BG_KEY_HINTS = ("bg", "background", "surface", "canvas", "paper", "card", "panel")


def parse_hex(hex_str: str) -> tuple[int, int, int] | None:
    s = hex_str.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        return None
    try:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    except ValueError:
        return None


def rgb_to_hsl(r: int, g: int, b: int) -> tuple[float, float, float]:
    """Return (hue_deg 0..360, sat_pct 0..100, light_pct 0..100)."""
    h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    return round(h * 360.0, 1), round(s * 100.0, 1), round(l * 100.0, 1)


def hue_distance(h1: float, h2: float) -> float:
    d = abs(h1 - h2) % 360.0
    return min(d, 360.0 - d)


def flatten_colors(obj: object, prefix: str = "") -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            key = f"{prefix}.{k}" if prefix else str(k)
            found.extend(flatten_colors(v, key))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            found.extend(flatten_colors(v, f"{prefix}[{i}]"))
    elif isinstance(obj, str):
        for m in HEX_RE.finditer(obj):
            found.append((prefix, f"#{m.group(1)}"))
    return found


def is_teal_blue(h: float, s: float, l: float) -> bool:
    return 165.0 <= h <= 228.0 and s >= 30.0 and 20.0 <= l <= 78.0


def is_orange_copper(h: float, s: float, l: float) -> bool:
    return 12.0 <= h <= 46.0 and s >= 35.0 and 28.0 <= l <= 75.0


def is_cyber_purple(h: float, s: float, l: float) -> bool:
    return 255.0 <= h <= 315.0 and s >= 45.0 and 35.0 <= l <= 80.0


def audit_tokens(tokens: dict, html_files: list[Path] | None = None) -> dict:
    p0: list[dict] = []
    warnings: list[dict] = []

    override = bool(tokens.get("official_brand_override")) or bool(
        (tokens.get("colors") or {}).get("official_brand_override")
        if isinstance(tokens.get("colors"), dict)
        else False
    )

    color_source = tokens.get("colors") if isinstance(tokens.get("colors"), dict) else tokens
    raw_colors = flatten_colors(color_source)

    # Also harvest CSS custom properties from HTML files if provided
    css_colors: list[tuple[str, str]] = []
    if html_files:
        for hf in html_files:
            if hf.is_file():
                text = hf.read_text(encoding="utf-8", errors="ignore")
                for name, hx in CSS_VAR_RE.findall(text):
                    css_colors.append((f"css.--{name}", hx))

    all_entries = raw_colors + css_colors
    accent_hsls: list[tuple[str, str, float, float, float]] = []
    bg_hsls: list[tuple[str, str, float, float, float]] = []

    for key, hx in all_entries:
        rgb = parse_hex(hx)
        if not rgb:
            continue
        h, s, l = rgb_to_hsl(*rgb)
        k_low = key.lower()
        if any(hint in k_low for hint in BG_KEY_HINTS) and not any(
            x in k_low for x in ("accent", "secondary", "highlight", "text", "ink")
        ):
            bg_hsls.append((key, hx, h, s, l))
        elif any(hint in k_low for hint in ACCENT_KEY_HINTS):
            accent_hsls.append((key, hx, h, s, l))

    # Deduplicate by hex for accent analysis
    unique_accents: dict[str, tuple[str, float, float, float]] = {}
    for key, hx, h, s, l in accent_hsls:
        unique_accents.setdefault(hx.lower(), (key, h, s, l))

    # 1. Detect Teal/Cyan + Orange/Copper AI clash
    teals = [(k, hx, h, s, l) for hx, (k, h, s, l) in unique_accents.items() if is_teal_blue(h, s, l)]
    oranges = [(k, hx, h, s, l) for hx, (k, h, s, l) in unique_accents.items() if is_orange_copper(h, s, l)]
    if teals and oranges and not override:
        p0.append({
            "code": "AI_TEAL_ORANGE_CLASH",
            "message": (
                f"Detected classic AI-slop blue/teal + orange/copper clash: "
                f"teal={teals[0][1]} ({teals[0][0]}, H={teals[0][2]}° S={teals[0][3]}%) vs "
                f"orange={oranges[0][1]} ({oranges[0][0]}, H={oranges[0][2]}° S={oranges[0][3]}%). "
                "Drop one hue and switch to ONE restrained material accent + neutral/monochrome gray scale."
            ),
        })

    # 2. Detect dark-background neon / purple-cyan cyber clash
    dark_bgs = [b for b in bg_hsls if b[4] < 24.0]
    light_bgs = [b for b in bg_hsls if b[4] >= 75.0]
    if dark_bgs and not override:
        neons = [(k, hx, h, s, l) for hx, (k, h, s, l) in unique_accents.items() if s >= 72.0 and l >= 48.0]
        if neons:
            p0.append({
                "code": "AI_NEON_ON_DARK",
                "message": (
                    f"Neon high-saturation accent on dark canvas: {neons[0][1]} ({neons[0][0]}, "
                    f"S={neons[0][3]}% L={neons[0][4]}%). Lower saturation to editorial pigment levels."
                ),
            })
        purples = [(k, hx, h, s, l) for hx, (k, h, s, l) in unique_accents.items() if is_cyber_purple(h, s, l)]
        if purples and teals:
            p0.append({
                "code": "AI_PURPLE_CYAN_CLASH",
                "message": (
                    f"Detected cyber purple ({purples[0][1]}) + cyan/teal ({teals[0][1]}) clash on dark background."
                ),
            })

    # 3. Single chromatic accent discipline (60-30-10)
    chromatic = [(k, hx, h, s, l) for hx, (k, h, s, l) in unique_accents.items() if s >= 35.0 and 15.0 <= l <= 85.0]
    hue_clusters: list[tuple[str, str, float]] = []
    for k, hx, h, s, l in chromatic:
        if all(hue_distance(h, existing_h) >= 35.0 for _, _, existing_h in hue_clusters):
            hue_clusters.append((k, hx, h))
    if len(hue_clusters) > 1 and not override:
        listed = ", ".join(f"{hx}({k}, {h}°)" for k, hx, h in hue_clusters)
        p0.append({
            "code": "MULTI_SATURATED_ACCENTS",
            "message": (
                f"Found {len(hue_clusters)} competing chromatic accent hue families: {listed}. "
                "Keep ONE restrained brand/material accent hue; use monochrome tints + neutral ink/gray for secondary data."
            ),
        })

    # 4. Light/dark breathing rhythm check
    if dark_bgs and not light_bgs and not str(tokens.get("all_dark_rationale") or "").strip():
        warnings.append({
            "code": "ALL_DARK_NO_BREATHING",
            "message": (
                "Palette defines dark surfaces without any light editorial/paper surface (L>=75%) "
                "or explicit 'all_dark_rationale'. Default to 65-75% light paper surfaces with 25-35% dark climax rhythm."
            ),
        })

    # 5. Typography floor check (EN vs ZH)
    lang = str(tokens.get("language") or "zh").strip().lower()
    tscale = tokens.get("type_scale")
    if isinstance(tscale, dict):
        body_px = (tscale.get("body") or {}).get("px") if isinstance(tscale.get("body"), dict) else None
        title_px = (tscale.get("title") or {}).get("px") if isinstance(tscale.get("title"), dict) else None
        source_px = (tscale.get("source") or {}).get("px") if isinstance(tscale.get("source"), dict) else None
        min_body = 18 if lang.startswith("en") else 20
        min_title = 42 if lang.startswith("en") else 44
        min_source = 14 if lang.startswith("en") else 13
        if isinstance(body_px, (int, float)) and body_px < min_body:
            p0.append({
                "code": "TYPOGRAPHY_BODY_TOO_SMALL",
                "message": f"type_scale.body.px={body_px} is below {lang} 1920x1080 floor ({min_body}px).",
            })
        if isinstance(title_px, (int, float)) and title_px < min_title:
            p0.append({
                "code": "TYPOGRAPHY_TITLE_TOO_SMALL",
                "message": f"type_scale.title.px={title_px} is below {lang} 1920x1080 floor ({min_title}px).",
            })
        if isinstance(source_px, (int, float)) and source_px < min_source:
            warnings.append({
                "code": "TYPOGRAPHY_SOURCE_SMALL",
                "message": f"type_scale.source.px={source_px} is below recommended {lang} floor ({min_source}px).",
            })

    # 6. HTML/CSS inspection: neon glows & generic shared background reuse
    if html_files:
        bg_counter: Counter[str] = Counter()
        for hf in html_files:
            if not hf.is_file():
                continue
            text = hf.read_text(encoding="utf-8", errors="ignore")
            for blur_s, rs, gs, bs in NEON_SHADOW_RE.findall(text):
                blur = int(blur_s)
                _, sat, lit = rgb_to_hsl(int(rs), int(gs), int(bs))
                if blur >= 12 and sat >= 45.0 and lit >= 35.0:
                    p0.append({
                        "code": "AI_NEON_GLOW",
                        "message": f"{hf.name}: glowing chromatic box-shadow (blur={blur}px, S={sat}%) creates cheap AI neon look.",
                    })
                    break
            urls_in_file: list[str] = []
            urls_in_file.extend(BG_URL_RE.findall(text))
            non_logo_imgs = 0
            for tag in IMG_TAG_RE.findall(text):
                is_logo = bool(DATA_LOGO_RE.search(tag)) or bool(
                    re.search(r"""class\s*=\s*['"][^'"]*\b(?:logo-hdr|c-logo|cl-logo|q-logo|page-logo)\b""", tag, re.IGNORECASE)
                )
                if not is_logo:
                    non_logo_imgs += 1
                if CLASS_BG_RE.search(tag):
                    sm = SRC_ATTR_RE.search(tag)
                    if sm:
                        urls_in_file.append(sm.group(1))

            # Guardrail: No Text-Only Slide Regression (every content slide needs real imagery or structured SVG visual carrier)
            svgs = SVG_TAG_RE.findall(text)
            has_rich_svg = any(
                len(re.findall(r"<(?:rect|circle|path|polygon|polyline|line|ellipse)\b", s, re.IGNORECASE)) >= 3
                for s in svgs
            )
            has_bg_img = any(
                u.strip().split("?")[0].lower().endswith((".png", ".jpg", ".jpeg", ".webp"))
                for u in urls_in_file
            )
            visible_text = HTML_TAG_RE.sub(" ", STYLE_SCRIPT_RE.sub(" ", text))
            en_words = len(re.findall(r"[A-Za-z0-9¥$€%]+", visible_text))
            cjk_chars = len(re.findall(r"[\u4e00-\u9fff]", visible_text))
            word_load = en_words + cjk_chars

            if has_bg_img and non_logo_imgs >= 2:
                # Check if a boxed product/photo cutout is pasted over a full-bleed hero backdrop
                if re.search(r"jar-frame|product-box|prod-card|cutout", text, re.IGNORECASE):
                    warnings.append({
                        "code": "PASTED_PRODUCT_ON_HERO_BG",
                        "message": (
                            f"{hf.name}: appears to paste a boxed product photo over a generated hero backdrop. "
                            "Rule: strong visual slides must pass the original product asset as a reference_image into Image2 so product, light, perspective, contact shadows, and reflections fuse natively."
                        ),
                    })

            if non_logo_imgs == 0 and not has_bg_img and not has_rich_svg and word_load >= 40:
                p0.append({
                    "code": "TEXT_ONLY_SLIDE_REGRESSION",
                    "message": (
                        f"{hf.name}: pure text-only slide ({word_load} words/chars, 0 content images, 0 structured SVG diagrams). "
                        "Guardrail violation: preserve source visual logic with imagery, platform icons, or structured SVG diagrams—never degrade into pure text."
                    ),
                })
            elif word_load > 185:
                warnings.append({
                    "code": "HIGH_READING_LOAD",
                    "message": (
                        f"{hf.name}: heavy on-screen text load ({word_load} words/chars). "
                        "Trim prose to scannable anchors and demote details to speaker notes so reading pressure stays lower than the source deck."
                    ),
                })

            for u in urls_in_file:
                clean_u = u.strip().split("?")[0]
                if clean_u.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                    bg_counter[Path(clean_u).name] += 1

        for fname, cnt in bg_counter.items():
            if cnt > 2:
                warnings.append({
                    "code": "SHARED_GENERIC_BACKGROUND",
                    "message": (
                        f"Background image '{fname}' is reused {cnt} times across slide(s). "
                        "Aligned with qifei-proposal-v2, each content slide should carry its own tailored visual carrier rather than recycling one generic mood backdrop."
                    ),
                })

    return {
        "passed": len(p0) == 0,
        "p0_count": len(p0),
        "warning_count": len(warnings),
        "p0": p0,
        "warnings": warnings,
    }


def main() -> int:
    for stream in (sys.stdout, sys.stderr):  # Windows 旧控制台打印中文不报错
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, help="Proposal project directory")
    parser.add_argument(
        "--tokens",
        default="deck/design-tokens.json",
        help="Path to design-tokens.json (project-relative or absolute)",
    )
    parser.add_argument(
        "--html-glob",
        default="deck/slides/*.html",
        help="Optional glob under project for slide HTML files to inspect",
    )
    parser.add_argument("--json", action="store_true", help="Print JSON report")
    args = parser.parse_args()

    project = Path(args.project).expanduser().resolve()
    tokens_path = Path(args.tokens)
    if not tokens_path.is_absolute():
        tokens_path = (project / tokens_path).resolve()
    if not tokens_path.is_file():
        print(f"ERROR: design tokens not found: {tokens_path}", file=sys.stderr)
        return 1

    tokens = json.loads(tokens_path.read_text(encoding="utf-8"))
    html_files = sorted(project.glob(args.html_glob)) if args.html_glob else []
    report = audit_tokens(tokens, html_files)

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        status = "PASS" if report["passed"] else "FAIL"
        print(f"Palette & Taste Audit {status}: P0={report['p0_count']}, warnings={report['warning_count']}")
        for item in report["p0"]:
            print(f"  [P0:{item['code']}] {item['message']}")
        for item in report["warnings"]:
            print(f"  [WARN:{item['code']}] {item['message']}")

    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
