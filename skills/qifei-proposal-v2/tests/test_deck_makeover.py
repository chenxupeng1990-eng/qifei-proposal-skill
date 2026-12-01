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

os.environ["QIFEI_MEMORY_HOME"] = tempfile.mkdtemp(prefix="qifei-memory-makeover-")

from check_palette_taste import audit_tokens  # noqa: E402
from validate_project import validate_project  # noqa: E402

HAVE_PPTX = all(importlib.util.find_spec(m) for m in ("pptx", "lxml", "PIL"))


def make_png(w: int, h: int, rgb: tuple[int, int, int], alpha: bool = False) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ctype = 6 if alpha else 2
    ihdr = struct.pack("!IIBBBBB", w, h, 8, ctype, 0, 0, 0)
    pixel = bytes(rgb + ((255,) if alpha else ()))
    raw = b"".join(b"\x00" + pixel * w for _ in range(h))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def run_cmd(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )


def create_ugly_pptx(out_path: Path, assets_dir: Path) -> None:
    from pptx import Presentation  # type: ignore
    from pptx.util import Inches  # type: ignore

    logo_png = assets_dir / "brand_logo.png"
    logo_png.write_bytes(make_png(220, 80, (30, 88, 62), alpha=True))
    prod_png = assets_dir / "product_hero.png"
    prod_png.write_bytes(make_png(1200, 900, (175, 118, 64), alpha=False))

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # S01: Cover with brand logo
    s1 = prs.slides.add_slide(prs.slide_layouts[0])
    s1.shapes.title.text = "AURORA BOTANICALS 2027 增长计划"
    s1.placeholders[1].text = "内部讨论稿"
    s1.shapes.add_picture(str(logo_png), Inches(0.5), Inches(0.4), width=Inches(1.5))
    s1.notes_slide.notes_text_frame.text = "开场强调这是 2027 年核心增长转型方案。"

    # S02: Ugly text wall with weak label title + numeric facts + repeated logo
    s2 = prs.slides.add_slide(prs.slide_layouts[1])
    s2.shapes.title.text = "市场分析"
    tf = s2.placeholders[1].text_frame
    tf.text = "当前高端植萃洗护品类年增速达到 28.5%，但老客复购率仍停留在 19.2%。"
    for i in range(9):
        p = tf.add_paragraph()
        p.text = f"冗长背景说明第 {i+1} 条：大段 Word 复制粘贴导致画面密不透风，缺少清晰主结论与视觉层次。"
    s2.shapes.add_picture(str(logo_png), Inches(0.5), Inches(0.4), width=Inches(1.2))

    # S03: Table + product photo
    s3 = prs.slides.add_slide(prs.slide_layouts[5])
    s3.shapes.title.text = "渠道规划"
    tbl = s3.shapes.add_table(3, 3, Inches(0.8), Inches(1.8), Inches(6.0), Inches(2.5)).table
    rows = [
        ["渠道", "目标占比", "毛利率"],
        ["货架电商", "55%", "68%"],
        ["线下精品店", "45%", "74%"],
    ]
    for r_i, row in enumerate(rows):
        for c_i, val in enumerate(row):
            tbl.cell(r_i, c_i).text = val
    s3.shapes.add_picture(str(prod_png), Inches(7.4), Inches(1.8), width=Inches(4.2))
    s3.notes_slide.notes_text_frame.text = "原稿表格要重绘为高定矢量图表，产品实拍图必须保持原样。"

    # S04: Weak closing
    s4 = prs.slides.add_slide(prs.slide_layouts[1])
    s4.shapes.title.text = "总结"
    s4.placeholders[1].text_frame.text = "预计全年营收突破 1.2亿，申请 300万 预算支持。"
    s4.shapes.add_picture(str(logo_png), Inches(0.5), Inches(0.4), width=Inches(1.2))

    prs.save(str(out_path))


