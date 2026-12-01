from __future__ import annotations

import importlib.util
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

os.environ["QIFEI_MEMORY_HOME"] = tempfile.mkdtemp(prefix="qifei-memory-v04-")

import build_presenter_html as presenter_mod  # noqa: E402
import chart_components  # noqa: E402
import financial_sync  # noqa: E402
from validate_project import validate_project  # noqa: E402


def make_valid_png(w: int = 2, h: int = 2) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack("!IIBBBBB", w, h, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + b"\x2d\x47\x39" * w for _ in range(h))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


TINY_PNG = make_valid_png()


def run_cmd(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False, env={**os.environ, "PYTHONIOENCODING": "utf-8"}
    )


def has_playwright_and_chrome() -> bool:
    check = run_cmd([
        "node",
        "-e",
        (
            "import('playwright-core').then(()=>process.exit(0)).catch(()=>process.exit(1));"
        ),
    ], cwd=SKILL_ROOT)
    return check.returncode == 0


class V04EvolutionTests(unittest.TestCase):
    # ------------------------------------------------------------------
    # Evolution 1: Semantic slide_key + DOM motion anchors
    # ------------------------------------------------------------------
    def test_motion_pacing_matches_semantic_slide_key_after_reordering(self) -> None:
        slide_ids = [f"P{i:02d}" for i in range(1, 25)]
        slide_keys = [f"key_{i:02d}" for i in range(1, 25)]
        slide_keys[11] = "financial_gp_funnel"  # Moved from P13 to P12
        plan = {
            "slides": [
                {"slide_key": "financial_gp_funnel", "tier": "B", "beat": "highlight gp3"},
            ]
        }
        report = presenter_mod.analyze_motion_pacing(slide_ids, plan, slide_keys=slide_keys)
        self.assertEqual(report["motion_slides"], 1)
        self.assertEqual(report["max_static_run"], 12)
        self.assertEqual(report["status"], "WARN_PACING_GAP")

    def test_build_presenter_html_injects_slide_keys_anchors_and_runtime_api(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            img = root / "P01.png"
            img.write_bytes(TINY_PNG)
            manifest_path = root / "manifest.json"
            manifest_path.write_text(
                json.dumps({
                    "title": "AURORA BOTANICALS Pitch",
                    "slides": [
                        {
                            "slide_id": "P01",
                            "slide_key": "financial_gp_funnel",
                            "chapter": "CH02",
                            "title": "三渠道 GP 漏斗",
                            "img": str(img),
                            "notes_zh": "讲稿正文",
                        }
                    ],
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            anchors_path = root / "motion-anchors.json"
            anchors_path.write_text(
                json.dumps({
                    "slides": {
                        "financial_gp_funnel": {
                            "slide_id": "P01",
                            "slide_key": "financial_gp_funnel",
                            "anchors": {"funnel-kol": {"x": 120, "y": 240, "w": 480, "h": 600, "cx": 360, "cy": 540}},
                        }
                    }
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            out_html = root / "presenter.html"
            proc = run_cmd([
                sys.executable,
                str(SCRIPTS / "build_presenter_html.py"),
                "--manifest",
                str(manifest_path),
                "--anchors-json",
                str(anchors_path),
                "--out",
                str(out_html),
            ])
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            html_text = out_html.read_text(encoding="utf-8")
            self.assertIn("financial_gp_funnel", html_text)
            self.assertIn("funnel-kol", html_text)
            self.assertIn("window.__qifeiPresenter", html_text)
            self.assertIn("dataset.slideKey", html_text)

    @unittest.skipUnless(has_playwright_and_chrome(), "playwright-core not installed")
    def test_extract_motion_anchors_mjs_reads_dom_coordinates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            page_html = project / "deck.html"
            page_html.write_text(
                """<!DOCTYPE html>
<html><body style="margin:0;">
<div class="slide-canvas" data-slide-id="P28" data-slide-key="financial_gp_funnel"
     style="position:relative;width:1920px;height:1080px;background:#fff;">
  <div data-motion-anchor="funnel-kol" style="position:absolute;left:100px;top:200px;width:400px;height:300px;">KOL</div>
</div>
</body></html>""",
                encoding="utf-8",
            )
            proc = run_cmd([
                "node",
                str(SCRIPTS / "extract_motion_anchors.mjs"),
                str(project),
                str(page_html),
                "--out",
                "exports/motion-anchors.json",
            ], cwd=SKILL_ROOT)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            out = json.loads((project / "exports" / "motion-anchors.json").read_text(encoding="utf-8"))
            self.assertEqual(out["id_to_key"]["P28"], "financial_gp_funnel")
            anchor = out["slides"]["financial_gp_funnel"]["funnel-kol"]
            self.assertEqual(anchor["x"], 100)
            self.assertEqual(anchor["y"], 200)
            self.assertEqual(anchor["w"], 400)
            self.assertEqual(anchor["h"], 300)
            self.assertEqual(anchor["cx"], 300)
            self.assertEqual(anchor["cy"], 350)

    # ------------------------------------------------------------------
    # Evolution 2: Offline HTML presenter first-class closeout path
    # ------------------------------------------------------------------
    def _build_presenter_export_fixture(self, project: Path) -> None:
        proc = run_cmd([
            sys.executable,
            str(SCRIPTS / "init_project.py"),
            "--project",
            str(project),
            "--name",
            "AURORA BOTANICALS",
            "--owner",
            "Alex",
            "--project-id",
            "aurora-001",
            "--task-mode",
            "standalone_module",
            "--deliverable-level",
            "export",
            "--deliverable-format",
            "presenter_html",
        ])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

        state_path = project / "project-state.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        # Minimal valid standalone_module artifacts up to export
        (project / "content" / "chapters" / "CH01.md").write_text("# CH01\nConfirmed.\n", encoding="utf-8")
        (project / "content" / "speaker-notes.md").write_text("## P01\nWelcome to Aurora Botanicals.\n", encoding="utf-8")
        (project / "DESIGN.md").write_text(
            "# Design\n12列网格，安全区 60px\n标题 48px，正文 20px\n小于 14px 必须改写或拆页\n"
            "文字区 45%\n标题组、编号列表、数据行、信息带、卡片\n每批 4 页\n母版清单\n孤字、对齐、压纹理\n",
            encoding="utf-8",
        )
        (project / "deck" / "design-tokens.json").write_text(
            json.dumps({"colors": {"primary": "#2D4739"}, "type_scale": {"body": {"px": 20}}}),
            encoding="utf-8",
        )
        (project / "deck" / "deck-spec.json").write_text(
            json.dumps({
                "slides": [
                    {"slide_id": "P01", "slide_key": "hero_cover", "title": "Aurora Botanicals"},
                ]
            }, ensure_ascii=False),
            encoding="utf-8",
        )
        (project / "deck" / "slide-contracts.json").write_text(
            json.dumps({"slides": [{"slide_id": "P01", "contract": "hero"}]}),
            encoding="utf-8",
        )
        (project / "deck" / "production" / "plan.json").write_text(
            json.dumps({
                "mode": "sequential",
                "status": "verified",
                "waves": [{"wave_id": "W1", "slides": ["P01"], "status": "verified"}],
            }),
            encoding="utf-8",
        )
        (project / "reviews" / "design-loop" / "CH01.json").write_text(
            json.dumps({
                "chapter_id": "CH01",
                "status": "passed",
                "slides": [{
                    "slide_id": "P01",
                    "master_reference": "cover",
                    "design_base": "cover-base",
                    "checks": {"layout": "pass"},
                    "status": "passed",
                }],
            }),
            encoding="utf-8",
        )
        (project / "exports" / "aurora_presenter.html").write_text(
            "<!DOCTYPE html><html><head><title>Aurora</title></head><body>Presenter</body></html>",
            encoding="utf-8",
        )
        # Update state to ready for closeout (standalone_module avoids full_deck 10-gate ceremony)
        now = "2026-11-29T12:00:00+08:00"
        approved = {"approved": True, "by": "Alex", "at": now, "record_id": "REC-INIT"}
        state["phase"] = "qa"
        state["content_freeze_id"] = "CF-01"
        state["design_version"] = "DS-01"
        state["module_context"].update({
            "strategy_input": "input",
            "module_claim": "claim",
            "strategy_output": "output",
        })
        state["chapters"] = [{
            "chapter_id": "CH01",
            "source_path": "content/chapters/CH01.md",
            "manuscript_confirmed": True,
            "confirmation_record_id": "REC-CH01",
            "slides": ["P01"],
            "design_loop_passed": True,
            "design_loop_report": "reviews/design-loop/CH01.json",
            "design_loop_record_id": "REC-DL01",
        }]
        state["production"]["mode"] = "sequential"
        state["production"]["status"] = "verified"
        state["approvals"].update({
            "intake": approved,
            "requirements": approved,
            "content_freeze": approved,
            "visual_direction": approved,
            "design_calibration": approved,
            "design_system": approved,
        })
        state["presenter_html"]["motion_tier"] = "none"
        state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

    def test_closeout_presenter_enforces_owner_and_passes_export_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "proj"
            self._build_presenter_export_fixture(project)

            # Non-owner approval must be rejected
            bad = run_cmd([
                sys.executable,
                str(SCRIPTS / "closeout_presenter.py"),
                "--project",
                str(project),
                "--html",
                "exports/aurora_presenter.html",
                "--approved-by",
                "Impostor",
                "--record-id",
                "REC-BAD",
                "--advance-to-export",
            ])
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("must match proposal_owner", bad.stdout + bad.stderr)

            # Layout report with P0 must block closeout
            p0_report = project / "reviews" / "visual" / "LAYOUT-CHECK.json"
            p0_report.parent.mkdir(parents=True, exist_ok=True)
            p0_report.write_text(
                json.dumps({"pages": {"P01": {"p0": ["破图：missing.png"], "p2": []}}}, ensure_ascii=False),
                encoding="utf-8",
            )
            blocked = run_cmd([
                sys.executable,
                str(SCRIPTS / "closeout_presenter.py"),
                "--project",
                str(project),
                "--html",
                "exports/aurora_presenter.html",
                "--layout-report",
                str(p0_report),
                "--approved-by",
                "Alex",
                "--record-id",
                "REC-EXP-01",
                "--advance-to-export",
            ])
            self.assertNotEqual(blocked.returncode, 0)
            self.assertIn("layout P0", blocked.stdout)

            # Clean layout report (only P2 advisory) allows closeout
            p0_report.write_text(
                json.dumps({"pages": {"P01": {"p0": [], "p2": ["左缘没对齐：相差 4px"]}}}, ensure_ascii=False),
                encoding="utf-8",
            )
            ok = run_cmd([
                sys.executable,
                str(SCRIPTS / "closeout_presenter.py"),
                "--project",
                str(project),
                "--html",
                "exports/aurora_presenter.html",
                "--layout-report",
                str(p0_report),
                "--approved-by",
                "Alex",
                "--record-id",
                "REC-EXP-01",
                "--advance-to-export",
            ])
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)

            state = json.loads((project / "project-state.json").read_text(encoding="utf-8"))
            self.assertEqual(state["phase"], "export")
            self.assertEqual(state["deliverable_format"], "presenter_html")
            self.assertEqual(state["presenter_html"]["slide_count"], 1)

            # validate_presenter_export passes without PPTX assembly-ready
            from validate_project import validate_presenter_export  # noqa: E402

            self.assertEqual(validate_presenter_export(project, state), [])

            # Mutating deck order must trigger order_hash drift detection
            (project / "deck" / "deck-spec.json").write_text(
                json.dumps({"slides": [{"slide_id": "P01"}, {"slide_id": "P02"}]}),
                encoding="utf-8",
            )
            drift = validate_presenter_export(project, state)
            self.assertTrue(any("order_hash" in e for e in drift), drift)

    # ------------------------------------------------------------------
    # Evolution 3: check_page_layout.mjs P0/P2 + overflow/ellipsis/broken-img + solid card
    # ------------------------------------------------------------------
    @unittest.skipUnless(has_playwright_and_chrome(), "playwright-core not installed")
    def test_check_page_layout_p0_p2_solid_surface_and_ellipsis(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            (project / "deck").mkdir(parents=True, exist_ok=True)
            (project / "deck" / "design-tokens.json").write_text(
                json.dumps({"type_scale": {"h1": {"px": 36}, "body": {"px": 18}}}),
                encoding="utf-8",
            )

            # Case 1: Clean solid-color card over noisy background + off-scale font (P2 only)
            clean_html = project / "clean.html"
            clean_html.write_text(
                """<!DOCTYPE html><html><body style="margin:0;">
<div class="slide-canvas" data-slide-id="P01"
     style="position:relative;width:1920px;height:1080px;background:repeating-linear-gradient(45deg,#111,#111 4px,#eee 4px,#eee 8px);">
  <div style="position:absolute;left:100px;top:100px;width:520px;padding:24px;background:#ffffff;border:1px solid #ccc;">
    <div style="font-size:36px;color:#111;">Solid Card Headline</div>
    <div style="font-size:22px;color:#333;">Slightly off-scale P2 advisory body text here.</div>
  </div>
</div></body></html>""",
                encoding="utf-8",
            )
            proc = run_cmd(
                ["node", str(SCRIPTS / "check_page_layout.mjs"), str(project), str(clean_html)],
                cwd=SKILL_ROOT,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            rep = json.loads((project / "reviews" / "visual" / "LAYOUT-CHECK.json").read_text(encoding="utf-8"))
            self.assertEqual(rep["summary"]["p0_count"], 0)
            self.assertGreaterEqual(rep["summary"]["p2_count"], 1)
            # Solid card must NOT trigger texture false positive
            self.assertFalse(any("压纹理" in msg for msg in rep["pages"]["P01"]["p2"]), rep["pages"]["P01"]["p2"])

            # --strict fails when P2 > 0
            strict = run_cmd(
                ["node", str(SCRIPTS / "check_page_layout.mjs"), str(project), str(clean_html), "--strict"],
                cwd=SKILL_ROOT,
            )
            self.assertNotEqual(strict.returncode, 0)

            # Case 2: Ellipsis truncation + broken image must trigger P0 failures
            broken_html = project / "broken.html"
            broken_html.write_text(
                """<!DOCTYPE html><html><body style="margin:0;">
<div class="slide-canvas" data-slide-id="P02" style="position:relative;width:1920px;height:1080px;background:#ffffff;">
  <div style="position:absolute;left:80px;top:80px;width:120px;overflow:hidden;white-space:nowrap;text-overflow:ellipsis;font-size:36px;">
    This headline is intentionally much too long and will be truncated with ellipsis
  </div>
  <img src="nonexistent-product-photo.png" alt="Hero Bottle" style="position:absolute;left:80px;top:240px;width:200px;height:200px;">
</div></body></html>""",
                encoding="utf-8",
            )
            fail_proc = run_cmd(
                ["node", str(SCRIPTS / "check_page_layout.mjs"), str(project), str(broken_html)],
                cwd=SKILL_ROOT,
            )
            self.assertNotEqual(fail_proc.returncode, 0)
            rep2 = json.loads((project / "reviews" / "visual" / "LAYOUT-CHECK.json").read_text(encoding="utf-8"))
            p0_msgs = rep2["pages"]["P02"]["p0"]
            self.assertTrue(any("截断" in m for m in p0_msgs), p0_msgs)
            self.assertTrue(any("破图" in m for m in p0_msgs), p0_msgs)

    # ------------------------------------------------------------------
    # Evolution 4: Term guard + single-source & mirrored bilingual checks
    # ------------------------------------------------------------------
    def test_term_guard_and_bilingual_parity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            proj = root / "zh_proj"
            (proj / "deck").mkdir(parents=True)
            (proj / "content").mkdir(parents=True)

            deck_spec = {
                "slides": [
                    {
                        "slide_id": "P28",
                        "slide_key": "financial_gp_funnel",
                        "title": "达播 GP3 −22.0% 与 5L大桶 渠道",
                        "title_en": "KOL GP3 -22.0% and 5L Volume Bundle 残留汉字",
                        "notes_zh": "达播 8.5 折不担市场费。",
                        "notes_en": "KOL runs at 85% realized price without marketing load.",
                    }
                ]
            }
            (proj / "deck" / "deck-spec.json").write_text(json.dumps(deck_spec, ensure_ascii=False), encoding="utf-8")
            (proj / "content" / "speaker-notes.md").write_text("## P28\n使用 5L（容量）组合装\n", encoding="utf-8")
            guard_path = proj / "content" / "term-guard.json"
            guard_path.write_text(
                json.dumps({
                    "forbidden": [
                        {"pattern": "5L大桶|5L会员装", "replacement": "5L（容量）组合装", "reason": "统一口径"}
                    ],
                    "required": [
                        {"pattern": "5L（容量）组合装", "min_count": 1, "label": "5L 组合装口径"}
                    ],
                    "numeric_anchors": [
                        {"value": "−22.0%", "aliases": ["-22.0%"], "slides": ["financial_gp_funnel"], "label": "达播 GP3"}
                    ],
                }, ensure_ascii=False),
                encoding="utf-8",
            )

            # Fails on forbidden term + stray CJK in title_en
            res = run_cmd([
                sys.executable,
                str(SCRIPTS / "check_terms_and_bilingual.py"),
                "--project",
                str(proj),
                "--term-guard",
                str(guard_path),
                "--bilingual-check",
                "--json",
            ])
            self.assertNotEqual(res.returncode, 0)
            payload = json.loads(res.stdout)
            self.assertFalse(payload["term_guard"]["passed"])
            self.assertFalse(payload["single_source_bilingual"]["passed"])

            # Fix both and emit bilingual presenter manifest
            deck_spec["slides"][0]["title"] = "达播 GP3 −22.0% 与 5L（容量）组合装"
            deck_spec["slides"][0]["title_en"] = "KOL GP3 -22.0% and 5L Volume Bundle"
            (proj / "deck" / "deck-spec.json").write_text(json.dumps(deck_spec, ensure_ascii=False), encoding="utf-8")

            ok = run_cmd([
                sys.executable,
                str(SCRIPTS / "check_terms_and_bilingual.py"),
                "--project",
                str(proj),
                "--term-guard",
                str(guard_path),
                "--bilingual-check",
                "--emit-presenter-manifest",
                "exports/bilingual-manifest.json",
                "--json",
            ])
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            manifest_out = json.loads((proj / "exports" / "bilingual-manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest_out["slide_count"], 1)
            self.assertEqual(manifest_out["slides"][0]["slide_key"], "financial_gp_funnel")

            # Mirrored EN project parity check
            en_proj = root / "en_proj"
            (en_proj / "deck").mkdir(parents=True)
            (en_proj / "deck" / "deck-spec.json").write_text(
                json.dumps({"slides": [{"slide_id": "P28", "slide_key": "financial_gp_funnel", "title": "KOL GP3 -22.0%"}]}),
                encoding="utf-8",
            )
            mirror_ok = run_cmd([
                sys.executable,
                str(SCRIPTS / "check_terms_and_bilingual.py"),
                "--project",
                str(proj),
                "--en-project",
                str(en_proj),
            ])
            self.assertEqual(mirror_ok.returncode, 0, mirror_ok.stdout + mirror_ok.stderr)

    # ------------------------------------------------------------------
    # Evolution 5: Financial single-source sync + 6 chart components
    # ------------------------------------------------------------------
    def test_financial_sync_deterministic_math_and_outputs(self) -> None:
        model = {
            "model_name": "AURORA BOTANICALS 3-Channel Model",
            "currency": "RMB",
            "vat_statutory_rate": 0.13,
            "supply_discount_rate": 0.30,
            "backoffice_hr_rate": 0.08,
            "negotiation_ask": "RRP × 2 折供货 + 10% 进货额配赠",
            "negotiation_ask_en": "20% of RRP supply + 10% free-goods allowance",
            "channels": [
                {
                    "id": "kol",
                    "name": "达播渠道",
                    "name_en": "KOL Livestream",
                    "sale_discount_rate": 0.85,
                    "platform_fee_rate": 0.065,
                    "logistics_rate": 0.05,
                    "customs_loss_rate": 0.04,
                    "commission_rate": 0.50,
                    "marketing_rate": 0.0,
                },
                {
                    "id": "shelf",
                    "name": "货架电商",
                    "name_en": "Shelf E-Commerce",
                    "sale_discount_rate": 1.0,
                    "platform_fee_rate": 0.065,
                    "logistics_rate": 0.05,
                    "customs_loss_rate": 0.04,
                    "commission_rate": 0.15,
                    "marketing_rate": 0.30,
                },
                {
                    "id": "offline",
                    "name": "线下零售",
                    "name_en": "Offline Retail",
                    "sale_discount_rate": 1.0,
                    "platform_fee_rate": 0.0,
                    "logistics_rate": 0.05,
                    "customs_loss_rate": 0.04,
                    "commission_rate": 0.28,
                    "display_prop_training_rate": 0.12,
                },
            ],
        }
        computed = financial_sync.compute_model(model)
        self.assertAlmostEqual(computed["vat_included_pct"], 11.5, places=1)
        kol = computed["channels"][0]
        # Net 85 - COGS 30 = GP1 55; Fulfillment = 6.5 + 5.0 + 11.5 + 4.0 = 27.0 -> GP2 28.0; Commission 50 -> GP3 -22.0
        self.assertAlmostEqual(kol["gp1_pct"], 55.0, places=1)
        self.assertAlmostEqual(kol["fixed_fulfillment_pct"], 27.0, places=1)
        self.assertAlmostEqual(kol["gp2_pct"], 28.0, places=1)
        self.assertAlmostEqual(kol["gp3_pct"], -22.0, places=1)
        self.assertAlmostEqual(kol["ebt_pct"], -30.0, places=1)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model_path = root / "financial-model.json"
            model_path.write_text(json.dumps(model, ensure_ascii=False), encoding="utf-8")
            out_json = root / "computed.json"
            out_html = root / "funnel.html"
            out_notes = root / "notes.md"
            cmd = [
                sys.executable,
                str(SCRIPTS / "financial_sync.py"),
                "--model",
                str(model_path),
                "--out-json",
                str(out_json),
                "--out-html",
                str(out_html),
                "--out-notes",
                str(out_notes),
            ]
            has_openpyxl = importlib.util.find_spec("openpyxl") is not None
            out_xlsx = root / "model.xlsx"
            if has_openpyxl:
                cmd.extend(["--out-excel", str(out_xlsx)])
            proc = run_cmd(cmd)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("data-motion-anchor=\"funnel-kol\"", out_html.read_text(encoding="utf-8"))
            self.assertIn("−22.0%", out_notes.read_text(encoding="utf-8"))
            if has_openpyxl:
                from openpyxl import load_workbook  # noqa: PLC0415

                wb = load_workbook(out_xlsx, data_only=False)
                ws = wb["Channel_GP_Model"]
                self.assertEqual(ws["B2"].value, "=B1/(1+B1)")
                self.assertEqual(ws["B9"].value, "=B7-B8")
                self.assertEqual(ws["B20"].value, "=B15-B19")

    def test_all_six_chart_components_render_with_motion_anchors(self) -> None:
        tokens = {"colors": {"primary": "#1E3A34", "accent": "#C28E4E", "bg": "#F8F6F1", "ink": "#10201C"}}
        html_1 = chart_components.render_gp_funnel_3col(
            [{"id": "c1", "name": "达播", "gp1_pct": 55, "gp2_pct": 28, "gp3_pct": -22}],
            tokens=tokens,
        )
        html_2 = chart_components.render_five_year_combo(
            ["Y1", "Y2", "Y3", "Y4", "Y5"],
            [{"name": "Online", "values": [10, 20, 35, 50, 70]}, {"name": "Offline", "values": [5, 10, 18, 28, 40]}],
            yoy_pct=[None, 100.0, 76.7, 47.2, 41.0],
            tokens=tokens,
        )
        html_3 = chart_components.render_price_tier_bars(
            [{"name": "Aurora", "shares": [20, 50, 30]}],
            ["Entry", "Core", "Prestige"],
            tokens=tokens,
        )
        html_4 = chart_components.render_imc_four_step(
            [{"window": "W1", "title": "Seeding", "actions": ["KOC burst"], "kpi": "5M views"}],
            tokens=tokens,
        )
        html_5 = chart_components.render_logo_matrix(
            [{"name": "Boutique A", "tag": "Tier-1"}, {"name": "Dept Store B", "tag": "Flagship"}],
            cols=2,
            tokens=tokens,
        )
        html_6 = chart_components.render_consensus_three_cards(
            [{"title": "Commercial Terms", "points": ["Margin guard"], "highlight_ask": "20% supply + 10% free goods"}],
            tokens=tokens,
        )
        for idx, frag in enumerate((html_1, html_2, html_3, html_4, html_5, html_6), start=1):
            self.assertIn("data-motion-anchor=", frag, f"Component #{idx} missing data-motion-anchor")
            self.assertTrue(
                "#1E3A34" in frag or "#10201C" in frag,
                f"Component #{idx} ignored design-tokens colors",
            )


if __name__ == "__main__":
    unittest.main()
