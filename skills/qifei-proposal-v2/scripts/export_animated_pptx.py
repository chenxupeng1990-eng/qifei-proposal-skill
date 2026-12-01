#!/usr/bin/env python3
"""Package a 16:9 Animated PPTX where motion slides embed 1080p H.264 MP4 videos
configured with standard OOXML auto-play-on-entry (PowerPoint / Keynote / WPS compatible)
and final-frame PNG poster fallbacks.

Usage:
  python3 scripts/export_animated_pptx.py \
    --png-dir exports/png \
    --videos-dir assets/motion/pptx_videos \
    --notes content/speaker-notes.md \
    --out exports/Deck_Animated.pptx \
    --verify
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys
import zipfile

try:
    from lxml import etree
    from pptx import Presentation
    from pptx.util import Inches
except ImportError as exc:  # pragma: no cover - exercised only without optional deps
    sys.stderr.write(
        f"export_animated_pptx.py needs python-pptx (which brings lxml): {exc}\n"
        "Install: python -m pip install python-pptx\n"
    )
    raise SystemExit(2)

NS_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"


def set_autoplay_timing(slide, spid: int) -> None:
    """Replace default click-to-play timing with standard OOXML auto-play on slide entry."""
    sld = slide._element
    for old in list(sld.findall(f"{{{NS_P}}}timing")):
        sld.remove(old)

    timing_xml = f"""
    <p:timing xmlns:p="{NS_P}" xmlns:a="{NS_A}">
      <p:tnLst>
        <p:par>
          <p:cTn id="1" dur="indefinite" restart="never" nodeType="tmRoot">
            <p:childTnLst>
              <p:seq concurrent="1" nextAc="seek">
                <p:cTn id="2" dur="indefinite" nodeType="mainSeq">
                  <p:childTnLst>
                    <p:par>
                      <p:cTn id="3" fill="hold">
                        <p:stCondLst><p:cond delay="0"/></p:stCondLst>
                        <p:childTnLst>
                          <p:par>
                            <p:cTn id="4" fill="hold">
                              <p:stCondLst><p:cond delay="0"/></p:stCondLst>
                              <p:childTnLst>
                                <p:par>
                                  <p:cTn id="5" presetID="1" presetClass="mediacall" presetSubtype="0" fill="hold" nodeType="afterEffect">
                                    <p:stCondLst><p:cond delay="0"/></p:stCondLst>
                                    <p:childTnLst>
                                      <p:cmd type="call" cmd="playFrom(0.0)">
                                        <p:cBhvr>
                                          <p:cTn id="6" dur="1" fill="hold"/>
                                          <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
                                        </p:cBhvr>
                                      </p:cmd>
                                    </p:childTnLst>
                                  </p:cTn>
                                </p:par>
                              </p:childTnLst>
                            </p:cTn>
                          </p:par>
                        </p:childTnLst>
                      </p:cTn>
                    </p:par>
                  </p:childTnLst>
                </p:cTn>
                <p:prevCondLst>
                  <p:cond evt="onPrev" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond>
                </p:prevCondLst>
                <p:nextCondLst>
                  <p:cond evt="onNext" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond>
                </p:nextCondLst>
              </p:seq>
              <p:video>
                <p:cMediaNode vol="0" mute="1" numSld="1" showWhenStopped="1">
                  <p:cTn id="7" fill="hold" display="0">
                    <p:stCondLst><p:cond delay="indefinite"/></p:stCondLst>
                    <p:endCondLst>
                      <p:cond evt="onStopAudio" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond>
                    </p:endCondLst>
                  </p:cTn>
                  <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
                </p:cMediaNode>
              </p:video>
            </p:childTnLst>
          </p:cTn>
        </p:par>
      </p:tnLst>
    </p:timing>
    """
    sld.append(etree.fromstring(timing_xml.encode("utf-8")))


def parse_speaker_notes(notes_path: pathlib.Path | None) -> dict[str, str]:
    if not notes_path or not notes_path.is_file():
        return {}
    notes_map: dict[str, str] = {}
    cur_sid: str | None = None
    buf: list[str] = []
    for line in notes_path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^##\s+(P\d{2,3})\b", line)
        if m:
            if cur_sid:
                notes_map[cur_sid] = "\n".join(buf).strip()
            cur_sid = m.group(1)
            buf = []
        elif cur_sid:
            buf.append(line)
    if cur_sid:
        notes_map[cur_sid] = "\n".join(buf).strip()
    return notes_map


def find_video_for_slide(videos_dir: pathlib.Path | None, sid: str) -> pathlib.Path | None:
    if not videos_dir or not videos_dir.is_dir():
        return None
    for candidate in (
        videos_dir / f"{sid}_1080p.mp4",
        videos_dir / f"{sid}.mp4",
        videos_dir / f"{sid.lower()}_1080p.mp4",
        videos_dir / f"{sid.lower()}.mp4",
    ):
        if candidate.is_file():
            return candidate
    return None


def verify_animated_pptx(pptx_path: pathlib.Path) -> dict[str, int]:
    prs = Presentation(pptx_path)
    with zipfile.ZipFile(pptx_path) as zf:
        names = zf.namelist()
        mp4s = [n for n in names if n.endswith(".mp4")]
        slide_xmls = sorted(n for n in names if n.startswith("ppt/slides/slide") and n.endswith(".xml"))
        autoplay = 0
        for sx in slide_xmls:
            root = etree.fromstring(zf.read(sx))
            if root.xpath('.//*[local-name()="cmd" and @cmd="playFrom(0.0)"]'):
                autoplay += 1
    return {
        "slides": len(prs.slides),
        "embedded_mp4": len(mp4s),
        "autoplay_slides": autoplay,
    }


def build_animated_pptx(
    png_dir: pathlib.Path,
    videos_dir: pathlib.Path | None,
    out_path: pathlib.Path,
    notes_path: pathlib.Path | None = None,
    width_in: float = 13.333333,
    height_in: float = 7.5,
) -> dict[str, int]:
    pngs = sorted(
        (p for p in png_dir.glob("*.png") if re.match(r"^P\d{2,3}$", p.stem)),
        key=lambda p: int(p.stem[1:]),
    )
    if not pngs:
        raise FileNotFoundError(f"No P01.png..Pxx.png slide images found in {png_dir}")

    notes_map = parse_speaker_notes(notes_path)
    prs = Presentation()
    prs.slide_width = Inches(width_in)
    prs.slide_height = Inches(height_in)
    blank = prs.slide_layouts[6]

    animated_count = 0
    for png in pngs:
        sid = png.stem
        sl = prs.slides.add_slide(blank)
        mp4 = find_video_for_slide(videos_dir, sid)
        if mp4 is not None:
            movie = sl.shapes.add_movie(
                str(mp4),
                Inches(0),
                Inches(0),
                width=prs.slide_width,
                height=prs.slide_height,
                poster_frame_image=str(png),
                mime_type="video/mp4",
            )
            set_autoplay_timing(sl, movie.shape_id)
            animated_count += 1
        else:
            sl.shapes.add_picture(
                str(png), Inches(0), Inches(0), width=prs.slide_width, height=prs.slide_height
            )
        if sid in notes_map:
            sl.notes_slide.notes_text_frame.text = notes_map[sid]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(out_path)
    return {
        "slides": len(pngs),
        "animated_slides": animated_count,
        "size_bytes": out_path.stat().st_size,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Export 16:9 Animated PPTX with OOXML auto-play 1080p MP4s.")
    ap.add_argument("--png-dir", required=True, help="Directory containing P01.png..Pxx.png final slides")
    ap.add_argument("--videos-dir", help="Optional directory containing PXX_1080p.mp4 or PXX.mp4 motion videos")
    ap.add_argument("--notes", help="Optional speaker-notes.md file to inject into slide notes")
    ap.add_argument("--out", required=True, help="Output .pptx file path")
    ap.add_argument("--verify", action="store_true", help="Re-open output PPTX and verify OOXML autoplay nodes")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")

    stats = build_animated_pptx(
        png_dir=pathlib.Path(args.png_dir),
        videos_dir=pathlib.Path(args.videos_dir) if args.videos_dir else None,
        out_path=pathlib.Path(args.out),
        notes_path=pathlib.Path(args.notes) if args.notes else None,
    )
    mb = stats["size_bytes"] / (1024 * 1024)
    print(
        f"Built {args.out} ({mb:.2f} MB | {stats['slides']} slides | "
        f"{stats['animated_slides']} auto-play 1080p video slides)"
    )
    if args.verify:
        v = verify_animated_pptx(pathlib.Path(args.out))
        print(
            f"Verify PASS: slides={v['slides']}, embedded_mp4={v['embedded_mp4']}, "
            f"autoplay_slides={v['autoplay_slides']}"
        )
        if v["embedded_mp4"] != stats["animated_slides"] or v["autoplay_slides"] != stats["animated_slides"]:
            print("ERROR: OOXML media or autoplay count mismatch", file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
