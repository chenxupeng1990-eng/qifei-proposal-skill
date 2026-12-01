#!/usr/bin/env python3
"""Enforce proposal terminology guards and single-source / mirrored bilingual parity.

Capabilities:
  1. Term guard (--term-guard term-guard.json):
     - forbidden regex rules with replacement hints and allow_paths
     - required phrases with minimum occurrence counts
     - numeric_anchors pinned to specific slide_id/slide_key or whole deck
  2. Bilingual parity (--bilingual-check / --en-project <dir>):
     - Single-source bilingual deck-spec.json validation (title_en / notes_en, zero stray CJK)
     - Mirrored EN project validation (slide count, slide_id/slide_key order, zero stray CJK in visible text)
     - Optional --emit-presenter-manifest <out.json> compiled directly from a single-source bilingual deck-spec.json
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path


CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
SCRIPT_STYLE_RE = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
TAG_RE = re.compile(r"<[^>]+>")
NUM_TOKEN_RE = re.compile(r"(?:[+\-−]?\d+(?:\.\d+)?%|\b\d{4}\b|\b\d+(?:\.\d+)?[xX×]\b)")


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def strip_html_visible(raw: str) -> str:
    cleaned = SCRIPT_STYLE_RE.sub(" ", raw)
    cleaned = TAG_RE.sub(" ", cleaned)
    return html.unescape(cleaned)


def collect_scan_files(project: Path, extra_scans: list[str]) -> list[Path]:
    candidates: list[Path] = []
    for rel in ("deck/deck-spec.json", "content/speaker-notes.md"):
        p = project / rel
        if p.is_file():
            candidates.append(p)
    for folder, pattern in (("deck/chapters", "*.html"), ("content/chapters", "*.md")):
        d = project / folder
        if d.is_dir():
            candidates.extend(sorted(d.glob(pattern)))
    for raw in extra_scans:
        p = Path(raw)
        resolved = p.resolve() if p.is_absolute() else (project / p).resolve()
        if resolved.is_file():
            candidates.append(resolved)
        elif resolved.is_dir():
            candidates.extend(sorted(x for x in resolved.rglob("*") if x.is_file() and x.suffix.lower() in {".html", ".md", ".json"}))
    seen: set[Path] = set()
    unique: list[Path] = []
    for p in candidates:
        rp = p.resolve()
        if rp not in seen:
            seen.add(rp)
            unique.append(rp)
    return unique


def rel_posix(project: Path, target: Path) -> str:
    try:
        return target.resolve().relative_to(project.resolve()).as_posix()
    except ValueError:
        return target.as_posix()


def run_term_guard(project: Path, guard_path: Path, extra_scans: list[str]) -> dict:
    guard = json.loads(read_text(guard_path))
    files = collect_scan_files(project, extra_scans)
    file_texts: dict[str, str] = {}
    for f in files:
        raw = read_text(f)
        text = strip_html_visible(raw) if f.suffix.lower() == ".html" else raw
        file_texts[rel_posix(project, f)] = text

    violations: list[dict] = []

    # 1. Forbidden patterns
    for rule in guard.get("forbidden") or []:
        pattern = str(rule.get("pattern") or "")
        if not pattern:
            continue
        flags = 0 if rule.get("case_sensitive") else re.IGNORECASE
        regex = re.compile(pattern, flags)
        allow_paths = {str(p).replace("\\", "/") for p in (rule.get("allow_paths") or [])}
        replacement = str(rule.get("replacement") or "")
        reason = str(rule.get("reason") or "")
        for rel, text in file_texts.items():
            if rel in allow_paths:
                continue
            for lineno, line in enumerate(text.splitlines(), start=1):
                m = regex.search(line)
                if m:
                    violations.append({
                        "kind": "forbidden",
                        "file": rel,
                        "line": lineno,
                        "match": m.group(0),
                        "replacement": replacement,
                        "reason": reason,
                        "snippet": line.strip()[:100],
                    })

    # 2. Required patterns
    combined_text = "\n".join(file_texts.values())
    for rule in guard.get("required") or []:
        pattern = str(rule.get("pattern") or "")
        if not pattern:
            continue
        flags = 0 if rule.get("case_sensitive") else re.IGNORECASE
        min_count = int(rule.get("min_count", 1))
        found = len(re.findall(pattern, combined_text, flags))
        if found < min_count:
            violations.append({
                "kind": "required_missing",
                "pattern": pattern,
                "label": str(rule.get("label") or pattern),
                "expected_min": min_count,
                "actual": found,
            })

    # 3. Numeric anchors (slide-scoped or deck-wide)
    deck_path = project / "deck" / "deck-spec.json"
    slides_by_ref: dict[str, str] = {}
    if deck_path.is_file():
        deck = json.loads(read_text(deck_path))
        for slide in deck.get("slides") or []:
            if not isinstance(slide, dict):
                continue
            blob = json.dumps(slide, ensure_ascii=False)
            sid = str(slide.get("slide_id") or "").strip()
            skey = str(slide.get("slide_key") or "").strip()
            if sid:
                slides_by_ref[sid] = blob
            if skey:
                slides_by_ref[skey] = blob

    for anchor in guard.get("numeric_anchors") or []:
        value = str(anchor.get("value") or "").strip()
        if not value:
            continue
        candidates = [value] + [str(a).strip() for a in (anchor.get("aliases") or []) if str(a).strip()]
        target_slides = [str(s).strip() for s in (anchor.get("slides") or []) if str(s).strip()]
        label = str(anchor.get("label") or value)
        if target_slides:
            for ref in target_slides:
                scope_text = slides_by_ref.get(ref, "")
                if not any(tok in scope_text for tok in candidates):
                    violations.append({
                        "kind": "numeric_anchor_missing",
                        "slide": ref,
                        "value": value,
                        "aliases": candidates[1:],
                        "label": label,
                    })
        else:
            if not any(tok in combined_text for tok in candidates):
                violations.append({
                    "kind": "numeric_anchor_missing",
                    "slide": "*",
                    "value": value,
                    "aliases": candidates[1:],
                    "label": label,
                })

    return {
        "scanned_files": list(file_texts.keys()),
        "violations": violations,
        "passed": len(violations) == 0,
    }


def extract_cjk(text: str, allow_cjk: set[str]) -> list[str]:
    hits = []
    for m in CJK_RE.finditer(text):
        tok = m.group(0)
        if tok not in allow_cjk:
            hits.append(tok)
    return hits


def check_single_source_bilingual(
    project: Path,
    allow_cjk: set[str],
    strict_numbers: bool = False,
) -> dict:
    deck_path = project / "deck" / "deck-spec.json"
    if not deck_path.is_file():
        return {"passed": False, "errors": [f"Missing {deck_path}"], "warnings": []}
    deck = json.loads(read_text(deck_path))
    slides = [s for s in (deck.get("slides") or []) if isinstance(s, dict)]
    errors: list[str] = []
    warnings: list[str] = []
    seen_keys: set[str] = set()

    for idx, slide in enumerate(slides, start=1):
        sid = str(slide.get("slide_id") or f"slide-{idx}").strip()
        skey = str(slide.get("slide_key") or "").strip()
        if skey:
            if skey in seen_keys:
                errors.append(f"{sid}: duplicate slide_key {skey!r}")
            seen_keys.add(skey)

        title_zh = str(slide.get("title") or slide.get("title_zh") or "").strip()
        title_en = str(slide.get("title_en") or "").strip()
        if not title_en:
            errors.append(f"{sid}: missing non-empty title_en in single-source bilingual deck-spec.json")
        else:
            stray = extract_cjk(title_en, allow_cjk)
            if stray:
                errors.append(f"{sid}: title_en contains untranslated CJK: {', '.join(stray[:5])}")

        for en_field in ("subtitle_en", "notes_en", "body_en", "summary_en"):
            val = slide.get(en_field)
            if isinstance(val, str) and val.strip():
                stray = extract_cjk(val, allow_cjk)
                if stray:
                    errors.append(f"{sid}: {en_field} contains untranslated CJK: {', '.join(stray[:5])}")

        blocks_en = slide.get("blocks_en")
        if isinstance(blocks_en, list):
            blob = json.dumps(blocks_en, ensure_ascii=False)
            stray = extract_cjk(blob, allow_cjk)
            if stray:
                errors.append(f"{sid}: blocks_en contains untranslated CJK: {', '.join(stray[:5])}")

        notes_zh = str(slide.get("notes_zh") or slide.get("notes") or "").strip()
        notes_en = str(slide.get("notes_en") or "").strip()
        if notes_zh and not notes_en:
            errors.append(f"{sid}: has notes_zh but is missing notes_en")

        if title_zh and title_en:
            zh_nums = set(NUM_TOKEN_RE.findall(title_zh.replace("−", "-")))
            en_nums = set(NUM_TOKEN_RE.findall(title_en.replace("−", "-")))
            missing_nums = sorted(zh_nums - en_nums)
            if missing_nums:
                msg = f"{sid}: title numeric mismatch (zh has {missing_nums}, missing in title_en)"
                if strict_numbers:
                    errors.append(msg)
                else:
                    warnings.append(msg)

    return {"passed": len(errors) == 0, "slide_count": len(slides), "errors": errors, "warnings": warnings}


def check_mirrored_bilingual(zh_project: Path, en_project: Path, allow_cjk: set[str]) -> dict:
    errors: list[str] = []
    zh_deck_path = zh_project / "deck" / "deck-spec.json"
    en_deck_path = en_project / "deck" / "deck-spec.json"
    if not zh_deck_path.is_file():
        errors.append(f"Missing ZH deck-spec.json: {zh_deck_path}")
    if not en_deck_path.is_file():
        errors.append(f"Missing EN deck-spec.json: {en_deck_path}")
    if errors:
        return {"passed": False, "errors": errors}

    zh_slides = [s for s in (json.loads(read_text(zh_deck_path)).get("slides") or []) if isinstance(s, dict)]
    en_slides = [s for s in (json.loads(read_text(en_deck_path)).get("slides") or []) if isinstance(s, dict)]

    zh_ids = [str(s.get("slide_id") or "").strip() for s in zh_slides]
    en_ids = [str(s.get("slide_id") or "").strip() for s in en_slides]
    if len(zh_ids) != len(en_ids):
        errors.append(f"Slide count mismatch: ZH has {len(zh_ids)} slides, EN has {len(en_ids)} slides")
    if zh_ids != en_ids:
        errors.append(f"Slide ID order mismatch between ZH and EN deck-spec.json")

    zh_keys = [str(s.get("slide_key") or "").strip() for s in zh_slides]
    en_keys = [str(s.get("slide_key") or "").strip() for s in en_slides]
    if any(zh_keys) and zh_keys != en_keys:
        errors.append("Semantic slide_key sequence mismatch between ZH and EN deck-spec.json")

    # Scan EN visible HTML, deck-spec titles, and speaker-notes for stray CJK
    en_files = collect_scan_files(en_project, [])
    for f in en_files:
        raw = read_text(f)
        text = strip_html_visible(raw) if f.suffix.lower() == ".html" else raw
        stray = extract_cjk(text, allow_cjk)
        if stray:
            sample = ", ".join(dict.fromkeys(stray[:5]))
            errors.append(f"EN file {rel_posix(en_project, f)} contains untranslated CJK: {sample}")

    return {"passed": len(errors) == 0, "zh_slides": len(zh_ids), "en_slides": len(en_ids), "errors": errors}


def emit_presenter_manifest(project: Path, out_path: Path) -> int:
    deck_path = project / "deck" / "deck-spec.json"
    if not deck_path.is_file():
        print(f"ERROR: missing {deck_path}", file=sys.stderr)
        return 1
    deck = json.loads(read_text(deck_path))
    slides = [s for s in (deck.get("slides") or []) if isinstance(s, dict)]
    compiled = []
    for idx, s in enumerate(slides, start=1):
        sid = str(s.get("slide_id") or f"P{idx:02d}").strip()
        skey = str(s.get("slide_key") or sid).strip()
        compiled.append({
            "index": idx,
            "slide_id": sid,
            "slide_key": skey,
            "chapter_id": str(s.get("chapter_id") or "").strip(),
            "title_zh": str(s.get("title") or s.get("title_zh") or "").strip(),
            "title_en": str(s.get("title_en") or "").strip(),
            "notes_zh": str(s.get("notes_zh") or s.get("notes") or "").strip(),
            "notes_en": str(s.get("notes_en") or "").strip(),
        })
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps({"slide_count": len(compiled), "slides": compiled}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Emitted bilingual presenter manifest: {out_path} ({len(compiled)} slides)")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, help="Primary proposal project directory")
    parser.add_argument("--term-guard", help="Path to term-guard.json ruleset")
    parser.add_argument("--scan", action="append", default=[], help="Additional file or directory to scan")
    parser.add_argument("--bilingual-check", action="store_true", help="Validate single-source bilingual deck-spec.json")
    parser.add_argument("--en-project", help="Validate mirrored English project directory against primary project")
    parser.add_argument("--allow-cjk", default="", help="Comma-separated CJK tokens allowed inside EN text")
    parser.add_argument("--strict-numbers", action="store_true", help="Treat ZH/EN numeric mismatches as errors")
    parser.add_argument("--emit-presenter-manifest", help="Compile bilingual presenter manifest JSON from deck-spec.json")
    parser.add_argument("--json", action="store_true", help="Print JSON report to stdout")
    return parser.parse_args()


def main() -> int:
    # Windows 旧控制台（cp1252 等）打印中文不报错
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = parse_args()
    project = Path(args.project).expanduser().resolve()
    allow_cjk = {tok.strip() for tok in args.allow_cjk.split(",") if tok.strip()}

    if not args.term_guard and not args.bilingual_check and not args.en_project and not args.emit_presenter_manifest:
        print("Specify at least one action: --term-guard, --bilingual-check, --en-project, or --emit-presenter-manifest", file=sys.stderr)
        return 2

    if args.emit_presenter_manifest:
        out_p = Path(args.emit_presenter_manifest)
        if not out_p.is_absolute():
            out_p = (project / out_p).resolve()
        rc = emit_presenter_manifest(project, out_p)
        if rc != 0:
            return rc

    report: dict = {"passed": True}
    if args.term_guard:
        tg_path = Path(args.term_guard)
        if not tg_path.is_absolute():
            tg_path = (project / tg_path).resolve()
        if not tg_path.is_file():
            print(f"ERROR: term-guard file not found: {tg_path}", file=sys.stderr)
            return 1
        tg_result = run_term_guard(project, tg_path, args.scan)
        report["term_guard"] = tg_result
        if not tg_result["passed"]:
            report["passed"] = False

    if args.bilingual_check:
        bi_result = check_single_source_bilingual(project, allow_cjk, strict_numbers=args.strict_numbers)
        report["single_source_bilingual"] = bi_result
        if not bi_result["passed"]:
            report["passed"] = False

    if args.en_project:
        en_proj = Path(args.en_project).expanduser().resolve()
        mirror_result = check_mirrored_bilingual(project, en_proj, allow_cjk)
        report["mirrored_bilingual"] = mirror_result
        if not mirror_result["passed"]:
            report["passed"] = False

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        if "term_guard" in report:
            tg = report["term_guard"]
            print(f"Term guard: {'PASS' if tg['passed'] else 'FAIL'} ({len(tg['violations'])} violation(s), {len(tg['scanned_files'])} file(s))")
            for v in tg["violations"]:
                if v["kind"] == "forbidden":
                    hint = f" → replace with '{v['replacement']}'" if v.get("replacement") else ""
                    print(f"  - [FORBIDDEN] {v['file']}:{v['line']} matched '{v['match']}'{hint}")
                elif v["kind"] == "required_missing":
                    print(f"  - [REQUIRED] '{v['label']}' expected >= {v['expected_min']}, found {v['actual']}")
                elif v["kind"] == "numeric_anchor_missing":
                    print(f"  - [ANCHOR] slide {v['slide']} missing '{v['value']}' ({v['label']})")
        if "single_source_bilingual" in report:
            bi = report["single_source_bilingual"]
            print(f"Single-source bilingual: {'PASS' if bi['passed'] else 'FAIL'} ({len(bi['errors'])} error(s), {len(bi['warnings'])} warning(s))")
            for e in bi["errors"]:
                print(f"  - [ERROR] {e}")
            for w in bi["warnings"]:
                print(f"  - [WARN] {w}")
        if "mirrored_bilingual" in report:
            mr = report["mirrored_bilingual"]
            print(f"Mirrored bilingual: {'PASS' if mr['passed'] else 'FAIL'} ({len(mr['errors'])} error(s))")
            for e in mr["errors"]:
                print(f"  - [ERROR] {e}")

    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
