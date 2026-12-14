#!/usr/bin/env python3
"""Scene font sets: pick one per deck, embed only the characters the pages use.

usage:
  python3 scripts/font_sets.py list
  python3 scripts/font_sets.py fetch [<set> ...]          # 取字体到本机缓存（已安装的不下载）
  python3 scripts/font_sets.py status [<set> ...]         # 每款字体在本机找没找到
  python3 scripts/font_sets.py apply <项目目录> <set>      # 写进 deck/design-tokens.json
  python3 scripts/font_sets.py embed <项目目录> [页面.html ...]  # 子集化，生成 deck/fonts/
  python3 scripts/font_sets.py pack <项目目录>              # PPTX 收件人要装的字体与许可，exports/fonts/

The sets live in assets/font-sets/font-sets.json. Font files never go into the repository: fetch keeps
them in a per-user cache (QIFEI_FONT_DIR overrides it), embed writes woff2 subsets of the characters the
deck HTML actually contains plus deck/fonts/fonts.css, and build_components.py links that file.
embed and pack need fontTools and brotli (pip install fonttools brotli).
"""
from __future__ import annotations

import argparse
import html
import io
import json
import os
import re
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
MANIFEST = SKILL_ROOT / "assets" / "font-sets" / "font-sets.json"
FONTS_DIR = "deck/fonts"
FONTS_CSS = "deck/fonts/fonts.css"
SKIP_DIRS = {"review-editor", "fonts", "editable-html", "node_modules"}
# always kept so edits on site (a new number, a quote mark) still render in the set's fonts
BASE_CHARS = "".join(chr(c) for c in range(0x20, 0x7F)) + "，。、；：？！“”‘’（）《》【】「」—…·％￥×－～　"
GENERIC = {"display": "serif", "body": "serif", "latin": "serif", "numeric": "serif", "mono": "monospace"}
SANS_FONTS = {"harmonyos-sans-sc", "inter-tight", "unbounded", "smiley-sans"}


def load_manifest(path: Path = MANIFEST) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def cache_dir() -> Path:
    if os.environ.get("QIFEI_FONT_DIR"):
        return Path(os.environ["QIFEI_FONT_DIR"]).expanduser()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "qifei-proposal" / "fonts"
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "qifei-proposal" / "fonts"
    return Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "qifei-proposal" / "fonts"


def system_font_dirs() -> list[Path]:
    home = Path.home()
    dirs = [home / "Library" / "Fonts", Path("/Library/Fonts"), Path("/System/Library/Fonts"),
            home / ".local" / "share" / "fonts", home / ".fonts", Path("/usr/share/fonts"), Path("/usr/local/share/fonts")]
    if os.name == "nt":
        windir = Path(os.environ.get("WINDIR", "C:/Windows"))
        dirs = [windir / "Fonts", Path(os.environ.get("LOCALAPPDATA", home)) / "Microsoft" / "Windows" / "Fonts"]
    return [d for d in dirs if d.is_dir()]


class Finder:
    """Looks a font file up by name in the cache, then in the system font folders (indexed once)."""

    def __init__(self, extra: list[Path] | None = None) -> None:
        self.roots = [cache_dir(), *(extra or []), *system_font_dirs()]
        self._index: dict[str, Path] | None = None

    def index(self) -> dict[str, Path]:
        if self._index is None:
            self._index = {}
            for root in self.roots:
                if not root.is_dir():
                    continue
                for path in root.rglob("*"):
                    if path.suffix.lower() in {".ttf", ".otf", ".ttc"}:
                        self._index.setdefault(path.name.lower(), path)
        return self._index

    def find(self, *names: str) -> Path | None:
        for name in names:
            hit = self.index().get(name.lower())
            if hit:
                return hit
        return None


def weight_range(text: str) -> tuple[int, int]:
    parts = [int(p) for p in str(text).split()]
    return parts[0], parts[-1]


def wanted(entry_weight: str, weights: list[int] | None) -> bool:
    if not weights:
        return True
    low, high = weight_range(entry_weight)
    return any(low <= w <= high for w in weights)


def sources(manifest: dict, font_id: str, weights: list[int] | None, finder: Finder) -> list[dict]:
    """The files that serve this font at these weights: [{weight, style, path|None, entry}]."""
    font = manifest["fonts"][font_id]
    out: list[dict] = []
    for entry in font["files"]:
        if not wanted(entry["weight"], weights):
            continue
        path = finder.find(entry["file"], *entry.get("local", []))
        if path is None and font.get("local_static") and " " in entry["weight"]:
            statics = []
            for weight, names in font["local_static"].items():
                if weights and int(weight) not in weights:
                    continue
                hit = finder.find(*names)
                if hit:
                    statics.append({"weight": weight, "style": entry["style"], "path": hit, "entry": entry})
            if statics and (not weights or len(statics) == len(weights)):
                out.extend(statics)
                continue
        out.append({"weight": entry["weight"], "style": entry["style"], "path": path, "entry": entry})
    return out


