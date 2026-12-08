#!/usr/bin/env python3
"""Editable delivery HTML: the approved deck as one file people can edit in the browser.

usage:
  python3 scripts/build_editable_deck.py build <项目目录> [--out exports/proposal-editable.html]
  python3 scripts/build_editable_deck.py diff  <项目目录> <改回来的HTML>

build: after final assembly approval, puts every page in final order into one self-contained HTML
(approved HTML pages stay text, pages approved as PNG go in as their PNG), adds the speaker notes and
the web-office editor (assets/web-office). Open it, double-click to edit, press the ▶ 放映 button at the top
right to present (S shows the notes, C opens the presenter window), Ctrl+S to save. A baseline of what was delivered goes to deck/editable-html/baseline.json.

diff: compares an edited copy that came back with that baseline and lists, page by page, the text,
speaker-note and layout changes, so they can be carried into the draft and the source HTML.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
import mimetypes
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_presenter_html import encode_image_data_uri  # noqa: E402

SKILL_ROOT = Path(__file__).resolve().parents[1]
EDITOR_JS = SKILL_ROOT / "assets" / "web-office" / "office.js"
BASELINE = "deck/editable-html/baseline.json"
DEFAULT_OUT = "exports/proposal-editable.html"
HOOK = "data-review-hook"
# fixed types, so the result does not depend on the Windows registry that mimetypes reads
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
        ".gif": "image/gif", ".svg": "image/svg+xml", ".avif": "image/avif", ".woff2": "font/woff2",
        ".woff": "font/woff", ".otf": "font/otf", ".ttf": "font/ttf", ".mp4": "video/mp4",
        ".webm": "video/webm", ".mov": "video/quicktime", ".mp3": "audio/mpeg", ".wav": "audio/wav"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
BLOCK = {"address", "article", "aside", "blockquote", "dd", "div", "dl", "dt", "figcaption", "figure", "footer",
         "h1", "h2", "h3", "h4", "h5", "h6", "header", "li", "main", "nav", "ol", "p", "pre", "section", "table",
         "tbody", "td", "tfoot", "th", "thead", "tr", "ul", "br"}
SKIP_TEXT = {"script", "style", "template", "noscript"}
HOISTED_AT = ("@font-face", "@keyframes", "@-webkit-keyframes", "@property", "@counter-style", "@page")
GROUP_AT = ("@media", "@supports", "@container", "@layer")
INHERITED = ("font", "color", "line-height", "letter-spacing", "word-spacing", "text-rendering",
             "-webkit-font-smoothing", "-moz-osx-font-smoothing", "font-feature-settings",
             "font-variant", "word-break", "overflow-wrap", "hyphens", "text-transform", "direction")
ROOTISH = re.compile(r"^\s*(?::root|html|body)(?:\s+(?::root|html|body))*(?=$|[\s>+~.#\[:])")

DECK_CSS = """
html,body{margin:0}
body{background:#1b1c1f}
.slide{position:relative;width:1920px;height:1080px;overflow:hidden;box-sizing:border-box;
  transform:scale(var(--oe-k,1))!important;transform-origin:0 0!important;
  margin:0 0 calc(32px + 1080px*(var(--oe-k,1) - 1)) calc((100% - 1920px*var(--oe-k,1))/2)!important}
.qf-image-page>img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:block}
"""

# A visible present button, so nobody has to rely on F5 (the browser's reload key). Built when the
# page opens and only when the editor is on (not with ?oe=off); never saved into the file.
PRESENT_UI = """<script>
(function addShowButtons(tries) {
  if (!(window.__oe && window.__oe.api)) {  // the editor finishes starting after this script runs
    if (tries < 100) setTimeout(function () { addShowButtons(tries + 1); }, 100);
    return;
  }
  if (document.querySelector('.qf-show')) return;
  var css = document.createElement('style');
  css.setAttribute('data-oe-gen', '');
  css.textContent = '.qf-show{position:fixed;top:14px;right:18px;z-index:2147482000;display:flex;gap:6px;font:500 13px/1 system-ui,-apple-system,"PingFang SC","Microsoft YaHei",sans-serif}' +
    '.qf-show button{border:0;border-radius:999px;padding:9px 14px;cursor:pointer;background:rgba(20,21,24,.86);color:#f4f1ea;box-shadow:0 2px 10px rgba(0,0,0,.28)}' +
    '.qf-show button.qf-main{background:#f4f1ea;color:#141518;font-weight:650}.qf-show button:hover{filter:brightness(1.08)}' +
    'html.oe-present .qf-show{display:none}@media print{.qf-show{display:none}}';
  var bar = document.createElement('div');
  bar.className = 'qf-show';
  bar.setAttribute('data-oe-gen', '');
  bar.innerHTML = '<button type="button" class="qf-main" data-from="start" title="从第一页开始放映（F5）">▶ 放映</button>' +
    '<button type="button" data-from="here" title="从屏幕中间这一页开始放映（Shift+F5）">从当前页</button>';
  bar.addEventListener('click', function (e) {
    var b = e.target.closest('button'); if (!b) return;
    b.blur();
    window.dispatchEvent(new KeyboardEvent('keydown', {key: 'F5', shiftKey: b.dataset.from === 'here', bubbles: true}));
  });
  document.head.appendChild(css);
  document.body.appendChild(bar);
})(0);
</script>"""


# ---------------------------------------------------------------- helpers

def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inside(project: Path, rel: str, what: str) -> Path:
    path = (project / rel).resolve()
    if project.resolve() not in path.parents:
        raise SystemExit(f"{what} 不在项目目录里：{rel}")
    return path


class Elements(HTMLParser):
    """Record each element's source span, so a page can be cut out of its HTML unchanged."""

    def __init__(self, text: str):
        super().__init__(convert_charrefs=True)
        self.text = text
        self.line_starts = [0]
        for m in re.finditer("\n", text):
            self.line_starts.append(m.end())
        self.stack: list[dict] = []
        self.found: list[dict] = []
        self.feed(text)
        self.close()

    def here(self) -> int:
        line, col = self.getpos()
        return self.line_starts[line - 1] + col

    def handle_starttag(self, tag, attrs):
        start = self.here()
        raw = self.get_starttag_text() or ""
        item = {"tag": tag, "attrs": dict(attrs), "start": start, "open_end": start + len(raw), "end": None}
        self.found.append(item)
        if tag not in VOID:
            self.stack.append(item)
        else:
            item["end"] = item["open_end"]

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if self.stack and self.stack[-1]["tag"] == tag and self.stack[-1]["end"] is None:
            item = self.stack.pop()
            item["end"] = item["open_end"]

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i]["tag"] == tag:
                end = self.text.find(">", self.here()) + 1
                for item in self.stack[i:]:
                    item["end"] = end
                del self.stack[i:]
                return


