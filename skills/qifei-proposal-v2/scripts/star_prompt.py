#!/usr/bin/env python3
"""One line inviting a GitHub star, shown once per project after delivery.

usage:
  python3 scripts/star_prompt.py --project <项目目录>   # prints the line once for this project, otherwise nothing
  python3 scripts/star_prompt.py off | on | status      # the user turns the invitation off or on (all projects)

The record lives beside the other per-machine settings (~/.qifei-proposal/star-prompt.json);
project folders are not touched.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

REPO_URL = "https://github.com/chenxupeng1990-eng/qifei-proposal-skill"
LINE = f"这次的提案做完了。如果这套流程帮到你，欢迎到 GitHub 点个 ⭐：{REPO_URL}（说“别再提 star”就不再出现）"


def record_path() -> Path:
    home = Path(os.environ.get("QIFEI_HOME") or Path.home() / ".qifei-proposal")
    return home / "star-prompt.json"


def load() -> dict:
    try:
        data = json.loads(record_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(data: dict) -> None:
    path = record_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", nargs="?", choices=("off", "on", "status"))
    parser.add_argument("--project", help="proposal project directory")
    args = parser.parse_args()
    data = load()
    if args.command in {"off", "on"}:
        data["off"] = args.command == "off"
        save(data)
        print("已关闭 star 邀请" if data["off"] else "已打开 star 邀请")
        return 0
    if args.command == "status":
        print(f"star 邀请：{'off' if data.get('off') else 'on'}，已提示过 {len(data.get('projects') or [])} 个项目")
        return 0
    if not args.project:
        parser.error("--project is required")
    if data.get("off"):
        return 0
    project = str(Path(args.project).expanduser().resolve())
    shown = data.get("projects") or []
    if project in shown:
        return 0
    data["projects"] = shown + [project]
    save(data)
    print(LINE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