class DeckMakeoverTests(unittest.TestCase):
    @unittest.skipUnless(HAVE_PPTX, "测试夹具用 python-pptx 生成原稿")
    def test_full_deck_makeover_pipeline_and_carrier_gates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ugly_pptx = root / "ugly_draft.pptx"
            create_ugly_pptx(ugly_pptx, root)

            project = root / "makeover_proj"
            # 1. Initialize in deck_makeover mode
            init_res = run_cmd([
                sys.executable,
                str(SCRIPTS / "init_project.py"),
                "--project", str(project),
                "--name", "AURORA Makeover",
                "--owner", "Alex",
                "--project-id", "mk-001",
                "--task-mode", "deck_makeover",
                "--deliverable-format", "presenter_html",
            ])
            self.assertEqual(init_res.returncode, 0, init_res.stdout + init_res.stderr)
            self.assertEqual(validate_project(project), [])

            # 2. Ingest ugly PPTX
            ing = run_cmd([
                sys.executable,
                str(SCRIPTS / "ingest_ugly_pptx.py"),
                "--project", str(project),
                "--source", str(ugly_pptx),
                "--copy-policy", "editorial_upgrade",
            ])
            self.assertEqual(ing.returncode, 0, ing.stdout + ing.stderr)
            inv = json.loads((project / "evidence" / "source-inventory.json").read_text(encoding="utf-8"))
            self.assertEqual(inv["counts"]["slides"], 4)
            self.assertEqual(inv["counts"]["images"], 2)
            self.assertEqual(inv["counts"]["logo_candidates"], 1)
            self.assertEqual(inv["counts"]["tables_and_charts"], 1)
            self.assertGreaterEqual(inv["counts"]["fact_anchors"], 5)

            logo_assets = [a for a in inv["images"] if a["role"] == "logo_candidate"]
            media_assets = [a for a in inv["images"] if a["role"] == "media_asset"]
            all_facts = [f["fact_id"] for f in inv["fact_anchors"]]
            logo_id = logo_assets[0]["asset_id"]
            prod_id = media_assets[0]["asset_id"]
            tbl_id = inv["tables"][0]["table_id"]

            # 3. Scaffold -> unfilled scaffold must fail validation
            scaf = run_cmd([sys.executable, str(SCRIPTS / "makeover_plan.py"), "scaffold", "--project", str(project)])
            self.assertEqual(scaf.returncode, 0, scaf.stdout + scaf.stderr)
            bad_val = run_cmd([sys.executable, str(SCRIPTS / "makeover_plan.py"), "validate", "--project", str(project)])
            self.assertNotEqual(bad_val.returncode, 0)
            self.assertIn("core_thesis", bad_val.stdout)

            # 4. Test carrier mismatch & hollow decorative removal_test rejection!
            plan_path = project / "content" / "makeover" / "narrative-plan.json"
            bad_carrier_plan = {
                "schema_version": "2.0",
                "source_inventory_path": "evidence/source-inventory.json",
                "core_thesis": "以高毛利核心单品重构货架与精品店双引擎，2027 年冲刺 1.2 亿正向增长",
                "target_audience_action": "批准 300 万预算与双渠道转型方案",
                "narrative_arc": "痛点破题 → 洞察转折 → 渠道结构升维 → 预算决策收官",
                "dropped_source_slides": [],
                "dropped_facts": [],
                "slides": [
                    {
                        "slide_id": "P01", "slide_key": "hero_cover", "chapter_id": "CH01", "chapter_title": "战略破题",
                        "claim": "2027 增长转型：用高毛利核心品重塑盈利模型",
                        "emotion_role": "hook_tension", "emotion_intensity": 4, "layout_archetype": "hero_editorial",
                        "expression_object": "statement", "dominant_type": "design_first",
                        "visual_carrier": "bespoke_scene_plus_html",
                        "best_carrier": "植物石膏质感整页主视觉＋核心主张",
                        "visual_hammer": "深森林绿植萃瓶身与自然窗光主视觉",
                        "removal_test": "营造高级氛围",  # Hollow decoration -> MUST FAIL!
                        "source_slides": ["S01"], "asset_ids": [logo_id], "table_ids": [], "fact_ids": [],
                    },
                    {
                        "slide_id": "P02", "slide_key": "market_pain", "chapter_id": "CH01", "chapter_title": "战略破题",
                        "claim": "品类高增 28.5% 但复购仅 19.2%，粗放铺货已触顶",
                        "emotion_role": "problem_pain", "emotion_intensity": 2, "layout_archetype": "big_metric_thesis",
                        "expression_object": "comparison", "dominant_type": "information_first",
                        "visual_carrier": "pure_typography",  # Mismatch: comparison cannot degrade to pure_typography!
                        "best_carrier": "品类增速与复购率哑铃对照条图",
                        "visual_hammer": "28.5% vs 19.2% 双柱断层对照",
                        "removal_test": "拿掉对照条图后受众无法一眼看见品类增长与复购掉队的巨大剪刀差",
                        "belief_shift": "从以为市场放缓转向认清症结在于老客留存断层",
                        "source_slides": ["S02"], "asset_ids": [], "table_ids": [], "fact_ids": all_facts[:2],
                    },
                    {
                        "slide_id": "P03", "slide_key": "channel_shift", "chapter_id": "CH02", "chapter_title": "渠道升维",
                        "claim": "货架与精品店 55/45 协同，将综合毛利抬升至 70%+",
                        "emotion_role": "insight_turn", "emotion_intensity": 4, "layout_archetype": "chart_funnel",
                        "expression_object": "data_evidence", "dominant_type": "hybrid",
                        "visual_carrier": "hybrid_scene_chart",
                        "best_carrier": "产品实景右侧叠放 55/45 双渠道毛利构成条图",
                        "visual_hammer": "精品店 74% 高毛利占比拉升结构图",
                        "removal_test": "去掉构成条图与实拍对照后无法证明精品店如何拉动综合毛利突破 70%",
                        "belief_shift": "从只盯货架走量转向认可双渠道毛利协同结构",
                        "source_slides": ["S03"], "asset_ids": [prod_id], "table_ids": [tbl_id], "fact_ids": all_facts[2:4],
                    },
                    {
                        "slide_id": "P04", "slide_key": "budget_close", "chapter_id": "CH02", "chapter_title": "渠道升维",
                        "claim": "投入 300 万启动预算，锁定全年 1.2 亿增长目标",
                        "emotion_role": "decision_close", "emotion_intensity": 5, "layout_archetype": "closing_consensus",
                        "expression_object": "data_evidence", "dominant_type": "information_first",
                        "visual_carrier": "data_chart_svg",
                        "best_carrier": "300 万投入到 1.2 亿营收的 40x 杠杆瀑布阶梯图",
                        "visual_hammer": "300万 → 1.2亿 预算投入产出阶梯锚点",
                        "removal_test": "遮住投入产出杠杆阶梯后决策层无法量化 300 万预算如何换回 1.2 亿增量",
                        "source_slides": ["S04"], "asset_ids": [logo_id], "table_ids": [], "fact_ids": all_facts[4:],
                    },
                ],
            }
            plan_path.write_text(json.dumps(bad_carrier_plan, ensure_ascii=False, indent=2), encoding="utf-8")
            bad_carrier_res = run_cmd([sys.executable, str(SCRIPTS / "makeover_plan.py"), "validate", "--project", str(project)])
            self.assertNotEqual(bad_carrier_res.returncode, 0)
            self.assertIn("purely decorative", bad_carrier_res.stdout)
            self.assertIn("carrier mismatch", bad_carrier_res.stdout)

            # 5. Fix both issues -> compile succeeds and generates calibration-production-check.md!
            bad_carrier_plan["slides"][0]["removal_test"] = "隐藏植萃原瓶与光影主视觉后受众无法在 3 秒内建立高端天然个护的品牌锚点"
            bad_carrier_plan["slides"][1]["visual_carrier"] = "data_chart_svg"
            bad_carrier_plan["slides"][1]["on_screen_points"] = ["品类增速 28.5%，机会窗口仍在", "复购率仅 19.2%，必须转向高留存单品"]
            bad_carrier_plan["slides"][1]["demoted_to_notes"] = ["原稿 9 条冗长背景已整理进讲稿备查"]
            plan_path.write_text(json.dumps(bad_carrier_plan, ensure_ascii=False, indent=2), encoding="utf-8")

            comp = run_cmd([sys.executable, str(SCRIPTS / "makeover_plan.py"), "compile", "--project", str(project)])
            self.assertEqual(comp.returncode, 0, comp.stdout + comp.stderr)
            self.assertTrue((project / "deck" / "deck-spec.json").is_file())
            self.assertTrue((project / "content" / "draft" / "proposal-draft.md").is_file())
            self.assertTrue((project / "evidence" / "calibration-production-check.md").is_file())
            cal_md = (project / "evidence" / "calibration-production-check.md").read_text(encoding="utf-8")
            self.assertIn("核心内容", cal_md)
            self.assertIn("表达载体", cal_md)
            self.assertIn("移除测试结论", cal_md)
            agents_text = (project / "AGENTS.md").read_text(encoding="utf-8")
            self.assertIn("check_palette_taste.py", agents_text)
            self.assertIn("先匹配表达对象选最佳载体", agents_text)

            # 5b. Recompile must not clobber hand edits: draft kept, fresh copy beside it; AGENTS.md template rules kept
            draft = project / "content" / "draft" / "proposal-draft.md"
            draft.write_text(draft.read_text(encoding="utf-8") + "\nOwner 手改的一句。\n", encoding="utf-8")
            agents = project / "AGENTS.md"
            agents.write_text("Owner 自己加的项目规则。\n" + agents.read_text(encoding="utf-8"), encoding="utf-8")
            again = run_cmd([sys.executable, str(SCRIPTS / "makeover_plan.py"), "compile", "--project", str(project)])
            self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
            self.assertIn("Owner 手改的一句。", draft.read_text(encoding="utf-8"))
            self.assertTrue((project / "content" / "draft" / "proposal-draft.compiled.md").is_file())
            agents_again = agents.read_text(encoding="utf-8")
            self.assertIn("Owner 自己加的项目规则。", agents_again)
            self.assertEqual(agents_again.count("<!-- makeover:begin"), 1)
            forced = run_cmd([sys.executable, str(SCRIPTS / "makeover_plan.py"), "compile", "--project", str(project), "--force"])
            self.assertEqual(forced.returncode, 0, forced.stdout + forced.stderr)
            self.assertNotIn("Owner 手改的一句。", draft.read_text(encoding="utf-8"))
            (project / "content" / "draft" / "proposal-draft.compiled.md").unlink()

            # 6. Write brief, DESIGN.md, and restrained editorial light-paper design-tokens.json -> palette audit PASS!
            (project / "content" / "proposal-brief.md").write_text(
                "# AURORA Makeover Brief\n表达方式：强逻辑叙述\n目标受众：管理层与投资评审\n",
                encoding="utf-8",
            )
            (project / "DESIGN.md").write_text(
                "# AURORA Custom Design System\n"
                "12 列网格，列距 24px，安全区 72px。\n"
                "标题 48px，正文 22px，低于 18px 必须改写或拆页。\n"
                "受保护文字区占画面 50%。\n"
                "文字层组件：标题组、编号列表、数据行、信息带、卡片、章节标记、来源。\n"
                "每批 4 页先看 montage。母版清单：封面、数据结论、漏斗、收官。\n"
                "官方产品图作为参考图进入生图（包装和包装上的 Logo 保持原样）；页面角落单独放的品牌 Logo 用官方文件独立叠加。\n"
                "视觉 QA 清单：查孤字、对齐、压纹理。\n",
                encoding="utf-8",
            )
            (project / "deck" / "design-tokens.json").write_text(
                json.dumps({
                    "custom_direction": "aurora-botanical-editorial-v1",
                    "language": "zh",
                    "colors": {
                        "paper_bg": "#F5F2EB",
                        "dark_climax_bg": "#1B231E",
                        "primary_accent": "#1E583E",
                        "ink": "#1C211E",
                        "muted_gray": "#6E736F",
                    },
                    "type_scale": {
                        "title": {"px": 48, "line_height": 1.15},
                        "body": {"px": 22, "line_height": 1.5},
                        "source": {"px": 14, "line_height": 1.3},
                    },
                }, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            pal_res = run_cmd([
                sys.executable, str(SCRIPTS / "check_palette_taste.py"),
                "--project", str(project),
            ])
            self.assertEqual(pal_res.returncode, 0, pal_res.stdout + pal_res.stderr)
            self.assertIn("Palette & Taste Audit PASS", pal_res.stdout)

            # 7. Before/After comparison + presenter_html closeout + validate_project PASS
            self.assertEqual(
                run_cmd([sys.executable, str(SCRIPTS / "makeover_compare.py"), "--project", str(project)]).returncode,
                0,
            )
            (project / "exports" / "aurora_makeover.html").write_text(
                "<!DOCTYPE html><html><head><title>Aurora</title></head><body>Presenter</body></html>",
                encoding="utf-8",
            )
            now = "2026-11-30T17:30:00+08:00"
            approved = {"approved": True, "by": "Alex", "at": now, "record_id": "MK-OK-01"}
            state = json.loads((project / "project-state.json").read_text(encoding="utf-8"))
            state["content_freeze_id"] = "CF-MK-01"
            state["design_version"] = "custom-aurora-v1"
            state["makeover"]["custom_visual_direction"] = "aurora-botanical-editorial-v1"
            state["presenter_html"]["motion_tier"] = "none"
            state["approvals"].update({
                "materials_scope": approved,
                "brief_grill": approved,
                "proposal_brief": approved,
                "outline": approved,
                "project_agents": approved,
                "content_freeze": approved,
                "visual_direction": approved,
                "design": approved,
                "final_page_order": approved,
            })
            (project / "project-state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

            self.assertEqual(
                run_cmd([
                    sys.executable, str(SCRIPTS / "closeout_presenter.py"),
                    "--project", str(project),
                    "--html", "exports/aurora_makeover.html",
                    "--approved-by", "Alex",
                    "--record-id", "MK-EXP-01",
                    "--advance-to-export",
                ]).returncode,
                0,
            )
            self.assertEqual(
                run_cmd([sys.executable, str(SCRIPTS / "proposal_memory.py"), "advance", "--project", str(project), "--to", "export"]).returncode,
                0,
            )
            self.assertEqual(validate_project(project), [])

            # 静态 PPTX/PDF 交付时，升维模式同样要过独立视觉评审
            state_path = project / "project-state.json"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["deliverable_format"] = "pptx_pdf"
            state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
            self.assertTrue(any(e.startswith("visual_review") for e in validate_project(project)))

    def test_palette_taste_blocks_ai_slop_and_allows_editorial_or_official_override(self) -> None:
        # 1. Classic AI blue/teal + orange/copper lines on dark background -> MUST FAIL
        ai_slop_tokens = {
            "language": "en",
            "colors": {
                "bg": "#141517",
                "primary": "#C98B4B",
                "secondary": "#4E959E",
                "ink": "#F4F1EA",
            },
            "type_scale": {
                "title": {"px": 46},
                "body": {"px": 15},  # also below EN 18px floor
                "source": {"px": 14},
            },
        }
        rep = audit_tokens(ai_slop_tokens)
        self.assertFalse(rep["passed"])
        codes = {i["code"] for i in rep["p0"]}
        warn_codes = {w["code"] for w in rep["warnings"]}
        self.assertIn("AI_TEAL_ORANGE_CLASH", codes)
        self.assertIn("TYPOGRAPHY_BODY_TOO_SMALL", codes)
        self.assertIn("ALL_DARK_NO_BREATHING", warn_codes)

        # 2. Cyber neon glow + shared background detection in HTML
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            htmls = []
            for i in range(3):
                p = tdir / f"P0{i+1}.html"
                p.write_text(
                    '<style>.card{box-shadow: 0 0 24px rgba(0, 240, 255, 0.7);}</style>'
                    '<img class="hero-bg" src="../assets/generic-mood.jpg" />',
                    encoding="utf-8",
                )
                htmls.append(p)
            clean_tokens = {
                "language": "en",
                "colors": {"paper_bg": "#F6F3EC", "dark_bg": "#191A1C", "accent": "#8C3B2B", "ink": "#1D1D1F"},
                "type_scale": {"title": {"px": 46}, "body": {"px": 20}, "source": {"px": 15}},
            }
            rep_html = audit_tokens(clean_tokens, htmls)
            self.assertFalse(rep_html["passed"])
            self.assertIn("AI_NEON_GLOW", {i["code"] for i in rep_html["p0"]})
            self.assertIn("SHARED_GENERIC_BACKGROUND", {w["code"] for w in rep_html["warnings"]})

            # 2b. Pure text-only slide regression -> MUST FAIL P0
            text_only = tdir / "P99_text_only.html"
            text_only.write_text(
                '<section class="slide"><img data-logo="true" src="logo.png" />'
                '<h1>Operational Architecture Overview</h1>'
                '<p>' + ' '.join(['strategy', 'execution', 'framework', 'operations', 'platform'] * 12) + '</p></section>',
                encoding="utf-8",
            )
            rep_text = audit_tokens(clean_tokens, [text_only])
            self.assertFalse(rep_text["passed"])
            self.assertIn("TEXT_ONLY_SLIDE_REGRESSION", {i["code"] for i in rep_text["p0"]})

            # 2c. Slide with structured SVG diagram + concise text -> PASS P0
            svg_slide = tdir / "P98_with_svg.html"
            svg_slide.write_text(
                '<section class="slide"><img data-logo="true" src="logo.png" />'
                '<h1>Growth Trajectory</h1><p>Five year expansion across channels.</p>'
                '<svg><rect x="0" y="0" width="40" height="80"/><rect x="50" y="0" width="40" height="120"/>'
                '<line x1="0" y1="120" x2="100" y2="120"/></svg></section>',
                encoding="utf-8",
            )
            rep_svg = audit_tokens(clean_tokens, [svg_slide])
            self.assertTrue(rep_svg["passed"], rep_svg)

        # 3. Clean restrained warm-paper + single burgundy pigment accent -> PASS with 0 warnings
        editorial_tokens = {
            "language": "en",
            "colors": {
                "paper_bg": "#F6F3EC",
                "dark_section_bg": "#1B1A18",
                "accent": "#7A2E2E",
                "ink": "#1C1B19",
                "muted": "#6E6A63",
            },
            "type_scale": {"title": {"px": 48}, "body": {"px": 20}, "source": {"px": 15}},
        }
        rep_ok = audit_tokens(editorial_tokens)
        self.assertTrue(rep_ok["passed"], rep_ok)
        self.assertEqual(rep_ok["warning_count"], 0)

        # 4. Official brand dual-color VI explicitly exempted via official_brand_override
        brand_override_tokens = dict(ai_slop_tokens)
        brand_override_tokens["official_brand_override"] = True
        brand_override_tokens["type_scale"] = {"title": {"px": 46}, "body": {"px": 20}, "source": {"px": 15}}
        rep_ov = audit_tokens(brand_override_tokens)
        self.assertTrue(rep_ov["passed"], rep_ov)

    @unittest.skipUnless(HAVE_PPTX, "测试夹具用 python-pptx 生成原稿")
    def test_narrative_plan_blocks_silent_slide_or_fact_drops(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ugly_pptx = root / "ugly_draft.pptx"
            create_ugly_pptx(ugly_pptx, root)
            project = root / "mk_drop_check"
            self.assertEqual(
                run_cmd([
                    sys.executable, str(SCRIPTS / "init_project.py"),
                    "--project", str(project), "--name", "Drop Test", "--owner", "Alex",
                    "--task-mode", "deck_makeover",
                ]).returncode,
                0,
            )
            self.assertEqual(
                run_cmd([
                    sys.executable, str(SCRIPTS / "ingest_ugly_pptx.py"),
                    "--project", str(project), "--source", str(ugly_pptx),
                ]).returncode,
                0,
            )
            plan_path = project / "content" / "makeover" / "narrative-plan.json"
            plan_path.parent.mkdir(parents=True, exist_ok=True)
            plan_path.write_text(
                json.dumps({
                    "schema_version": "2.0",
                    "source_inventory_path": "evidence/source-inventory.json",
                    "core_thesis": "完整保留核心事实并通过结构重塑实现增长决策",
                    "target_audience_action": "批准年度增长预算",
                    "dropped_source_slides": [],
                    "dropped_facts": [],
                    "slides": [
                        {
                            "slide_id": "P01", "slide_key": "hero", "chapter_id": "CH01",
                            "claim": "2027 增长转型主航道",
                            "emotion_role": "hook_tension", "emotion_intensity": 4,
                            "layout_archetype": "hero_editorial",
                            "expression_object": "statement",
                            "visual_carrier": "bespoke_scene_plus_html",
                            "best_carrier": "整页品牌建筑质感主视觉＋核心主张",
                            "visual_hammer": "植萃建筑空间与主标题锚点",
                            "removal_test": "隐藏主视觉后无法在开篇建立高端植萃品牌身份认知",
                            "source_slides": ["S01"], "asset_ids": [], "table_ids": [], "fact_ids": [],
                        }
                    ],
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            res = run_cmd([sys.executable, str(SCRIPTS / "makeover_plan.py"), "validate", "--project", str(project)])
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("Source slide traceability gap", res.stdout)
            self.assertIn("Unaccounted numeric fact anchors", res.stdout)

    @unittest.skipUnless(HAVE_PPTX, "需要 python-pptx（含 lxml）和 Pillow")
    def test_export_animated_pptx_ooxml_autoplay(self) -> None:
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            png_dir = root / "png"
            vid_dir = root / "videos"
            png_dir.mkdir()
            vid_dir.mkdir()
            for sid, color in (("P01", (20, 40, 60)), ("P02", (240, 242, 245))):
                Image.new("RGB", (320, 180), color).save(png_dir / f"{sid}.png")
            # Minimal valid MP4 header bytes sufficient for python-pptx media packaging & OOXML autoplay test
            (vid_dir / "P01_1080p.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom")
            notes = root / "notes.md"
            notes.write_text("## P01 | Cover\nOpening note.\n## P02 | Body\nBody note.\n", encoding="utf-8")
            out_pptx = root / "animated.pptx"
            res = run_cmd([
                sys.executable, str(SCRIPTS / "export_animated_pptx.py"),
                "--png-dir", str(png_dir),
                "--videos-dir", str(vid_dir),
                "--notes", str(notes),
                "--out", str(out_pptx),
                "--verify",
            ])
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertIn("Verify PASS: slides=2, embedded_mp4=1, autoplay_slides=1", res.stdout)
            self.assertTrue(out_pptx.is_file())


if __name__ == "__main__":
    unittest.main()