# ---------------------------------------------------------------- assets

class Inliner:
    def __init__(self):
        self.cache: dict[Path, str] = {}
        self.missing: list[str] = []

    def data_uri(self, path: Path) -> str:
        if path not in self.cache:
            ext = path.suffix.lower()
            uri = None
            if ext in (".png", ".jpg", ".jpeg", ".webp"):
                try:
                    uri = encode_image_data_uri(path)
                except Exception:  # an image the WebP encoder rejects goes in as it is
                    uri = None
            if uri:
                self.cache[path] = uri
            else:
                mime = MIME.get(ext) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
                self.cache[path] = f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")
        return self.cache[path]

    def resolve(self, ref: str, base: Path) -> str | None:
        ref = html.unescape(ref.strip())
        if not ref or re.match(r"^(data:|https?:|//|#|mailto:|javascript:)", ref, re.I):
            return None
        if ref.lower().startswith("file:"):
            from urllib.parse import urlparse
            from urllib.request import url2pathname
            target = Path(url2pathname(urlparse(ref).path))
        else:
            target = Path(ref.split("#")[0].split("?")[0].replace("\\", "/"))
            target = target if target.is_absolute() else base / target
        path = target.resolve()
        if not path.is_file():  # src="产品%20图.png" is the browser spelling of a file named "产品 图.png"
            from urllib.parse import unquote
            path = Path(unquote(str(target))).resolve()
        if not path.is_file():
            self.missing.append(ref)
            return None
        return self.data_uri(path)

    def css(self, css: str, base: Path) -> str:
        def rep(m):
            uri = self.resolve(m.group(2), base)
            return f"url(\"{uri}\")" if uri else m.group(0)
        return re.sub(r"url\(\s*(['\"]?)([^'\")]+)\1\s*\)", rep, css)

    def markup(self, text: str, base: Path) -> str:
        def attr(m):
            uri = self.resolve(m.group(3), base)
            return f'{m.group(1)}{m.group(2)}="{uri}"' if uri else m.group(0)
        text = re.sub(r'(\s)(src|poster)=\s*"([^"]*)"', attr, text)
        text = re.sub(r'(<image\b[^>]*?\s)((?:xlink:)?href)=\s*"([^"]*)"', attr, text)
        return re.sub(r'(\sstyle=")([^"]*)(")', lambda m: m.group(1) + self.css(m.group(2), base) + m.group(3), text)