def set_fonts(manifest: dict, set_id: str) -> list[tuple[str, list[int] | None]]:
    spec = manifest["sets"][set_id]
    seen: list[str] = []
    for font_id in spec["roles"].values():
        if font_id not in seen:
            seen.append(font_id)
    weights = spec.get("weights") or {}
    return [(fid, weights.get(fid)) for fid in seen]


def stack(manifest: dict, font_id: str, role: str, cjk_fallback: str | None = None) -> str:
    font = manifest["fonts"][font_id]
    names = [font["family"], *font.get("aliases", [])]
    if cjk_fallback and cjk_fallback != font_id:
        # Latin-only fonts: Chinese in a label or a "12 个月" falls to the set's body face, not the system's
        fallback = manifest["fonts"][cjk_fallback]
        names += [fallback["family"], *fallback.get("aliases", [])]
    generic = "sans-serif" if font_id in SANS_FONTS and role != "mono" else GENERIC[role]
    return ", ".join(f'"{n}"' for n in names) + f", {generic}"


# ---------- commands ----------

def cmd_list(manifest: dict) -> int:
    for set_id, spec in manifest["sets"].items():
        roles = " / ".join(f"{role} {manifest['fonts'][fid]['family']}" for role, fid in spec["roles"].items())
        print(f"{set_id:10} {spec['name']}\n  适合：{spec['scene']}\n  不适合：{spec['avoid']}\n  {roles}\n")
    return 0


def download(url: str, dest: Path, zip_member: str | None = None) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "qifei-proposal-font-sets"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = resp.read()
    if zip_member:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            member = next(n for n in archive.namelist() if n.endswith("/" + zip_member) or n == zip_member)
            data = archive.read(member)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    tmp.write_bytes(data)
    tmp.replace(dest)


def cmd_fetch(manifest: dict, set_ids: list[str]) -> int:
    finder = Finder()
    cache = cache_dir()
    manual: list[str] = []
    for set_id in set_ids:
        for font_id, weights in set_fonts(manifest, set_id):
            font = manifest["fonts"][font_id]
            for src in sources(manifest, font_id, weights, finder):
                if src["path"]:
                    continue
                entry = src["entry"]
                if not entry.get("url"):
                    manual.append(f"{font['family']}：{font.get('manual', '没有下载地址，请手动安装')}")
                    continue
                dest = cache / entry["file"]
                print(f"下载 {font['family']} {entry['file']} …", flush=True)
                download(entry["url"], dest, entry.get("zip_member"))
                finder.index()[dest.name.lower()] = dest
            license_file = cache / f"{font_id}-LICENSE.txt"
            if font.get("redistribute") and font.get("license_url") and not license_file.is_file():
                try:
                    download(font["license_url"], license_file)
                except OSError as error:  # the font itself is what matters; say so and go on
                    print(f"WARN: {font['family']} 的许可文本没取到（{error}）")
    for line in dict.fromkeys(manual):
        print("需要手动：" + line)
    print(f"缓存：{cache}")
    return 1 if manual else 0


def cmd_status(manifest: dict, set_ids: list[str]) -> int:
    finder = Finder()
    missing = 0
    for set_id in set_ids:
        print(f"{set_id} {manifest['sets'][set_id]['name']}")
        for font_id, weights in set_fonts(manifest, set_id):
            for src in sources(manifest, font_id, weights, finder):
                state = str(src["path"]) if src["path"] else "缺"
                missing += src["path"] is None
                print(f"  {manifest['fonts'][font_id]['family']} {src['weight']} {src['style']}: {state}")
    return 1 if missing else 0


