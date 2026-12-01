#!/usr/bin/env python3
"""Close out an offline HTML presenter deck as a first-class deliverable path.

Verifies the exported presenter HTML, synchronizes final slide_count and order_hash
from deck/deck-spec.json, verifies speaker notes and optional layout/term-guard reports,
and records Owner-authorized closeout without fabricating approvals.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import subprocess
import sys
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parent


def final_order_hash(slide_ids: list[str]) -> str:
    return hashlib.sha256("\n".join(slide_ids).encode("utf-8")).hexdigest()


def project_relative(project: Path, raw: str) -> tuple[Path, str]:
    p = Path(raw)
    resolved = p.resolve() if p.is_absolute() else (project / p).resolve()
    try:
        rel = resolved.relative_to(project.resolve()).as_posix()
    except ValueError as exc:
        raise ValueError(f"Path must stay inside project directory: {raw}") from exc
    return resolved, rel


def check_layout_report(layout_path: Path) -> list[str]:
    if not layout_path.is_file():
        return [f"Layout report not found: {layout_path}"]
    data = json.loads(layout_path.read_text(encoding="utf-8"))
    pages = data.get("pages") if isinstance(data.get("pages"), dict) else {}
    errors: list[str] = []
    for sid, entry in pages.items():
        if not isinstance(entry, dict):
            continue
        p0_list = entry.get("p0") if isinstance(entry.get("p0"), list) else (entry.get("problems") or [])
        for issue in p0_list:
            errors.append(f"layout P0 [{sid}]: {issue}")
    return errors


def check_term_guard(project: Path, term_guard_path: Path) -> list[str]:
    checker = SCRIPTS_DIR / "check_terms_and_bilingual.py"
    if not checker.is_file():
        return [f"Missing checker script: {checker}"]
    proc = subprocess.run(
        [sys.executable, str(checker), "--project", str(project), "--term-guard", str(term_guard_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode == 0:
        return []
    output = (proc.stdout + "\n" + proc.stderr).strip()
    return [f"term-guard failed: {line}" for line in output.splitlines() if line.strip()][:20]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, help="Proposal project directory")
    parser.add_argument("--html", help="Presenter HTML file path (relative to project or absolute, under exports/)")
    parser.add_argument("--notes", default="content/speaker-notes.md", help="Local speaker notes backup path")
    parser.add_argument("--anchors", help="Optional motion-anchors.json path (under exports/ or deck/)")
    parser.add_argument("--motion-plan", help="Optional motion-plan.json path (under deck/)")
    parser.add_argument("--max-static-run", type=int, help="Measured max consecutive static slides")
    parser.add_argument("--languages", default="zh", help="Comma-separated languages, e.g. zh or zh,en")
    parser.add_argument("--layout-report", help="Optional LAYOUT-CHECK.json path; blocks if any P0 issue exists")
    parser.add_argument("--term-guard", help="Optional term-guard.json path; blocks on terminology violations")
    parser.add_argument(
        "--deliverable-format",
        choices=("presenter_html", "both"),
        default="presenter_html",
        help="Target deliverable_format written to project-state.json",
    )
    parser.add_argument("--approved-by", help="Proposal Owner name authorizing final_assembly & speaker_notes")
    parser.add_argument("--record-id", help="Owner approval record ID (required when --approved-by is set)")
    parser.add_argument(
        "--advance-to-export",
        action="store_true",
        help="Advance project phase to 'export' when Owner approval is provided",
    )
    parser.add_argument("--dry-run", action="store_true", help="Validate without modifying project-state.json")
    return parser.parse_args()


def main() -> int:
    # Windows 旧控制台（cp1252 等）打印中文不报错
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = parse_args()
    project = Path(args.project).expanduser().resolve()
    state_path = project / "project-state.json"
    deck_path = project / "deck" / "deck-spec.json"
    if not state_path.is_file():
        print(f"ERROR: missing {state_path}", file=sys.stderr)
        return 1
    if not deck_path.is_file():
        print(f"ERROR: missing {deck_path}", file=sys.stderr)
        return 1

    state = json.loads(state_path.read_text(encoding="utf-8"))
    deck = json.loads(deck_path.read_text(encoding="utf-8"))
    slides = [s for s in (deck.get("slides") or []) if isinstance(s, dict)]
    slide_ids = [str(s.get("slide_id") or "").strip() for s in slides if str(s.get("slide_id") or "").strip()]
    if not slide_ids:
        print("ERROR: deck/deck-spec.json has no slides", file=sys.stderr)
        return 1
    order_hash = final_order_hash(slide_ids)

    errors: list[str] = []
    presenter = dict(state.get("presenter_html") or {})
    html_raw = args.html or presenter.get("output_path")
    html_rel: str | None = None
    if not html_raw:
        errors.append("Missing --html (and presenter_html.output_path is empty)")
    else:
        try:
            html_path, html_rel = project_relative(project, str(html_raw))
            if not html_rel.startswith("exports/"):
                errors.append(f"Presenter HTML must live under exports/: {html_rel}")
            elif not html_path.is_file() or html_path.stat().st_size == 0:
                errors.append(f"Presenter HTML does not exist or is empty: {html_rel}")
            else:
                head = html_path.read_text(encoding="utf-8", errors="replace")[:4096]
                if "<html" not in head.lower() and "<!doctype html" not in head.lower():
                    errors.append(f"File does not look like an HTML presenter deck: {html_rel}")
        except ValueError as exc:
            errors.append(str(exc))

    notes_rel: str | None = None
    try:
        notes_path, notes_rel = project_relative(project, args.notes)
        if not notes_rel.startswith("content/"):
            errors.append(f"Speaker notes backup must live under content/: {notes_rel}")
        elif not notes_path.is_file() or not notes_path.read_text(encoding="utf-8").strip():
            errors.append(f"Speaker notes file does not exist or is empty: {notes_rel}")
    except ValueError as exc:
        errors.append(str(exc))

    if args.layout_report:
        layout_path = Path(args.layout_report)
        if not layout_path.is_absolute():
            layout_path = (project / layout_path).resolve()
        errors.extend(check_layout_report(layout_path))

    if args.term_guard:
        tg_path = Path(args.term_guard)
        if not tg_path.is_absolute():
            tg_path = (project / tg_path).resolve()
        errors.extend(check_term_guard(project, tg_path))

    if args.max_static_run is not None and args.max_static_run >= 20:
        errors.append(f"max_static_run ({args.max_static_run}) must be < 20")

    owner = str(state.get("proposal_owner") or "").strip()
    if args.approved_by:
        if args.approved_by.strip() != owner:
            errors.append(f"--approved-by ({args.approved_by!r}) must match proposal_owner ({owner!r})")
        if not (args.record_id and args.record_id.strip()):
            errors.append("--record-id is required when --approved-by is provided")
    elif args.advance_to_export:
        errors.append("--advance-to-export requires --approved-by <Owner> and --record-id <ID>")

    if errors:
        print("Presenter closeout blocked:")
        for err in errors:
            print(f"- {err}")
        return 1

    langs = [lang.strip() for lang in args.languages.split(",") if lang.strip() in {"zh", "en"}] or ["zh"]
    now = dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds")

    presenter.update({
        "enabled": True,
        "languages": langs,
        "notes_editable": bool(presenter.get("notes_editable", True)),
        "dual_screen": bool(presenter.get("dual_screen", True)),
        "motion_tier": str(presenter.get("motion_tier") or "enhanced"),
        "output_path": html_rel,
        "slide_count": len(slide_ids),
        "order_hash": order_hash,
    })
    if args.anchors:
        _, anchors_rel = project_relative(project, args.anchors)
        presenter["anchors_path"] = anchors_rel
    if args.motion_plan:
        _, mp_rel = project_relative(project, args.motion_plan)
        presenter["motion_plan_path"] = mp_rel
        if args.approved_by:
            presenter["motion_plan_approved"] = True
    if args.max_static_run is not None:
        presenter["max_static_run"] = args.max_static_run

    state["deliverable_format"] = args.deliverable_format
    state["presenter_html"] = presenter

    notes_state = dict(state.get("speaker_notes") or {})
    notes_state.update({
        "status": "verified",
        "final_slide_count": len(slide_ids),
        "final_order_hash": order_hash,
        "local_backup_path": notes_rel,
    })
    state["speaker_notes"] = notes_state

    if args.approved_by and args.record_id:
        approvals = dict(state.get("approvals") or {})
        record = {
            "approved": True,
            "by": args.approved_by.strip(),
            "at": now,
            "record_id": args.record_id.strip(),
        }
        approvals["speaker_notes"] = record
        approvals["final_assembly"] = record
        state["approvals"] = approvals
        presenter["closeout_at"] = now
        presenter["closeout_by"] = args.approved_by.strip()
        if args.advance_to_export:
            state["phase"] = "export"

    if args.dry_run:
        print(json.dumps({
            "dry_run": True,
            "deliverable_format": state["deliverable_format"],
            "slide_count": len(slide_ids),
            "order_hash": order_hash,
            "output_path": html_rel,
            "approved": bool(args.approved_by),
        }, ensure_ascii=False, indent=2))
        return 0

    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.approved_by:
        print(
            f"Presenter HTML closeout recorded: {html_rel} "
            f"({len(slide_ids)} slides, order_hash={order_hash[:12]}, phase={state['phase']})"
        )
    else:
        print(
            f"Presenter HTML metadata synced ({len(slide_ids)} slides, order_hash={order_hash[:12]}). "
            f"Pending Owner ({owner}) approval: re-run with --approved-by {owner!r} --record-id <ID> --advance-to-export"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