# ---------------------------------------------------------------- css scoping

def split_css(css: str) -> list[tuple[str, str | None]]:
    """Top-level items: (prelude, body) for blocks, (statement, None) for @import-like statements."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    items, i, n = [], 0, len(css)
    while i < n:
        j, quote = i, None
        while j < n:
            c = css[j]
            if quote:
                quote = None if c == quote else quote
            elif c in "\"'":
                quote = c
            elif c in "{;":
                break
            j += 1
        prelude = css[i:j].strip()
        if j >= n:
            break
        if css[j] == ";":
            if prelude:
                items.append((prelude, None))
            i = j + 1
            continue
        depth, k, quote = 0, j, None
        while k < n:
            c = css[k]
            if quote:
                quote = None if c == quote else quote
            elif c in "\"'":
                quote = c
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    break
            k += 1
        items.append((prelude, css[j + 1:k]))
        i = k + 1
    return items


def inherited_only(body: str) -> str:
    keep = []
    for decl in re.split(r";(?![^(]*\))", body):
        name = decl.split(":", 1)[0].strip().lower()
        if name.startswith("--") or name.startswith(INHERITED):
            keep.append(decl.strip())
    return ";".join(d for d in keep if d)


def scope_rules(items, hoisted: list[str]) -> str:
    out = []
    for prelude, body in items:
        low = prelude.lower()
        if body is None:
            if not low.startswith(("@charset", "@import", "@namespace")):
                out.append(prelude + ";")
            continue
        if low.startswith(HOISTED_AT):
            hoisted.append(f"{prelude}{{{body}}}")
        elif low.startswith(GROUP_AT):
            out.append(f"{prelude}{{{scope_rules(split_css(body), hoisted)}}}")
        else:
            selectors = [s.strip() for s in prelude.split(",") if s.strip()]
            rootish = [s for s in selectors if ROOTISH.match(s)]
            plain = [s for s in selectors if not ROOTISH.match(s)]
            if plain:
                out.append(f"{', '.join(plain)}{{{body}}}")
            if rootish:
                kept = inherited_only(body)
                if kept:
                    rewritten = sorted({ROOTISH.sub(":scope", s) for s in rootish})
                    out.append(f"{', '.join(rewritten)}{{{kept}}}")
    return "\n".join(out)


def scoped_css(css: str, key: str, hoisted: list[str]) -> str:
    return f'@scope ([data-qf-src="{key}"]) {{\n{scope_rules(split_css(css), hoisted)}\n}}'


# ---------------------------------------------------------------- notes

def read_notes(path: Path) -> dict[str, str]:
    notes: dict[str, list[str]] = {}
    current = None
    if not path.is_file():
        return {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        m = re.match(r"^#{2,3}\s+([A-Za-z]*\d+[\w-]*)\b", line)
        if m:
            current = m.group(1)
            notes[current] = []
        elif current and line.strip():
            notes[current].append(re.sub(r"\*\*|`", "", line.strip().lstrip("-* ").strip()))
    return {k: "\n".join(v) for k, v in notes.items()}


# ---------------------------------------------------------------- build

class Source:
    def __init__(self, path: Path, key: str):
        self.path, self.key = path, key
        self.text = path.read_text(encoding="utf-8-sig")
        self.elements = Elements(self.text)

    def page(self, slide_id: str) -> str | None:
        for el in self.elements.found:
            if el["attrs"].get("data-slide-id") == slide_id and el["end"]:
                return self.text[el["start"]:el["end"]]
        return None

    def styles(self, inliner: Inliner) -> str:
        parts = []
        for el in self.elements.found:
            if HOOK in el["attrs"] or el["end"] is None:
                continue
            if el["tag"] == "style":
                parts.append(inliner.css(self.text[el["open_end"]:self.text.rfind("<", el["open_end"], el["end"])],
                                         self.path.parent))
            elif el["tag"] == "link" and "stylesheet" in (el["attrs"].get("rel") or "").lower():
                href = el["attrs"].get("href") or ""
                target = (self.path.parent / href).resolve()
                if href and not re.match(r"^(https?:|//)", href) and target.is_file():
                    parts.append(inliner.css(target.read_text(encoding="utf-8-sig"), target.parent))
        return "\n".join(parts)

    def scripts(self) -> list[str]:
        found = []
        for el in self.elements.found:
            if el["tag"] != "script" or HOOK in el["attrs"] or el["end"] is None:
                continue
            if any(el["start"] >= p["start"] and el["end"] <= p["end"] for p in self.elements.found
                   if p["attrs"].get("data-slide-id")):
                continue  # scripts inside a page travel with the page
            src = el["attrs"].get("src")
            if src:
                target = (self.path.parent / src).resolve()
                if re.match(r"^(https?:|//)", src) or not target.is_file():
                    continue
                code = target.read_text(encoding="utf-8-sig")
            else:
                code = self.text[el["open_end"]:self.text.rfind("<", el["open_end"], el["end"])]
            if (el["attrs"].get("type") or "").lower() not in ("", "text/javascript", "module"):
                found.append(self.text[el["start"]:el["end"]])
            elif code.strip():
                kind = ' type="module"' if (el["attrs"].get("type") or "").lower() == "module" else ""
                found.append(f"<script{kind}>{code}</script>")
        return found


def add_attrs(section: str, slide_id: str, src_key: str | None, note: str) -> str:
    head_end = section.index(">") + 1
    head = section[:head_end]
    if re.search(r'\sclass="', head):
        head = re.sub(r'(\sclass=")', r'\1slide ', head, count=1)
    else:
        head = head[:-1].rstrip("/") + ' class="slide">'
    if src_key is not None:
        head = head[:-1] + f' data-qf-src="{src_key}">'
    body = section[head_end:]
    body = re.sub(r'\sdata-edit-id="[^"]*"', "", body)
    head = re.sub(r'\sdata-edit-id="[^"]*"', "", head)
    if note:
        close = body.rfind("</")
        body = body[:close] + f'<aside data-notes hidden>{html.escape(note)}</aside>' + body[close:]
    return head + body


MAC_FONTS = ("-apple-system", "BlinkMacSystemFont", "PingFang SC", "PingFang TC", "Hiragino Sans GB",
             "Songti SC", "Heiti SC", "STHeiti", "Helvetica Neue", "SF Pro Display", "SF Pro Text", "Avenir Next")


def mac_only_fonts(doc: str) -> list[str]:
    """Mac system fonts the pages ask for but do not embed with @font-face."""
    page = re.sub(r"<script data-oe-editor>.*?</script>", "", doc, flags=re.S)
    page = re.sub(r"<script>\n\(function addShowButtons.*?</script>", "", page, flags=re.S)
    stacks = " ".join(re.findall(r"font-family\s*:\s*([^;}\"]+(?:\"[^\"]*\"[^;}\"]*)*)", page))
    embedded = set(re.findall(r"@font-face\s*{[^}]*font-family\s*:\s*[\"']?([^;\"'}]+)", page))
    return [f for f in MAC_FONTS if f.lower() in stacks.lower() and f not in embedded]


def build(project: Path, out_rel: str, notes_rel: str) -> int:
    state = read_json(project / "project-state.json")
    deck = read_json(project / "deck" / "deck-spec.json")
    assembly = read_json(project / "deck" / "assembly-ready" / "manifest.json")
    if assembly.get("status") != "final_approved" or (state.get("assembly") or {}).get("status") != "final_approved":
        raise SystemExit("可改版 HTML 只在 Owner 批准最终拼装之后生成（assembly 状态需为 final_approved）。")
    ready = {str(p.get("slide_id")): p for p in assembly.get("pages") or []}
    order = [str(s.get("slide_id")) for s in deck.get("slides") or []]
    if not order or any(sid not in ready for sid in order):
        raise SystemExit("deck-spec.json 里的页没有全部进入拼装准备库。")

    inliner = Inliner()
    notes = read_notes(project / notes_rel)
    sources: dict[Path, Source] = {}
    pages: list[tuple[str, Source | None, str]] = []
    for sid in order:
        item = ready[sid]
        rel = item.get("review_html_path")
        path = inside(project, rel, f"{sid} 的审定 HTML") if rel else None
        if path and path.is_file() and sha256_file(path) == item.get("review_html_sha256"):
            if path not in sources:
                sources[path] = Source(path, str(len(sources)))
            section = sources[path].page(sid)
            if section:
                pages.append((sid, sources[path], section))
                continue
        png = inside(project, item.get("ready_png_path") or "", f"{sid} 的审定 PNG")
        img = f'<img src="{inliner.data_uri(png)}" alt="">'
        pages.append((sid, None, f'<section class="qf-image-page" data-slide-id="{html.escape(sid)}">{img}</section>'))

    styles = {src: src.styles(inliner) for src in sources.values()}
    shared = len(set(styles.values())) <= 1
    hoisted: list[str] = []
    css_blocks = []
    if sources:
        if shared:
            css_blocks.append(next(iter(styles.values())))
        else:
            css_blocks.extend(scoped_css(css, src.key, hoisted) for src, css in styles.items())
    scripts: list[str] = []
    for src in sources.values():
        for code in src.scripts():
            if code not in scripts:
                scripts.append(code)

    body = []
    for sid, src, section in pages:
        key = None if (shared or src is None) else src.key
        markup = inliner.markup(section, src.path.parent) if src else section
        body.append(add_attrs(markup, sid, key, notes.get(sid, "")))

    first = next(iter(sources.values()), None)
    title = (re.search(r"<title>(.*?)</title>", first.text, re.S) if first else None)
    lang = (re.search(r'<html[^>]*\slang="([^"]+)"', first.text) if first else None)
    editor = EDITOR_JS.read_text(encoding="utf-8-sig")
    if "</script" in editor.lower():
        raise SystemExit("office.js 里有 </script>，不能直接嵌进网页。")
    doc = "\n".join([
        "<!DOCTYPE html>",
        f'<html lang="{lang.group(1) if lang else "zh"}">',
        "<head>",
        '<meta charset="utf-8">',
        f"<script data-oe-editor>{editor}</script>",
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{title.group(1).strip() if title else project.name}</title>",
        "<style>" + "\n".join(hoisted + css_blocks) + "</style>",
        "<style>" + DECK_CSS + "</style>",
        "</head>",
        "<body>",
        "\n".join(body),
        "\n".join(scripts),
        PRESENT_UI,
        "</body>",
        "</html>",
        "",
    ])
    out = inside(project, out_rel, "输出文件")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(doc.encode("utf-8"))
    baseline = {"output": out_rel, "slides": snapshot(doc)}
    base_path = project / BASELINE
    base_path.parent.mkdir(parents=True, exist_ok=True)
    base_path.write_bytes((json.dumps(baseline, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))

    from_html = sum(1 for _, src, _ in pages if src)
    print(f"可改版 HTML：{out_rel}（{len(pages)} 页，{from_html} 页是可改的 HTML，{len(pages) - from_html} 页是审定 PNG）")
    print(f"样式：{'共用一套' if shared else f'{len(sources)} 个来源分别隔离'}；讲稿：{sum(1 for sid in order if notes.get(sid))} 页")
    mac_only = mac_only_fonts(doc)
    if mac_only:
        print("提示：页面字体里有 Mac 专有字体（" + "、".join(mac_only) + "），文件里没有内嵌。Windows 上会换成"
              "系统字体（英文多为 Arial / Segoe UI，中文为微软雅黑），换行可能变化；发给 Windows 用户前先在 Windows 上打开看一遍。")
    if inliner.missing:
        print("找不到这些素材，页面里会缺图：" + "、".join(sorted(set(inliner.missing))[:8]))
        return 1
    return 0


# ---------------------------------------------------------------- diff

class Snapshot(HTMLParser):
    """Per page: visible text lines, speaker notes, and a canonical form of the markup."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.pages: list[dict] = []
        self.stack: list[tuple[str, bool, bool]] = []  # (tag, hides text, is notes) for open elements in a page
        self.buffer: list[str] = []
        self.canon: list[str] = []

    def hidden(self) -> bool:
        return any(flag for _, flag, _ in self.stack)

    def notes(self) -> bool:
        return any(flag for _, _, flag in self.stack)

    def flush(self):
        line = re.sub(r"\s+", " ", "".join(self.buffer)).strip()
        if line and self.pages:
            self.pages[-1]["text"].append(line)
        self.buffer = []

    def handle_starttag(self, tag, attrs):
        found = dict(attrs)
        if not self.stack:
            if found.get("data-slide-id"):
                self.pages.append({"slide_id": found["data-slide-id"], "text": [], "notes": ""})
                self.canon = []
                self.stack.append((tag, False, False))
            return
        if tag in BLOCK:
            self.flush()
        clean = sorted((k, re.sub(r"data:[^\"')]+", lambda m: "data#" + hashlib.sha1(m.group(0).encode()).hexdigest()[:12], v or ""))
                       for k, v in attrs if not k.startswith("data-oe"))
        self.canon.append(f"<{tag} {clean}>")
        if tag not in VOID:
            self.stack.append((tag, tag in SKIP_TEXT or "data-oe-gen" in found,
                               tag == "aside" and "data-notes" in found))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if not self.stack:
            return
        if tag in BLOCK:
            self.flush()
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break
        else:
            return
        if not self.stack:
            self.flush()
            self.pages[-1]["markup_sha"] = hashlib.sha256("".join(self.canon).encode()).hexdigest()
        else:
            self.canon.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.stack:
            return
        if self.notes():
            self.pages[-1]["notes"] += data
            return
        self.canon.append(re.sub(r"\s+", " ", data))
        if not self.hidden():
            self.buffer.append(data)