def cmd_apply(manifest: dict, project: Path, set_id: str) -> int:
    path = project / "deck" / "design-tokens.json"
    tokens = json.loads(path.read_text(encoding="utf-8"))
    spec = manifest["sets"][set_id]
    tokens["font_set"] = set_id
    body = spec["roles"]["body"]
    tokens["fonts"] = {role: stack(manifest, fid, role, body if role in {"latin", "numeric", "mono"} else None)
                       for role, fid in spec["roles"].items()}
    path.write_text(json.dumps(tokens, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"字体套 {spec['name']} 已写入 {path.relative_to(project)}")
    print(f"排版规则：{spec['rules']}")
    print("下一步：build_components.py 重新编译；页面定稿后运行 font_sets.py embed。")
    return 0


def page_text(markup: str) -> str:
    markup = re.sub(r"<(script|style|template)\b.*?</\1>", " ", markup, flags=re.S | re.I)
    markup = re.sub(r"<!--.*?-->", " ", markup, flags=re.S)
    return html.unescape(re.sub(r"<[^>]+>", " ", markup))


def deck_pages(project: Path) -> list[Path]:
    deck = project / "deck"
    return sorted(p for p in deck.rglob("*.html") if not (SKIP_DIRS & set(p.relative_to(deck).parts[:-1])))


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def cmd_embed(manifest: dict, project: Path, pages: list[Path]) -> int:
    try:
        from fontTools import subset
        from fontTools.ttLib import TTFont
        import brotli  # noqa: F401  (woff2)
    except ImportError:
        print("FAIL: 需要 fontTools 和 brotli：pip install fonttools brotli")
        return 2
    import logging
    logging.getLogger("fontTools").setLevel(logging.ERROR)  # "meta NOT subset" and the like are noise here
    tokens = json.loads((project / "deck" / "design-tokens.json").read_text(encoding="utf-8"))
    set_id = tokens.get("font_set")
    if set_id not in manifest["sets"]:
        print("FAIL: design-tokens.json 没有 font_set，先运行 font_sets.py apply")
        return 1
    pages = pages or deck_pages(project)
    if not pages:
        print("FAIL: deck/ 下没有找到页面 HTML")
        return 1
    chars = set(BASE_CHARS)
    for page in pages:
        chars |= set(page_text(page.read_text(encoding="utf-8", errors="replace")))
    chars = {c for c in chars if c.isprintable() or c == "\u3000"}
    out_dir = project / FONTS_DIR
    if out_dir.is_dir():
        for old in out_dir.glob("*.woff2"):
            old.unlink()
    out_dir.mkdir(parents=True, exist_ok=True)

    spec = manifest["sets"][set_id]
    finder = Finder()
    faces: list[str] = []
    files: list[dict] = []
    pptx_faces: dict[str, dict[str, dict[str, str]]] = {}
    failed = False
    for font_id, weights in set_fonts(manifest, set_id):
        font = manifest["fonts"][font_id]
        for src in sources(manifest, font_id, weights, finder):
            if not src["path"]:
                print(f"FAIL: 本机没有 {font['family']} {src['weight']}，先运行 font_sets.py fetch {set_id}")
                failed = True
                continue
            name = f"{slug(font['family'])}-{src['weight'].replace(' ', '-')}{'-italic' if src['style'] == 'italic' else ''}.woff2"
            options = subset.Options()
            options.flavor = "woff2"
            options.layout_features = ["*"]
            options.name_IDs = ["*"]
            options.name_languages = ["*"]
            options.notdef_outline = True
            options.hinting = False
            options.font_number = 0
            ttf = subset.load_font(str(src["path"]), options)
            # the family name PowerPoint and WPS know this file by (legacy name ID 1, e.g. "HarmonyOS Sans SC Medium")
            legacy = ttf["name"].getDebugName(1) or font["family"]
            for weight in range(*(lambda lo, hi: (lo, hi + 1))(*weight_range(src["weight"]))):
                if weight % 100 == 0:
                    pptx_faces.setdefault(font["family"], {}).setdefault(src["style"], {})[str(weight)] = legacy
            cmap = ttf.getBestCmap() or {}
            covered = [c for c in chars if ord(c) in cmap]
            subsetter = subset.Subsetter(options)
            subsetter.populate(unicodes=[ord(c) for c in covered])
            subsetter.subset(ttf)
            subset.save_font(ttf, str(out_dir / name), options)
            ttf.close()
            size = (out_dir / name).stat().st_size
            files.append({"font": font_id, "weight": src["weight"], "style": src["style"], "file": name, "bytes": size, "glyph_chars": len(covered)})
            faces.append("@font-face {\n"
                         f"  font-family: \"{font['family']}\";\n"
                         f"  src: url(\"{name}\") format(\"woff2\");\n"
                         f"  font-weight: {src['weight']};\n  font-style: {src['style']};\n  font-display: block;\n}}")
            print(f"{name}: {len(covered)} 个字符，{size / 1024:.0f} KB")
    if failed:
        return 1
    # characters the display/body Chinese fonts lack fall back to the next font in the stack: say which
    cjk = sorted(c for c in chars if "\u3400" <= c <= "\u9fff")
    gaps: dict[str, str] = {}
    for role in ("display", "body"):
        font_id = spec["roles"].get(role)
        src = next((s for s in sources(manifest, font_id, (spec.get("weights") or {}).get(font_id), finder) if s["path"]), None)
        if not src:
            continue
        with TTFont(str(src["path"]), fontNumber=0, lazy=True) as ttf:
            cmap = ttf.getBestCmap() or {}
        lack = "".join(c for c in cjk if ord(c) not in cmap)
        if lack:
            gaps[role] = lack
            print(f"WARN: {manifest['fonts'][font_id]['family']}（{role}）缺 {len(lack)} 个字，会用后备字体显示：{lack[:40]}")
    css = "/* Generated by font_sets.py embed. Do not edit by hand. */\n" + "\n".join(faces) + "\n"
    (project / FONTS_CSS).write_text(css, encoding="utf-8")
    total = sum(f["bytes"] for f in files)
    (out_dir / "fonts.json").write_text(json.dumps({"font_set": set_id, "pages": [str(p.relative_to(project)).replace(os.sep, "/") for p in pages],
                                                    "chars": len(chars), "files": files, "missing": gaps, "bytes": total,
                                                    "pptx_faces": pptx_faces},
                                                   ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {FONTS_CSS}：{len(files)} 个文件，共 {total / 1024 / 1024:.2f} MB，覆盖 {len(chars)} 个字符")
    # pages load fonts through deck/components.css, so recompile it with the new faces
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import build_components
    try:
        (project / build_components.OUT).write_text(build_components.build(tokens, css), encoding="utf-8")
        print(f"Wrote {build_components.OUT}（含字体）")
    except (ValueError, KeyError, TypeError) as error:
        print(f"WARN: components.css 没有重编（{error}）；页面需自己链接 {FONTS_CSS}")
    if total > 12 * 1024 * 1024:
        print("WARN: 字体超过 12MB，检查是不是选了太多字重")
    return 0


def cmd_pack(manifest: dict, project: Path) -> int:
    tokens = json.loads((project / "deck" / "design-tokens.json").read_text(encoding="utf-8"))
    set_id = tokens.get("font_set")
    if set_id not in manifest["sets"]:
        print("FAIL: design-tokens.json 没有 font_set")
        return 1
    out = project / "exports" / "fonts"
    out.mkdir(parents=True, exist_ok=True)
    finder = Finder()
    lines = [f"这份 PPTX 用的字体套：{manifest['sets'][set_id]['name']}",
             "打开 PPTX 前先装好下面的字体（双击字体文件 → 安装），否则会被换成系统字体，换行可能变化。", ""]
    missing = False
    for font_id, weights in set_fonts(manifest, set_id):
        font = manifest["fonts"][font_id]
        if not font.get("redistribute"):
            lines.append(f"- {font['family']}：请到 {font['license_url']} 下载安装（{font['license']}）")
            continue
        for src in sources(manifest, font_id, weights, finder):
            if not src["path"]:
                print(f"FAIL: 本机没有 {font['family']} {src['weight']}，先运行 fetch")
                missing = True
                continue
            shutil.copy2(src["path"], out / src["path"].name)
            lines.append(f"- {font['family']}：{src['path'].name}（{font['license']}，{font['author']}）")
        license_file = cache_dir() / f"{font_id}-LICENSE.txt"
        if license_file.is_file():
            shutil.copy2(license_file, out / license_file.name)
    (out / "README.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {out.relative_to(project)}")
    return 1 if missing else 0


def main() -> int:
    # Windows 旧控制台（cp1252 等）打印中文不报错
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list")
    for name in ("fetch", "status"):
        sub.add_parser(name).add_argument("sets", nargs="*")
    p = sub.add_parser("apply"); p.add_argument("project"); p.add_argument("set")
    p = sub.add_parser("embed"); p.add_argument("project"); p.add_argument("pages", nargs="*")
    p = sub.add_parser("pack"); p.add_argument("project")
    args = parser.parse_args()
    manifest = load_manifest()
    if args.command == "list":
        return cmd_list(manifest)
    if args.command in {"fetch", "status"}:
        unknown = [s for s in args.sets if s not in manifest["sets"]]
        if unknown:
            print(f"FAIL: 没有这个字体套：{', '.join(unknown)}（可选 {', '.join(manifest['sets'])}）")
            return 2
        chosen = args.sets or list(manifest["sets"])
        return cmd_fetch(manifest, chosen) if args.command == "fetch" else cmd_status(manifest, chosen)
    project = Path(args.project).expanduser().resolve()
    if args.command == "apply":
        if args.set not in manifest["sets"]:
            print(f"FAIL: 没有这个字体套：{args.set}（可选 {', '.join(manifest['sets'])}）")
            return 2
        return cmd_apply(manifest, project, args.set)
    if args.command == "embed":
        return cmd_embed(manifest, project, [Path(p).expanduser().resolve() for p in args.pages])
    return cmd_pack(manifest, project)


if __name__ == "__main__":
    sys.exit(main())
