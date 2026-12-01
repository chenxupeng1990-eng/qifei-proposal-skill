#!/usr/bin/env python3
"""Ingest an existing PPTX or PDF deck into a governed qifei-proposal-v2 project.

Prevents long-context collapse by extracting and registering every slide's text,
tables, native chart data, speaker notes, embedded high-res images/logos, and
numeric fact anchors into stable on-disk IDs before any rewriting or visual work.

Outputs inside <project>:
  - inputs/client/<source_copy>                   (immutable original deck copy)
  - inputs/brand-official/SRC-IMG-xxx.<ext>       (detected logo candidates)
  - assets/source/SRC-IMG-xxx.<ext>               (extracted product/scene images)
  - evidence/makeover/slides/S01.json ...         (per-slide compact JSON for on-demand reads)
  - evidence/makeover/tables/SRC-TBL-xxx.json     (structured table & native chart data)
  - evidence/makeover/before/S01.png ...          (before snapshots via soffice/pdftoppm or --before-pdf)
  - evidence/source-inventory.json                (single canonical asset & fact registry)
  - evidence/makeover-diagnosis.md                (human-readable ugliness & structure audit)
  - project-state.json.makeover                   (registered metadata + hashes)
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path


WEAK_TITLE_RE = re.compile(
    r"^(?:目录|概述|背景|简介|介绍|市场分析|行业分析|竞品分析|用户分析|产品介绍|渠道规划|"
    r"营销方案|预算|总结|谢谢|感谢|Q&A|Overview|Background|Introduction|Summary|Agenda|Market Analysis|"
    r"Product|Channel|Marketing|Budget|Thank You|Thanks)$",
    re.IGNORECASE,
)
FACT_NUMBER_RE = re.compile(
    r"(?:(?:¥|\$|RMB\s*|USD\s*|AUD\s*)?\d+(?:,\d{3})*(?:\.\d+)?(?:[BMK]\+?|%|％|\s*(?:Billion|Million|亿|万|倍|折|年|个月|家|款|SKU)\+?)|\b\d{1,3}:\d{1,3}\b)"
)
NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "c": "http://schemas.openxmlformats.org/drawingml/2006/chart",
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def image_dimensions(data: bytes, ext: str) -> tuple[int | None, int | None, bool]:
    """Return (width, height, has_alpha) using Pillow if available."""
    try:
        import io
        from PIL import Image  # type: ignore

        with Image.open(io.BytesIO(data)) as im:
            w, h = im.size
            has_alpha = im.mode in ("RGBA", "LA") or ("transparency" in im.info)
            return w, h, has_alpha
    except Exception:
        return None, None, False


def extract_chart_xml(xml_bytes: bytes) -> dict | None:
    """Extract series labels and numeric values from a native PPTX chart XML."""
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return None
    title_texts = [t.text.strip() for t in root.findall(".//c:title//a:t", NS) if t.text and t.text.strip()]
    series_list = []
    for ser in root.findall(".//c:ser", NS):
        name_el = ser.find(".//c:tx//c:v", NS)
        name = name_el.text.strip() if (name_el is not None and name_el.text) else "Series"
        cats = [v.text.strip() for v in ser.findall(".//c:cat//c:v", NS) if v.text and v.text.strip()]
        vals = [v.text.strip() for v in ser.findall(".//c:val//c:v", NS) if v.text and v.text.strip()]
        if vals or cats:
            series_list.append({"name": name, "categories": cats, "values": vals})
    if not series_list:
        return None
    return {"title": " ".join(title_texts), "series": series_list}


def parse_pptx_zip(pptx_path: Path) -> tuple[list[dict], dict[str, dict]]:
    """Dependency-free PPTX extractor using zipfile + XML (with full tables, charts, notes, media)."""
    slides: list[dict] = []
    media_pool: dict[str, dict] = {}  # sha256 -> asset dict

    with zipfile.ZipFile(pptx_path, "r") as zf:
        names = set(zf.namelist())
        slide_files = sorted(
            [n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)],
            key=lambda p: int(re.search(r"slide(\d+)\.xml$", p).group(1)),
        )

        for idx, sfile in enumerate(slide_files, start=1):
            sid = f"S{idx:02d}"
            snum = int(re.search(r"slide(\d+)\.xml$", sfile).group(1))
            rels_path = f"ppt/slides/_rels/slide{snum}.xml.rels"
            rels: dict[str, tuple[str, str]] = {}
            if rels_path in names:
                rroot = ET.fromstring(zf.read(rels_path))
                for rel in rroot:
                    rid = rel.attrib.get("Id", "")
                    rtype = rel.attrib.get("Type", "")
                    target = rel.attrib.get("Target", "")
                    if rid and target:
                        rels[rid] = (rtype, target)

            sroot = ET.fromstring(zf.read(sfile))
            title_parts: list[str] = []
            body_blocks: list[str] = []
            tables: list[dict] = []

            for sp in sroot.findall(".//p:sp", NS):
                ph = sp.find(".//p:nvPr/p:ph", NS)
                ph_type = ph.attrib.get("type", "") if ph is not None else ""
                paras = []
                for p_el in sp.findall(".//a:p", NS):
                    runs = [t.text for t in p_el.findall(".//a:t", NS) if t.text]
                    line = "".join(runs).strip()
                    if line:
                        paras.append(line)
                if not paras:
                    continue
                if ph_type in ("title", "ctrTitle") and not title_parts:
                    title_parts.extend(paras)
                else:
                    body_blocks.extend(paras)

            # Fallback title: first short line if no placeholder title
            if not title_parts and body_blocks:
                title_parts = [body_blocks.pop(0)]

            # Extract tables
            for tbl in sroot.findall(".//a:tbl", NS):
                rows = []
                for tr in tbl.findall("a:tr", NS):
                    cells = []
                    for tc in tr.findall("a:tc", NS):
                        cell_txt = " ".join(
                            t.text.strip() for t in tc.findall(".//a:t", NS) if t.text and t.text.strip()
                        )
                        cells.append(cell_txt)
                    if any(cells):
                        rows.append(cells)
                if rows:
                    tables.append({"kind": "table", "rows": rows})

            # Extract notes + embedded images + native charts via relationships
            notes_text = ""
            slide_img_hashes: list[str] = []
            charts: list[dict] = []
            for rid, (rtype, target) in rels.items():
                resolved = str(Path("ppt/slides", target).as_posix())
                # Normalize relative ../ paths inside zip
                norm_parts: list[str] = []
                for part in resolved.split("/"):
                    if part == "..":
                        if norm_parts:
                            norm_parts.pop()
                    elif part and part != ".":
                        norm_parts.append(part)
                zip_target = "/".join(norm_parts)
                if zip_target not in names:
                    continue
                if "notesSlide" in rtype:
                    nroot = ET.fromstring(zf.read(zip_target))
                    n_lines = []
                    for p_el in nroot.findall(".//a:p", NS):
                        line = "".join(t.text for t in p_el.findall(".//a:t", NS) if t.text).strip()
                        if line and not line.isdigit():
                            n_lines.append(line)
                    notes_text = "\n".join(n_lines)
                elif "/image" in rtype:
                    raw_bytes = zf.read(zip_target)
                    ext = Path(zip_target).suffix.lower() or ".png"
                    if ext not in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}:
                        continue
                    h = sha256_bytes(raw_bytes)
                    if h not in media_pool:
                        w, h_px, has_alpha = image_dimensions(raw_bytes, ext)
                        media_pool[h] = {
                            "sha256": h,
                            "ext": ext,
                            "bytes": raw_bytes,
                            "size_bytes": len(raw_bytes),
                            "width": w,
                            "height": h_px,
                            "has_alpha": has_alpha,
                            "orig_name": Path(zip_target).name,
                            "used_on_slides": [],
                        }
                    if sid not in media_pool[h]["used_on_slides"]:
                        media_pool[h]["used_on_slides"].append(sid)
                    if h not in slide_img_hashes:
                        slide_img_hashes.append(h)
                elif "/chart" in rtype:
                    chart_data = extract_chart_xml(zf.read(zip_target))
                    if chart_data:
                        charts.append({"kind": "chart", **chart_data})

            slides.append({
                "source_slide_id": sid,
                "page_number": idx,
                "title": " ".join(title_parts).strip(),
                "body": body_blocks,
                "notes": notes_text.strip(),
                "tables": tables,
                "charts": charts,
                "image_hashes": slide_img_hashes,
            })

    return slides, media_pool


def parse_pdf(pdf_path: Path) -> tuple[list[dict], dict[str, dict]]:
    """Extract per-page text from PDF using fitz, pypdf, or pdftotext fallback."""
    pages_text: list[str] = []
    media_pool: dict[str, dict] = {}
    try:
        import fitz  # type: ignore

        doc = fitz.open(str(pdf_path))
        for pno, page in enumerate(doc, start=1):
            pages_text.append(page.get_text("text") or "")
            sid = f"S{pno:02d}"
            for img in page.get_images(full=True):
                xref = img[0]
                base = doc.extract_image(xref)
                raw = base.get("image")
                ext = "." + str(base.get("ext") or "png").lower()
                if not raw:
                    continue
                h = sha256_bytes(raw)
                if h not in media_pool:
                    w, hp, alpha = image_dimensions(raw, ext)
                    media_pool[h] = {
                        "sha256": h,
                        "ext": ext,
                        "bytes": raw,
                        "size_bytes": len(raw),
                        "width": w,
                        "height": hp,
                        "has_alpha": alpha,
                        "orig_name": f"pdf_p{pno}_img{xref}{ext}",
                        "used_on_slides": [],
                    }
                if sid not in media_pool[h]["used_on_slides"]:
                    media_pool[h]["used_on_slides"].append(sid)
    except ImportError:
        try:
            from pypdf import PdfReader  # type: ignore

            reader = PdfReader(str(pdf_path))
            pages_text = [(p.extract_text() or "") for p in reader.pages]
        except ImportError:
            if shutil.which("pdftotext"):
                proc = subprocess.run(
                    ["pdftotext", str(pdf_path), "-"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    check=False,
                )
                if proc.returncode == 0:
                    raw_pages = proc.stdout.split("\f")
                    if raw_pages and not raw_pages[-1].strip():
                        raw_pages = raw_pages[:-1]
                    pages_text = raw_pages
            if not pages_text:
                raise RuntimeError("PDF ingestion requires PyMuPDF (fitz), pypdf, or pdftotext CLI.")
        # Extract embedded images via poppler `pdfimages -png -p` when PyMuPDF is absent
        if shutil.which("pdfimages"):
            import tempfile

            with tempfile.TemporaryDirectory(prefix="qifei-pdfimg-") as tmp_dir:
                prefix = str(Path(tmp_dir) / "img")
                iproc = subprocess.run(
                    ["pdfimages", "-png", "-p", str(pdf_path), prefix],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    check=False,
                )
                if iproc.returncode == 0:
                    for img_file in sorted(Path(tmp_dir).glob("img-*.png")):
                        # pdfimages -p names files like img-004-000.png (page 4, index 0)
                        m = re.search(r"img-(\d+)-(\d+)\.png$", img_file.name)
                        pno = int(m.group(1)) if m else 1
                        sid = f"S{pno:02d}"
                        raw = img_file.read_bytes()
                        if len(raw) < 2048:
                            continue  # skip tiny 1px / mask fragments
                        w, hp, alpha = image_dimensions(raw, ".png")
                        if w and hp and (w < 40 or hp < 40):
                            continue
                        h = sha256_bytes(raw)
                        if h not in media_pool:
                            media_pool[h] = {
                                "sha256": h,
                                "ext": ".png",
                                "bytes": raw,
                                "size_bytes": len(raw),
                                "width": w,
                                "height": hp,
                                "has_alpha": alpha,
                                "orig_name": img_file.name,
                                "used_on_slides": [],
                            }
                        if sid not in media_pool[h]["used_on_slides"]:
                            media_pool[h]["used_on_slides"].append(sid)

    slides: list[dict] = []
    for idx, txt in enumerate(pages_text, start=1):
        sid = f"S{idx:02d}"
        lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
        title = lines[0] if lines else ""
        body = lines[1:] if len(lines) > 1 else []
        img_hashes = [h for h, info in media_pool.items() if sid in info["used_on_slides"]]
        slides.append({
            "source_slide_id": sid,
            "page_number": idx,
            "title": title,
            "body": body,
            "notes": "",
            "tables": [],
            "charts": [],
            "image_hashes": img_hashes,
        })
    return slides, media_pool


def render_before_pngs(source_path: Path, before_dir: Path, before_pdf: Path | None) -> dict[str, str]:
    """Render before-makeover PNG snapshots when PDF/soffice + pdftoppm are available."""
    before_dir.mkdir(parents=True, exist_ok=True)
    pdf_to_render: Path | None = None
    temp_pdf: Path | None = None

    if before_pdf and before_pdf.is_file():
        pdf_to_render = before_pdf
    elif source_path.suffix.lower() == ".pdf":
        pdf_to_render = source_path
    elif source_path.suffix.lower() == ".pptx":
        soffice = shutil.which("soffice") or shutil.which("libreoffice")
        if soffice:
            proc = subprocess.run(
                [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(before_dir), str(source_path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            candidate = before_dir / (source_path.stem + ".pdf")
            if proc.returncode == 0 and candidate.is_file():
                pdf_to_render = candidate
                temp_pdf = candidate

    mapping: dict[str, str] = {}
    if pdf_to_render and shutil.which("pdftoppm"):
        prefix = before_dir / "page"
        proc = subprocess.run(
            ["pdftoppm", "-png", "-r", "150", str(pdf_to_render), str(prefix)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if proc.returncode == 0:
            pngs = sorted(
                before_dir.glob("page-*.png"),
                key=lambda p: int(re.search(r"page-(\d+)\.png$", p.name).group(1)),
            )
            for idx, p in enumerate(pngs, start=1):
                sid = f"S{idx:02d}"
                target = before_dir / f"{sid}.png"
                p.replace(target)
                mapping[sid] = target.name
    if temp_pdf and temp_pdf.is_file():
        temp_pdf.unlink(missing_ok=True)
    return mapping


def effective_word_units(text: str) -> int:
    """Count CJK characters + English words so English decks are not misflagged by character length."""
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    en_words = len(re.findall(r"[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*", text))
    return cjk + en_words


def diagnose_slide(slide: dict, total_slides: int, img_registry: dict[str, dict]) -> list[dict]:
    """Diagnose structural and visual ugliness issues on one source slide."""
    issues: list[dict] = []
    title = slide.get("title") or ""
    body_text = "\n".join(slide.get("body") or [])
    units = effective_word_units(title + "\n" + body_text)

    if not title:
        issues.append({"code": "MISSING_TITLE", "severity": "high", "detail": "缺少主标题，观众无法 3 秒抓住本页意图"})
    elif WEAK_TITLE_RE.match(title.strip()) or (len(title.strip()) <= 6 and slide["page_number"] not in (1, total_slides)):
        issues.append({
            "code": "WEAK_LABEL_TITLE",
            "severity": "high",
            "detail": f"标题「{title}」是名词标签而非观点结论句，需重塑为可复述判断",
        })

    if units > 180 or len(slide.get("body") or []) > 12:
        issues.append({
            "code": "TEXT_WALL",
            "severity": "high",
            "detail": f"信息密度过载（约 {units} 词/字，{len(slide.get('body') or [])} 段），建议提纯核心句并将细节下沉至讲稿",
        })

    if slide.get("tables") or slide.get("charts"):
        issues.append({
            "code": "CHART_OR_TABLE_UPGRADE",
            "severity": "medium",
            "detail": f"含 {len(slide.get('tables') or [])} 张表格 / {len(slide.get('charts') or [])} 个原生图表，建议用 chart_components 重绘矢量高定图",
        })

    for img_id in slide.get("asset_ids") or []:
        meta = img_registry.get(img_id) or {}
        w, h = meta.get("width"), meta.get("height")
        if w and h and max(w, h) < 420 and meta.get("role") not in ("logo_candidate", "background_template"):
            issues.append({
                "code": "LOW_RES_IMAGE",
                "severity": "medium",
                "detail": f"图片 {img_id} 分辨率偏低（{w}×{h}），放大易发糊，建议替换为高清原图或重生成",
            })

    if not (slide.get("asset_ids") or slide.get("tables") or slide.get("charts")) and units > 95:
        issues.append({
            "code": "NO_VISUAL_CARRIER",
            "severity": "medium",
            "detail": "纯文字排布无视觉载体，需改为对比矩阵、路径图或图文叙事结构",
        })

    return issues


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, help="Target qifei-proposal-v2 project directory")
    parser.add_argument("--source", required=True, help="Source ugly .pptx or .pdf file path")
    parser.add_argument("--before-pdf", help="Optional exported PDF of source PPTX for exact Before PNG snapshots")
    parser.add_argument(
        "--copy-policy",
        choices=("editorial_upgrade", "strict_copy"),
        default="editorial_upgrade",
        help="editorial_upgrade (restructure & move dense detail to notes) or strict_copy (keep exact wording)",
    )
    return parser.parse_args()


def main() -> int:
    for stream in (sys.stdout, sys.stderr):  # Windows 旧控制台打印中文不报错
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = parse_args()
    project = Path(args.project).expanduser().resolve()
    source = Path(args.source).expanduser().resolve()
    if not project.is_dir() or not (project / "project-state.json").is_file():
        print(f"ERROR: not an initialized qifei-proposal-v2 project: {project}", file=sys.stderr)
        return 1
    if not source.is_file():
        print(f"ERROR: source file not found: {source}", file=sys.stderr)
        return 1

    ext = source.suffix.lower()
    if ext == ".pptx":
        raw_slides, media_pool = parse_pptx_zip(source)
    elif ext == ".pdf":
        raw_slides, media_pool = parse_pdf(source)
    else:
        print(f"ERROR: unsupported source format {ext!r}; use .pptx or .pdf", file=sys.stderr)
        return 1

    # 1. Copy immutable source into inputs/client/
    inputs_client = project / "inputs" / "client"
    inputs_client.mkdir(parents=True, exist_ok=True)
    source_copy = inputs_client / source.name
    if source_copy.resolve() != source.resolve():
        shutil.copy2(source, source_copy)
    source_rel = source_copy.relative_to(project).as_posix()
    source_hash = sha256_file(source_copy)

    # 2. Register extracted media into inputs/brand-official/ (logo candidates) or assets/source/
    brand_dir = project / "inputs" / "brand-official"
    source_assets_dir = project / "assets" / "source"
    brand_dir.mkdir(parents=True, exist_ok=True)
    source_assets_dir.mkdir(parents=True, exist_ok=True)

    total_slides = max(1, len(raw_slides))
    hash_to_asset_id: dict[str, str] = {}
    image_registry: dict[str, dict] = {}
    brand_source_files: list[str] = []

    for idx, (h, info) in enumerate(media_pool.items(), start=1):
        asset_id = f"SRC-IMG-{idx:03d}"
        hash_to_asset_id[h] = asset_id
        used_count = len(info["used_on_slides"])
        w, hp = info["width"], info["height"]
        # Distinguish full-canvas background templates from actual logos and content media
        is_bg_template = (
            used_count >= 2
            and w is not None
            and hp is not None
            and (w >= 1100 or hp >= 700)
        )
        is_logo = (not is_bg_template) and (
            (used_count >= 2 and total_slides >= 3 and (w is None or max(w, hp or 0) <= 600))
            or (bool(info["has_alpha"]) and w is not None and hp is not None and max(w, hp) <= 500)
        )
        if is_bg_template:
            role = "background_template"
            target_dir = source_assets_dir
        elif is_logo:
            role = "logo_candidate"
            target_dir = brand_dir
        else:
            role = "media_asset"
            target_dir = source_assets_dir
        out_file = target_dir / f"{asset_id}{info['ext']}"
        out_file.write_bytes(info["bytes"])
        rel_path = out_file.relative_to(project).as_posix()
        if is_logo:
            brand_source_files.append(rel_path)

        image_registry[asset_id] = {
            "asset_id": asset_id,
            "role": role,
            "path": rel_path,
            "sha256": h,
            "orig_name": info["orig_name"],
            "width": w,
            "height": hp,
            "has_alpha": info["has_alpha"],
            "size_bytes": info["size_bytes"],
            "used_on_slides": info["used_on_slides"],
        }

    # 3. Render Before snapshots when possible
    before_dir = project / "evidence" / "makeover" / "before"
    before_pdf = Path(args.before_pdf).expanduser().resolve() if args.before_pdf else None
    before_map = render_before_pngs(source_copy, before_dir, before_pdf)

    # 4. Write compact per-slide JSON + tables + fact anchors (prevents long-context bloat)
    slides_dir = project / "evidence" / "makeover" / "slides"
    tables_dir = project / "evidence" / "makeover" / "tables"
    slides_dir.mkdir(parents=True, exist_ok=True)
    tables_dir.mkdir(parents=True, exist_ok=True)

    table_registry: list[dict] = []
    fact_anchors: list[dict] = []
    seen_facts: set[tuple[str, str]] = set()
    inventory_slides: list[dict] = []
    diagnosis_rows: list[tuple[str, str, int, list[dict]]] = []

    tbl_counter = 0
    fact_counter = 0

    for slide in raw_slides:
        sid = slide["source_slide_id"]
        asset_ids = [hash_to_asset_id[h] for h in slide["image_hashes"] if h in hash_to_asset_id]
        slide_table_ids: list[str] = []

        for tbl in slide["tables"] + slide["charts"]:
            tbl_counter += 1
            tid = f"SRC-TBL-{tbl_counter:03d}"
            tfile = tables_dir / f"{tid}.json"
            tpayload = {"table_id": tid, "source_slide_id": sid, **tbl}
            tfile.write_text(json.dumps(tpayload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            rel_t = tfile.relative_to(project).as_posix()
            slide_table_ids.append(tid)
            table_registry.append({
                "table_id": tid,
                "source_slide_id": sid,
                "kind": tbl.get("kind", "table"),
                "path": rel_t,
            })

        # Extract numeric fact anchors from title + body + tables
        text_chunks = [slide["title"]] + list(slide["body"])
        for tbl in slide["tables"]:
            for row in tbl.get("rows") or []:
                text_chunks.append(" ".join(row))
        combined = "\n".join(c for c in text_chunks if c)
        slide_fact_ids: list[str] = []
        for match in FACT_NUMBER_RE.finditer(combined):
            token = re.sub(r"\s+", "", match.group(0))
            key = (sid, token)
            if key in seen_facts:
                continue
            seen_facts.add(key)
            fact_counter += 1
            fid = f"SRC-FACT-{fact_counter:03d}"
            start = max(0, match.start() - 18)
            end = min(len(combined), match.end() + 18)
            context = combined[start:end].replace("\n", " ").strip()
            fact_anchors.append({
                "fact_id": fid,
                "source_slide_id": sid,
                "value": token,
                "context": context,
            })
            slide_fact_ids.append(fid)

        before_rel = (
            (before_dir / before_map[sid]).relative_to(project).as_posix()
            if sid in before_map
            else None
        )
        slide_record = {
            "source_slide_id": sid,
            "page_number": slide["page_number"],
            "title": slide["title"],
            "body": slide["body"],
            "notes": slide["notes"],
            "asset_ids": asset_ids,
            "table_ids": slide_table_ids,
            "fact_ids": slide_fact_ids,
            "before_png": before_rel,
            "char_count": len(slide["title"]) + sum(len(b) for b in slide["body"]),
        }
        issues = diagnose_slide(slide_record, len(raw_slides), image_registry)
        slide_record["diagnosis"] = issues

        slide_file = slides_dir / f"{sid}.json"
        slide_file.write_text(json.dumps(slide_record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        inventory_slides.append({
            "source_slide_id": sid,
            "page_number": slide["page_number"],
            "title": slide["title"][:80],
            "char_count": slide_record["char_count"],
            "has_notes": bool(slide["notes"]),
            "asset_ids": asset_ids,
            "table_ids": slide_table_ids,
            "fact_count": len(slide_fact_ids),
            "before_png": before_rel,
            "slide_json_path": slide_file.relative_to(project).as_posix(),
            "issue_codes": [i["code"] for i in issues],
        })
        diagnosis_rows.append((sid, slide["title"][:40] or "(无标题)", slide_record["char_count"], issues))

    # 5. Write canonical evidence/source-inventory.json
    inventory_path = project / "evidence" / "source-inventory.json"
    inventory = {
        "schema_version": "1.0",
        "ingested_at": dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds"),
        "source_file": source_rel,
        "source_sha256": source_hash,
        "copy_policy": args.copy_policy,
        "slide_count": len(inventory_slides),
        "counts": {
            "slides": len(inventory_slides),
            "images": len(image_registry),
            "logo_candidates": sum(1 for v in image_registry.values() if v["role"] == "logo_candidate"),
            "tables_and_charts": len(table_registry),
            "fact_anchors": len(fact_anchors),
            "before_snapshots": len(before_map),
        },
        "slides": inventory_slides,
        "images": list(image_registry.values()),
        "tables": table_registry,
        "fact_anchors": fact_anchors,
    }
    inventory_path.write_text(json.dumps(inventory, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 6. Write human-readable evidence/makeover-diagnosis.md
    diag_path = project / "evidence" / "makeover-diagnosis.md"
    total_issues = sum(len(r[3]) for r in diagnosis_rows)
    md_lines = [
        "# 原稿资产登记与丑病体检报告",
        "",
        f"- **源文件**：`{source_rel}`（SHA-256: `{source_hash[:12]}`）",
        f"- **总页数**：{len(inventory_slides)} 页｜**提取图片**：{len(image_registry)} 张（其中 Logo 候选 {inventory['counts']['logo_candidates']} 张）｜**表格/图表**：{len(table_registry)} 个｜**数字事实锚点**：{len(fact_anchors)} 个",
        f"- **文案改造策略**：`{args.copy_policy}`",
        f"- **体检问题总数**：{total_issues} 项",
        "",
        "> 防上下文膨胀原则：后续重塑叙述框架与生产页面时，仅按 `source-inventory.json` 索引与单页 `evidence/makeover/slides/Sxx.json` 按需读取，不要把整份原稿全文一次性贴进对话。",
        "",
        "## 逐页诊断总览",
        "",
        "| 原页 | 原标题 | 字数 | 检出病灶 |",
        "|---|---|---:|---|",
    ]
    for sid, title, chars, issues in diagnosis_rows:
        summary = "；".join(f"`{i['code']}` {i['detail']}" for i in issues) if issues else "结构较干净"
        safe_title = title.replace("|", "\\|")
        md_lines.append(f"| {sid} | {safe_title} | {chars} | {summary} |")

    if image_registry:
        md_lines.extend(["", "## 已登记图像资产", "", "| 资产 ID | 角色 | 分辨率 | 出现原页 | 落盘路径 |", "|---|---|---|---|---|"])
        for meta in image_registry.values():
            res = f"{meta['width']}×{meta['height']}" if meta["width"] and meta["height"] else "未知"
            md_lines.append(
                f"| `{meta['asset_id']}` | {meta['role']} | {res} | {', '.join(meta['used_on_slides'])} | `{meta['path']}` |"
            )

    diag_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    # 7. Register into project-state.json (aligned with qifei-proposal-v2 intake registration)
    state_path = project / "project-state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["makeover"] = {
        "source_file": source_rel,
        "source_sha256": source_hash,
        "source_slide_count": len(inventory_slides),
        "copy_policy": args.copy_policy,
        "inventory_path": "evidence/source-inventory.json",
        "diagnosis_path": "evidence/makeover-diagnosis.md",
        "narrative_plan_path": None,
        "restored_draft_path": None,
        "custom_visual_direction": None,
        "compare_report_path": None,
        "asset_counts": inventory["counts"],
    }
    if brand_source_files:
        bv = dict(state.get("brand_visual") or {})
        existing_files = list(bv.get("source_files") or [])
        for rel in brand_source_files:
            if rel not in existing_files:
                existing_files.append(rel)
        existing_ids = list(bv.get("source_ids") or [])
        for aid, meta in image_registry.items():
            if meta["role"] == "logo_candidate" and aid not in existing_ids:
                existing_ids.append(aid)
        bv["source_files"] = existing_files
        bv["source_ids"] = existing_ids
        state["brand_visual"] = bv

    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"Ingested {source.name}: {len(inventory_slides)} slide(s), {len(image_registry)} image(s), "
        f"{len(table_registry)} table/chart(s), {len(fact_anchors)} fact anchor(s) → evidence/source-inventory.json"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