def snapshot(doc: str) -> list[dict]:
    doc = re.sub(r"<script data-oe-editor(?:=\"\")?>.*?</script>", "", doc, flags=re.S)
    parser = Snapshot()
    parser.feed(doc)
    parser.close()
    for page in parser.pages:
        page["notes"] = re.sub(r"\s+", " ", html.unescape(page["notes"])).strip()
    return parser.pages


def diff(project: Path, returned: Path) -> int:
    import difflib

    base_path = project / BASELINE
    if not base_path.is_file():
        raise SystemExit(f"没有找到交付时的基线 {BASELINE}，先用 build 生成可改版 HTML。")
    before = {p["slide_id"]: p for p in read_json(base_path)["slides"]}
    order_before = list(before)
    after_list = snapshot(returned.read_text(encoding="utf-8-sig"))
    after = {p["slide_id"]: p for p in after_list}
    order_after = [p["slide_id"] for p in after_list]
    lines, changed = [], 0
    for sid in order_after:
        if sid not in before:
            lines.append(f"## {sid}：新增页（交付时没有这一页）")
            changed += 1
    for sid in order_before:
        if sid not in after:
            lines.append(f"## {sid}：这一页被删掉了")
            changed += 1
    kept_before = [s for s in order_before if s in after]
    kept_after = [s for s in order_after if s in before]
    if kept_before != kept_after:
        lines.append("## 页序改了：" + " → ".join(kept_after))
        changed += 1
    for sid in kept_after:
        a, b = before[sid], after[sid]
        notes = []
        if a["text"] != b["text"]:
            notes.append("文字：")
            for row in difflib.ndiff(a["text"], b["text"]):
                if row[:1] in "+-":
                    notes.append(f"  {row[:1]} {row[2:]}")
        if a["notes"] != b["notes"]:
            notes.append("讲稿改了：")
            notes.append(f"  - {a['notes']}")
            notes.append(f"  + {b['notes']}")
        if a.get("markup_sha") != b.get("markup_sha") and a["text"] == b["text"]:
            notes.append("版式或样式改了（位置、大小、颜色或图片），文字没变")
        if notes:
            changed += 1
            lines.append(f"## {sid}")
            lines.extend(notes)
    if not changed:
        print("和交付时一样，没有改动。")
        return 0
    print(f"{changed} 处改动（对照交付时的 {BASELINE}）：\n")
    print("\n".join(lines))
    print("\n把文字和讲稿改动同步回母稿与页面源 HTML，重新过页面检查和 final_check；不要直接拿这份文件覆盖源文件。")
    return 0


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build", help="生成可改版 HTML")
    b.add_argument("project")
    b.add_argument("--out", default=DEFAULT_OUT)
    b.add_argument("--notes", default="content/speaker-notes.md")
    d = sub.add_parser("diff", help="对照改回来的 HTML")
    d.add_argument("project")
    d.add_argument("returned")
    args = parser.parse_args()
    project = Path(args.project).expanduser().resolve()
    if args.command == "build":
        return build(project, args.out, args.notes)
    return diff(project, Path(args.returned).expanduser().resolve())


if __name__ == "__main__":
    raise SystemExit(main())
