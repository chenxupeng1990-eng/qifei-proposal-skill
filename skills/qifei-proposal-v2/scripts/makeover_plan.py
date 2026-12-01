#!/usr/bin/env python3
"""Restructure an ingested ugly deck into a persuasive narrative, emotion curve,
and content-matched visual carrier plan (aligned with qifei-proposal-v2).

Subcommands:
  scaffold  Generate content/makeover/narrative-plan.json skeleton from source-inventory.json
  validate  Enforce 8 hard gates:
            1. Core thesis & audience decision
            2. Takeaway claim headlines (no weak labels)
            3. Non-flat emotion curve
            4. 100% source slide traceability
            5. Zero silent loss of numeric fact anchors
            6. Anti-monotony layout rhythm
            7. Logic-to-visual carrier gate (expression_object <-> visual_carrier matrix,
               concrete best_carrier, visual_hammer, non-decorative removal_test,
               statement/KV cap <= 35%, pure_typography cap <= 15%)
            8. Cross-page cognitive progression (belief_shift / next_tension on content slides)
  compile   Emit content/draft/proposal-draft.md, AGENTS.md, deck/deck-spec.json,
            content/chapters/*.md, content/speaker-notes.md, narrative-plan.md,
            and evidence/calibration-production-check.md template.
            Re-running compile never overwrites a generated file that was edited
            since the last compile (tracked in evidence/makeover/compile-manifest.json):
            the fresh version is written beside it as <name>.compiled<ext>.
            AGENTS.md keeps everything outside its makeover block. --force overwrites.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path


EMOTION_ROLES = (
    "hook_tension",
    "problem_pain",
    "insight_turn",
    "proof_authority",
    "solution_lift",
    "peak_vision",
    "decision_close",
)

LAYOUT_ARCHETYPES = (
    "hero_editorial",
    "chapter_divider",
    "big_metric_thesis",
    "split_asymmetric",
    "chart_funnel",
    "chart_combo",
    "price_tier_bars",
    "matrix_grid",
    "timeline_imc",
    "logo_wall",
    "full_bleed_breath",
    "closing_consensus",
)

# Exact 9 expression objects from qifei-proposal-v2 validate_design_loop.py
EXPRESSION_OBJECTS = (
    "data_evidence",
    "comparison",
    "trend",
    "process",
    "system",
    "scene",
    "mechanism",
    "work_artifact",
    "statement",
)

DOMINANT_TYPES = (
    "information_first",
    "design_first",
    "hybrid",
)

VISUAL_CARRIERS = (
    "bespoke_scene_plus_html",
    "hybrid_scene_chart",
    "data_chart_svg",
    "real_asset_showcase",
    "pure_typography",
)

# Hard content-to-carrier alignment map: prevents topic-illustration failure
# and card-box/pure-text degradation for data, scenes, mechanisms, and artifacts.
EXPRESSION_ALLOWED_CARRIERS: dict[str, set[str]] = {
    "data_evidence": {"data_chart_svg", "hybrid_scene_chart"},
    "comparison": {"data_chart_svg", "hybrid_scene_chart", "real_asset_showcase"},
    "trend": {"data_chart_svg", "hybrid_scene_chart"},
    "process": {"hybrid_scene_chart", "data_chart_svg", "bespoke_scene_plus_html"},
    "system": {"hybrid_scene_chart", "bespoke_scene_plus_html", "data_chart_svg"},
    "mechanism": {"hybrid_scene_chart", "bespoke_scene_plus_html", "data_chart_svg"},
    "scene": {"bespoke_scene_plus_html", "real_asset_showcase", "hybrid_scene_chart"},
    "work_artifact": {"real_asset_showcase", "hybrid_scene_chart", "bespoke_scene_plus_html"},
    "statement": {"bespoke_scene_plus_html", "real_asset_showcase", "pure_typography"},
}

WEAK_CLAIM_RE = re.compile(
    r"^(?:目录|概述|背景|简介|介绍|市场分析|行业分析|竞品分析|用户分析|产品介绍|渠道规划|"
    r"营销方案|预算|总结|谢谢|感谢|Q&A|Overview|Background|Summary|Agenda|Market Analysis|"
    r"Product|Channel|Marketing|Budget|Thank You)$",
    re.IGNORECASE,
)

# Catch hollow decorative removal_test answers that fail the removal test
HOLLOW_DECORATION_RE = re.compile(
    r"^(?:让画面更(?:好看|高级|美观|丰富|不单调)|增强(?:高级感|科技感|氛围感|视觉冲击)|"
    r"营造(?:高级|科技|商务)?氛围|装饰(?:页面|背景)|美化版面|"
    r"looks?\s+(?:better|premium|nice|modern)|adds?\s+(?:atmosphere|visual\s+appeal|vibe)|"
    r"pure(?:ly)?\s+decorative|make(?:s)?\s+it\s+less\s+boring)$",
    re.IGNORECASE,
)


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


MANIFEST_PATH = Path("evidence") / "makeover" / "compile-manifest.json"
AGENTS_BEGIN = "<!-- makeover:begin（由 makeover_plan.py compile 生成，块内勿手改） -->"
AGENTS_END = "<!-- makeover:end -->"


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class ProtectedWriter:
    """Write compiled files without clobbering edits made since the previous compile."""

    def __init__(self, project: Path, force: bool) -> None:
        self.project = project
        self.force = force
        path = project / MANIFEST_PATH
        self.manifest: dict[str, str] = load_json(path) if path.is_file() else {}
        self.kept: list[str] = []

    def _key(self, path: Path) -> str:
        return path.resolve().relative_to(self.project.resolve()).as_posix()

    def untouched(self, path: Path, current: str) -> bool:
        return self.force or self.manifest.get(self._key(path)) == _digest(current)

    def write(self, path: Path, text: str) -> bool:
        """Return True when the target now holds the fresh text."""
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_file():
            current = path.read_text(encoding="utf-8")
            if current == text:
                self.manifest[self._key(path)] = _digest(text)
                return True
            if not self.untouched(path, current):
                side = path.with_name(f"{path.stem}.compiled{path.suffix}")
                side.write_text(text, encoding="utf-8")
                self.kept.append(f"{self._key(path)} → {self._key(side)}")
                return False
        path.write_text(text, encoding="utf-8")
        self.manifest[self._key(path)] = _digest(text)
        return True

    def write_agents_block(self, path: Path, block: str) -> None:
        """Replace only the makeover block in AGENTS.md; template rules outside it stay."""
        wrapped = f"{AGENTS_BEGIN}\n{block.rstrip()}\n{AGENTS_END}"
        key = self._key(path) + "#makeover"
        current = path.read_text(encoding="utf-8") if path.is_file() else ""
        if "{{REQUIRED_AT_PROJECT_AGENTS:" in current and AGENTS_BEGIN not in current:
            # 还是 init 生成的未填模板：升维模式由本次编译生成项目规则，直接替换
            current = ""
        start, end = current.find(AGENTS_BEGIN), current.find(AGENTS_END)
        if start >= 0 and end > start:
            old = current[start:end + len(AGENTS_END)]
            if old != wrapped and not (self.force or self.manifest.get(key) == _digest(old)):
                side = path.with_name("AGENTS.makeover.compiled.md")
                side.write_text(wrapped + "\n", encoding="utf-8")
                self.kept.append(f"{self._key(path)}（makeover 块） → {self._key(side)}")
                return
            new = current[:start] + wrapped + current[end + len(AGENTS_END):]
        else:
            new = (current.rstrip() + "\n\n" if current.strip() else "") + wrapped + "\n"
        path.write_text(new, encoding="utf-8")
        self.manifest[key] = _digest(wrapped)

    def save(self) -> None:
        path = self.project / MANIFEST_PATH
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def scaffold_plan(project: Path, out_path: Path) -> int:
    inv_path = project / "evidence" / "source-inventory.json"
    if not inv_path.is_file():
        print(f"ERROR: missing {inv_path}; run scripts/ingest_ugly_pptx.py first", file=sys.stderr)
        return 1
    inv = load_json(inv_path)
    default_layouts = [
        "hero_editorial",
        "big_metric_thesis",
        "split_asymmetric",
        "chart_funnel",
        "matrix_grid",
        "timeline_imc",
        "full_bleed_breath",
        "closing_consensus",
    ]
    slides_skeleton = []
    total = len(inv.get("slides") or [])
    for idx, src in enumerate(inv.get("slides") or [], start=1):
        sid = f"P{idx:02d}"
        s_src = src["source_slide_id"]
        is_edge = idx in (1, total)
        role = "hook_tension" if idx == 1 else ("decision_close" if idx == total else "proof_authority")
        intensity = 4 if is_edge else 3
        layout = "hero_editorial" if idx == 1 else (
            "closing_consensus" if idx == total else default_layouts[(idx - 1) % (len(default_layouts) - 2) + 1]
        )
        has_tables = bool(src.get("table_ids"))
        has_assets = bool(src.get("asset_ids"))
        if is_edge:
            expr = "statement"
            carrier = "bespoke_scene_plus_html"
            dom = "design_first"
        elif has_tables:
            expr = "data_evidence"
            carrier = "data_chart_svg"
            dom = "information_first"
        elif has_assets:
            expr = "scene"
            carrier = "real_asset_showcase"
            dom = "hybrid"
        else:
            expr = "mechanism"
            carrier = "hybrid_scene_chart"
            dom = "hybrid"

        slides_skeleton.append({
            "slide_id": sid,
            "slide_key": f"slide_{idx:02d}",
            "chapter_id": "CH01",
            "chapter_title": "待重塑章节",
            "claim": src.get("title") or f"待提炼观点句（原 {s_src}）",
            "subtitle": "",
            "on_screen_points": [],
            "demoted_to_notes": [],
            "emotion_role": role,
            "emotion_intensity": intensity,
            "layout_archetype": layout,
            "expression_object": expr,
            "dominant_type": dom,
            "visual_carrier": carrier,
            "best_carrier": "",
            "source_visual_logic": "",
            "visual_hammer": "",
            "removal_test": "",
            "belief_shift": "",
            "next_tension": "",
            "source_slides": [s_src],
            "asset_ids": list(src.get("asset_ids") or []),
            "table_ids": list(src.get("table_ids") or []),
            "fact_ids": [],
            "visual_note": "",
        })

    plan = {
        "schema_version": "2.0",
        "source_inventory_path": "evidence/source-inventory.json",
        "core_thesis": "",
        "target_audience_action": "",
        "narrative_arc": "冲突/痛点 → 核心洞察转折 → 证据与方案升维 → 决策收官",
        "dropped_source_slides": [],
        "dropped_facts": [],
        "slides": slides_skeleton,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Scaffolded v2 narrative & carrier plan ({len(slides_skeleton)} slide(s)) → {out_path}")
    return 0


def validate_plan_data(project: Path, plan: dict) -> list[str]:
    errors: list[str] = []
    inv_rel = str(plan.get("source_inventory_path") or "evidence/source-inventory.json")
    inv_path = (project / inv_rel).resolve()
    if not inv_path.is_file():
        return [f"Missing source inventory: {inv_rel}"]
    inv = load_json(inv_path)

    # 1. Core thesis & audience decision
    thesis = str(plan.get("core_thesis") or "").strip()
    action = str(plan.get("target_audience_action") or "").strip()
    if len(thesis) < 8:
        errors.append("core_thesis must state a concrete persuasive thesis (at least 8 characters)")
    if len(action) < 4:
        errors.append("target_audience_action must specify what decision the audience should make")

    slides = [s for s in (plan.get("slides") or []) if isinstance(s, dict)]
    if not slides:
        return errors + ["slides must contain at least one restructured slide"]

    seen_sids: set[str] = set()
    seen_keys: set[str] = set()
    covered_sources: set[str] = set()
    covered_facts: set[str] = set()
    valid_assets = {a["asset_id"] for a in (inv.get("images") or [])}
    valid_tables = {t["table_id"] for t in (inv.get("tables") or [])}

    intensities: list[int] = []
    roles: list[str] = []
    prev_layout: str | None = None
    statement_count = 0
    pure_text_count = 0
    tiers_declared: list[str] = []
    valid_tiers = ("T1", "T2", "T3")

    for idx, s in enumerate(slides, start=1):
        sid = str(s.get("slide_id") or "").strip()
        skey = str(s.get("slide_key") or "").strip()
        claim = str(s.get("claim") or "").strip()
        role = str(s.get("emotion_role") or "").strip()
        intensity = s.get("emotion_intensity")
        layout = str(s.get("layout_archetype") or "").strip()
        expr = str(s.get("expression_object") or "").strip()
        dom = str(s.get("dominant_type") or "").strip()
        vc = str(s.get("visual_carrier") or "").strip()
        best_carrier = str(s.get("best_carrier") or "").strip()
        visual_hammer = str(s.get("visual_hammer") or "").strip()
        removal_test = str(s.get("removal_test") or "").strip()

        if not sid:
            errors.append(f"slides[{idx}]: missing slide_id")
        elif sid in seen_sids:
            errors.append(f"Duplicate slide_id: {sid}")
        seen_sids.add(sid)

        if not skey:
            errors.append(f"{sid or idx}: missing semantic slide_key")
        elif skey in seen_keys:
            errors.append(f"Duplicate slide_key: {skey}")
        seen_keys.add(skey)

        if not claim:
            errors.append(f"{sid}: missing claim headline")
        elif idx not in (1, len(slides)) and WEAK_CLAIM_RE.match(claim):
            errors.append(f"{sid}: claim '{claim}' is a weak label, not a takeaway thesis")

        if role not in EMOTION_ROLES:
            errors.append(f"{sid}: emotion_role '{role}' must be one of {', '.join(EMOTION_ROLES)}")
        else:
            roles.append(role)

        if not isinstance(intensity, int) or not (1 <= intensity <= 5):
            errors.append(f"{sid}: emotion_intensity must be integer 1..5")
        else:
            intensities.append(intensity)

        if layout not in LAYOUT_ARCHETYPES:
            errors.append(f"{sid}: layout_archetype '{layout}' must be one of {', '.join(LAYOUT_ARCHETYPES)}")
        else:
            if prev_layout and layout == prev_layout and layout != "chapter_divider":
                errors.append(
                    f"{sid}: repeats layout_archetype '{layout}' consecutively with previous slide (anti-monotony rule)"
                )
            prev_layout = layout

        # Gate 7: Logic-to-Visual Carrier Alignment (aligned with qifei-proposal-v2)
        if expr not in EXPRESSION_OBJECTS:
            errors.append(
                f"{sid}: expression_object '{expr}' is required and must be one of {', '.join(EXPRESSION_OBJECTS)}"
            )
        else:
            if expr == "statement":
                statement_count += 1

        if dom and dom not in DOMINANT_TYPES:
            errors.append(f"{sid}: dominant_type '{dom}' must be one of {', '.join(DOMINANT_TYPES)}")

        if vc not in VISUAL_CARRIERS:
            errors.append(
                f"{sid}: visual_carrier '{vc}' is required and must be one of {', '.join(VISUAL_CARRIERS)}"
            )
        else:
            if vc == "pure_typography":
                pure_text_count += 1
            if expr in EXPRESSION_ALLOWED_CARRIERS and vc not in EXPRESSION_ALLOWED_CARRIERS[expr]:
                allowed = ", ".join(sorted(EXPRESSION_ALLOWED_CARRIERS[expr]))
                errors.append(
                    f"{sid}: carrier mismatch — expression_object '{expr}' cannot degrade to '{vc}'; "
                    f"choose one of [{allowed}]"
                )

        vtier = str(s.get("visual_tier") or "").strip().upper()
        if vtier:
            if vtier not in valid_tiers:
                errors.append(f"{sid}: visual_tier '{vtier}' must be one of {', '.join(valid_tiers)}")
            else:
                tiers_declared.append(vtier)

        if len(best_carrier) < 6:
            errors.append(
                f"{sid}: best_carrier must concretely describe the chosen presentation carrier "
                "(e.g. '3-stage growth area chart with inflection callouts', not empty or generic)"
            )
        if len(visual_hammer) < 4:
            errors.append(f"{sid}: visual_hammer must name the single first-glance visual focus")
        if HOLLOW_DECORATION_RE.match(removal_test):
            errors.append(
                f"{sid}: removal_test '{removal_test}' is purely decorative (fails removal test); "
                "redesign carrier so it carries essential meaning"
            )
        elif len(removal_test) < 8:
            errors.append(
                f"{sid}: removal_test must state what comprehension, contrast, or mechanism is lost "
                "if the carrier is hidden"
            )

        # Gate 8: Cognitive progression & reading-load guardrail (on non-divider body slides)
        is_body = idx not in (1, len(slides)) and layout != "chapter_divider"
        if is_body and str(plan.get("schema_version") or "1.0") >= "2.0":
            if len(str(s.get("belief_shift") or "").strip()) < 6:
                errors.append(f"{sid}: belief_shift is required on body slides to verify cognitive progression")
            pts_text = " ".join(str(x) for x in (s.get("on_screen_points") or []))
            en_w = len(re.findall(r"[A-Za-z0-9¥$€%]+", pts_text))
            cjk_c = len(re.findall(r"[\u4e00-\u9fff]", pts_text))
            if (en_w + cjk_c) > 120:
                errors.append(
                    f"{sid}: on_screen_points too dense ({en_w + cjk_c} words/chars > 120); "
                    "compress on-screen text and demote detail to demoted_to_notes to avoid increasing reading pressure"
                )

        for src_id in s.get("source_slides") or []:
            covered_sources.add(str(src_id).strip())
        for fid in (s.get("fact_ids") or []) + (s.get("notes_fact_ids") or []):
            covered_facts.add(str(fid).strip())
        for aid in s.get("asset_ids") or []:
            if aid not in valid_assets:
                errors.append(f"{sid}: references unregistered asset_id '{aid}'")
        for tid in s.get("table_ids") or []:
            if tid not in valid_tables:
                errors.append(f"{sid}: references unregistered table_id '{tid}'")

    # 2. Emotion curve non-flatness gate (for decks >= 4 slides)
    if len(slides) >= 4 and intensities:
        if len(set(roles)) < 2:
            errors.append("emotion_curve: deck must use at least 2 distinct emotion_role values")
        if (max(intensities) - min(intensities)) < 2:
            errors.append(
                f"emotion_curve: flat intensity range ({min(intensities)}..{max(intensities)}); "
                "restructure pacing so emotional intensity spans at least 2 levels (e.g. 2 to 4/5)"
            )
        if not any(r in {"insight_turn", "peak_vision", "decision_close"} for r in roles):
            errors.append(
                "emotion_curve: deck needs at least one turning point or peak (insight_turn / peak_vision / decision_close)"
            )

    # 3. 100% source slide traceability
    dropped_slides: set[str] = set()
    for item in plan.get("dropped_source_slides") or []:
        if isinstance(item, dict):
            dsid = str(item.get("source_slide_id") or "").strip()
            reason = str(item.get("reason") or "").strip()
            if dsid:
                if not reason:
                    errors.append(f"dropped_source_slides[{dsid}]: must explain why this source slide is dropped")
                dropped_slides.add(dsid)
    all_source_ids = [s["source_slide_id"] for s in (inv.get("slides") or [])]
    missing_sources = [sid for sid in all_source_ids if sid not in covered_sources and sid not in dropped_slides]
    if missing_sources:
        errors.append(
            f"Source slide traceability gap: {', '.join(missing_sources)} not mapped in slides[].source_slides or dropped_source_slides[]"
        )

    # 4. Fact-anchor zero-silent-loss audit
    dropped_facts: set[str] = set()
    for item in plan.get("dropped_facts") or []:
        if isinstance(item, dict):
            dfid = str(item.get("fact_id") or "").strip()
            reason = str(item.get("reason") or "").strip()
            if dfid:
                if not reason:
                    errors.append(f"dropped_facts[{dfid}]: must include a reason")
                dropped_facts.add(dfid)
    all_fact_ids = [f["fact_id"] for f in (inv.get("fact_anchors") or [])]
    missing_facts = [fid for fid in all_fact_ids if fid not in covered_facts and fid not in dropped_facts]
    if missing_facts:
        errors.append(
            f"Unaccounted numeric fact anchors ({len(missing_facts)}): {', '.join(missing_facts[:10])}"
            + (" ..." if len(missing_facts) > 10 else "")
        )

    # 5. Deck-level anti-card-box & anti-poster-flood ratios
    if len(slides) >= 4 and (pure_text_count / len(slides)) > 0.15:
        errors.append(
            f"visual_carrier: pure_typography slides ({pure_text_count}/{len(slides)}) exceed 15% limit; "
            "align with qifei-proposal-v2 image+HTML & data-visualization standards instead of plain card boxes"
        )
    if len(slides) >= 6 and (statement_count / len(slides)) > 0.35:
        errors.append(
            f"expression_object: 'statement' KV slides ({statement_count}/{len(slides)}) exceed 35% cap; "
            "convert body slides into concrete data_evidence/comparison/process/scene/mechanism/work_artifact carriers"
        )
    if tiers_declared and len(slides) >= 8 and "T3" not in tiers_declared:
        errors.append(
            "visual_tier: decks with >=8 slides declaring visual_tier must include at least one T3 showstopper hero slide "
            "(20%-25% target) to avoid flat templated layouts"
        )

    return errors


def render_emotion_markdown(plan: dict) -> str:
    lines = [
        "# 叙事框架、情绪曲线与最佳呈现载体方案",
        "",
        f"- **总核心论点**：{plan.get('core_thesis', '')}",
        f"- **目标决策动作**：{plan.get('target_audience_action', '')}",
        f"- **叙事主弧线**：{plan.get('narrative_arc', '')}",
        "",
        "## 逐页情绪曲线与载体映射",
        "",
        "| 页码 | 章节 | 结论主标题 | 情绪角色 | 强度 | 表达对象 | 最佳呈现载体 | 视觉锤 | 原稿追溯 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for s in plan.get("slides") or []:
        bar = "●" * int(s.get("emotion_intensity", 3)) + "○" * (5 - int(s.get("emotion_intensity", 3)))
        srcs = ", ".join(s.get("source_slides") or []) or "新增过渡"
        claim = str(s.get("claim") or "").replace("|", "\\|")
        bc = str(s.get("best_carrier") or "").replace("|", "\\|")
        vh = str(s.get("visual_hammer") or "").replace("|", "\\|")
        lines.append(
            f"| {s['slide_id']} | {s.get('chapter_id', '')} | {claim} | "
            f"`{s['emotion_role']}` | {bar} ({s['emotion_intensity']}) | "
            f"`{s.get('expression_object', '')}` | {bc} | {vh} | {srcs} |"
        )
    if plan.get("dropped_source_slides"):
        lines.extend(["", "## 经确认精简/合并的原稿页", ""])
        for d in plan["dropped_source_slides"]:
            lines.append(f"- `{d.get('source_slide_id')}`：{d.get('reason')}")
    return "\n".join(lines) + "\n"


def render_calibration_check_seed(slides: list[dict]) -> str:
    """Seed evidence/calibration-production-check.md aligned with original qifei-proposal-v2."""
    lines = [
        "# 设计语言校准与最佳载体核验表（Lite 对齐原版门禁）",
        "",
        "> 校准页即正式生产母版。每类代表页必须完整填写「核心内容 / 表达载体 / 排版理由」三列，"
        "并通过 `check_palette_taste.py` 配色反 AI 感审计后方可进入批量生产。",
        "",
        "| 样张类型 / 代表页 | 核心内容 | 表达载体 | 排版理由 | 移除测试结论 |",
        "|---|---|---|---|---|",
    ]
    picked: list[dict] = []
    seen_expr: set[str] = set()
    for s in slides:
        expr = str(s.get("expression_object") or "")
        if s["slide_id"] in {slides[0]["slide_id"], slides[-1]["slide_id"]} or expr not in seen_expr:
            picked.append(s)
            seen_expr.add(expr)
        if len(picked) >= 6:
            break
    for s in picked:
        claim = str(s.get("claim") or "").replace("|", "\\|")
        bc = str(s.get("best_carrier") or "").replace("|", "\\|")
        rt = str(s.get("removal_test") or "").replace("|", "\\|")
        lines.append(
            f"| `{s['slide_id']}`（`{s.get('expression_object', '')}` / `{s.get('layout_archetype', '')}`） | "
            f"{claim} | {bc}（`{s.get('visual_carrier', '')}`） | 待校准样张定稿后补充具体排版理由 | {rt} |"
        )
    return "\n".join(lines) + "\n"


def compile_plan(project: Path, plan_path: Path, force: bool = False) -> int:
    plan = load_json(plan_path)
    writer = ProtectedWriter(project, force)
    errors = validate_plan_data(project, plan)
    if errors:
        print("Cannot compile: narrative plan failed validation:")
        for e in errors:
            print(f"- {e}")
        return 1

    inv = load_json(project / str(plan.get("source_inventory_path") or "evidence/source-inventory.json"))
    slide_json_map = {s["source_slide_id"]: project / s["slide_json_path"] for s in (inv.get("slides") or [])}
    fact_map = {f["fact_id"]: f for f in (inv.get("fact_anchors") or [])}

    slides = plan["slides"]
    chapters_order: list[str] = []
    chapters_slides: dict[str, list[dict]] = {}
    deck_slides: list[dict] = []
    notes_lines: list[str] = ["# 演讲讲稿（含原稿下沉细节）", ""]

    for s in slides:
        ch_id = str(s.get("chapter_id") or "CH01").strip()
        if ch_id not in chapters_slides:
            chapters_order.append(ch_id)
            chapters_slides[ch_id] = []
        chapters_slides[ch_id].append(s)

        deck_slides.append({
            "slide_id": s["slide_id"],
            "slide_key": s["slide_key"],
            "chapter_id": ch_id,
            "title": s["claim"],
            "subtitle": s.get("subtitle") or "",
            "on_screen_points": s.get("on_screen_points") or [],
            "emotion_role": s["emotion_role"],
            "emotion_intensity": s["emotion_intensity"],
            "layout_archetype": s["layout_archetype"],
            "expression_object": s["expression_object"],
            "dominant_type": s.get("dominant_type") or "hybrid",
            "visual_carrier": s["visual_carrier"],
            "best_carrier": s["best_carrier"],
            "visual_hammer": s["visual_hammer"],
            "removal_test": s["removal_test"],
            "belief_shift": s.get("belief_shift") or "",
            "next_tension": s.get("next_tension") or "",
            "source_slides": s.get("source_slides") or [],
            "asset_ids": s.get("asset_ids") or [],
            "table_ids": s.get("table_ids") or [],
            "fact_ids": s.get("fact_ids") or [],
        })

        notes_lines.append(f"## {s['slide_id']} | {s['claim']}")
        notes_lines.append(
            f"- 情绪定位：`{s['emotion_role']}`（强度 {s['emotion_intensity']}/5）｜表达对象：`{s['expression_object']}`"
        )
        if s.get("belief_shift"):
            notes_lines.append(f"- **认知跃迁**：{s['belief_shift']}")
        if s.get("next_tension"):
            notes_lines.append(f"- **引向下一页**：{s['next_tension']}")
        if s.get("demoted_to_notes"):
            notes_lines.append("- **下沉保留细节**：")
            for item in s["demoted_to_notes"]:
                notes_lines.append(f"  - {item}")
        for src_id in s.get("source_slides") or []:
            sp = slide_json_map.get(src_id)
            if sp and sp.is_file():
                sdata = load_json(sp)
                if sdata.get("notes"):
                    notes_lines.append(f"- **原稿 {src_id} 备注**：{sdata['notes']}")
                if not s.get("demoted_to_notes") and sdata.get("body"):
                    excerpt = " / ".join(sdata["body"][:4])
                    notes_lines.append(f"- **原稿 {src_id} 支撑要点**：{excerpt}")
        if s.get("fact_ids"):
            facts_str = "；".join(
                f"{fid}={fact_map[fid]['value']}" for fid in s["fact_ids"] if fid in fact_map
            )
            if facts_str:
                notes_lines.append(f"- **核对数字锚点**：{facts_str}")
        notes_lines.append("")

    # Write deck/deck-spec.json
    deck_spec_path = project / "deck" / "deck-spec.json"
    writer.write(
        deck_spec_path,
        json.dumps(
            {
                "schema_version": "2.0",
                "mode": "deck_makeover",
                "core_thesis": plan["core_thesis"],
                "slides": deck_slides,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
    )

    # Write per-chapter markdown under content/chapters/
    chapters_dir = project / "content" / "chapters"
    chapters_dir.mkdir(parents=True, exist_ok=True)
    state_chapters = []
    prior_state_path = project / "project-state.json"
    prior_chapters = {
        str(c.get("chapter_id")): c
        for c in ((load_json(prior_state_path).get("chapters") or []) if prior_state_path.is_file() else [])
        if isinstance(c, dict)
    }
    for ch_id in chapters_order:
        ch_slides = chapters_slides[ch_id]
        ch_title = ch_slides[0].get("chapter_title") or ch_id
        ch_file = chapters_dir / f"{ch_id}.md"
        ch_lines = [f"# {ch_id}｜{ch_title}", ""]
        for s in ch_slides:
            ch_lines.append(f"## {s['slide_id']}（`{s['slide_key']}`）｜{s['claim']}")
            ch_lines.append(
                f"- 表达对象：`{s['expression_object']}`｜最佳载体：{s['best_carrier']}（`{s['visual_carrier']}`）"
            )
            ch_lines.append(
                f"- 视觉锤：{s['visual_hammer']}｜移除测试：{s['removal_test']}"
            )
            ch_lines.append(
                f"- 版式：`{s['layout_archetype']}`｜情绪：`{s['emotion_role']}`({s['emotion_intensity']}/5)｜原稿：{', '.join(s.get('source_slides') or [])}"
            )
            if s.get("belief_shift"):
                ch_lines.append(f"- 认知跃迁：{s['belief_shift']}")
            if s.get("subtitle"):
                ch_lines.append(f"- 副标题：{s['subtitle']}")
            for pt in s.get("on_screen_points") or []:
                ch_lines.append(f"  - {pt}")
            if s.get("asset_ids"):
                ch_lines.append(f"- 绑定资产：{', '.join(s['asset_ids'])}")
            ch_lines.append("")
        before = ch_file.read_text(encoding="utf-8") if ch_file.is_file() else None
        fresh = writer.write(ch_file, "\n".join(ch_lines))
        after = ch_file.read_text(encoding="utf-8")
        record = {
            "chapter_id": ch_id,
            "source_path": ch_file.relative_to(project).as_posix(),
            "manuscript_confirmed": False,
            "confirmation_record_id": None,
            "slides": [s["slide_id"] for s in ch_slides],
            "design_loop_passed": False,
            "design_loop_report": None,
            "design_loop_record_id": None,
        }
        # 章节正文没变（或手改稿被保留）时，沿用已有的确认与设计闭环记录
        prior = prior_chapters.get(ch_id)
        if prior and (before == after or not fresh) and prior.get("slides") == record["slides"]:
            record.update({k: prior[k] for k in record if k in prior and k not in ("chapter_id", "source_path", "slides")})
        state_chapters.append(record)

    # Write content/speaker-notes.md, narrative-plan.md & calibration check seed
    notes_path = project / "content" / "speaker-notes.md"
    writer.write(notes_path, "\n".join(notes_lines))

    md_plan_path = plan_path.with_suffix(".md")
    writer.write(md_plan_path, render_emotion_markdown(plan))

    cal_check_path = project / "evidence" / "calibration-production-check.md"
    cal_check_path.parent.mkdir(parents=True, exist_ok=True)
    if not cal_check_path.is_file():
        cal_check_path.write_text(render_calibration_check_seed(slides), encoding="utf-8")

    # Restore structured master draft (content/draft/proposal-draft.md)
    state_path = project / "project-state.json"
    state = load_json(state_path) if state_path.is_file() else {}
    proj_name = str(state.get("project_name") or project.name)
    draft_lines = [
        f"<title>{proj_name}</title>",
        "",
        f"> 总核心论点：{plan['core_thesis']}",
        f"> 目标决策动作：{plan['target_audience_action']}",
        f"> 叙事主弧线：{plan.get('narrative_arc', '')}",
        "",
    ]
    for ch_id in chapters_order:
        ch_slides = chapters_slides[ch_id]
        ch_title = ch_slides[0].get("chapter_title") or ch_id
        draft_lines.extend([f"## {ch_id}｜{ch_title}", ""])
        for s in ch_slides:
            draft_lines.append(f"### {s['slide_id']}｜{s['claim']}")
            draft_lines.append(
                f"- **表达对象**：`{s['expression_object']}`｜**最佳呈现载体**：{s['best_carrier']}（`{s['visual_carrier']}`）"
            )
            draft_lines.append(f"- **视觉锤**：{s['visual_hammer']}｜**移除测试**：{s['removal_test']}")
            draft_lines.append(
                f"- **语义键**：`{s['slide_key']}`｜**版式骨架**：`{s['layout_archetype']}`｜**情绪定位**：`{s['emotion_role']}` ({s['emotion_intensity']}/5)"
            )
            if s.get("belief_shift"):
                draft_lines.append(f"- **认知跃迁**：{s['belief_shift']}")
            if s.get("next_tension"):
                draft_lines.append(f"- **引向下一页**：{s['next_tension']}")
            if s.get("subtitle"):
                draft_lines.append(f"- **副标题**：{s['subtitle']}")
            if s.get("on_screen_points"):
                draft_lines.append("- **上屏要点**：")
                for pt in s["on_screen_points"]:
                    draft_lines.append(f"  - {pt}")
            if s.get("source_slides"):
                draft_lines.append(f"- **原稿追溯**：{', '.join(s['source_slides'])}")
            if s.get("asset_ids"):
                draft_lines.append(f"- **已登记图资产**：{', '.join(s['asset_ids'])}")
            if s.get("table_ids"):
                draft_lines.append(f"- **已登记表格/数据**：{', '.join(s['table_ids'])}")
            draft_lines.append("")
    draft_path = project / "content" / "draft" / "proposal-draft.md"
    writer.write(draft_path, "\n".join(draft_lines))

    # Generate project-specific AGENTS.md anchoring narrative, carriers, anti-AI-slop rules & assets
    agents_lines = [
        f"## {proj_name}｜升维重塑执行锚点（Lite Makeover v2）",
        "",
        f"- **项目 ID**：`{state.get('project_id', project.name)}`",
        f"- **Proposal Owner**：{state.get('proposal_owner', '')}",
        f"- **任务模式**：`deck_makeover`（Lite 升维重塑：快定母稿 + 最佳载体匹配 + 反 AI 廉价感定制视觉）",
        f"- **原稿总账**：`evidence/source-inventory.json`（{inv['counts']['slides']} 页 / {inv['counts']['images']} 图 / {inv['counts']['tables_and_charts']} 表 / {inv['counts']['fact_anchors']} 数字锚点）",
        f"- **结构化还原母稿**：`content/draft/proposal-draft.md`",
        "",
        "### 1. 叙事主轴与目标决策",
        "",
        f"- **总核心论点**：{plan['core_thesis']}",
        f"- **目标决策动作**：{plan['target_audience_action']}",
        f"- **叙事主弧线**：{plan.get('narrative_arc', '')}",
        "",
        "### 2. 防长上下文崩塌、配色反 AI 感与最佳载体铁律",
        "",
        "- 读取原稿内容时只按需打开单页 `evidence/makeover/slides/Sxx.json`，严禁把整份原稿全文一次性塞进对话。",
        "- 产品包装、Logo 与硬数字以 `evidence/source-inventory.json` 已登记的 `SRC-IMG-*` / `SRC-TBL-*` / `SRC-FACT-*` 为唯一真源，严禁篡改或凭空重画。",
        "- **严禁套用预设固定风格模板**，也**严禁使用黑底+蓝青×亮橙/发光线条的 AI 廉价配色**：坚持单一克制实体颜料强调色 + 浅底编辑呼吸与深色高潮节奏反差，出图前必须跑 `scripts/check_palette_taste.py`。",
        "- **先匹配表达对象选最佳载体，再动工视觉**：数据走比例图表、场景走真实实景/分镜、流程/机制走空间路径与架构图、执行物走真实工作件样张；不同内容页不共用同一张通用氛围底图。",
        "",
        "### 3. 情绪曲线与逐页载体清单",
        "",
    ]
    for s in slides:
        agents_lines.append(
            f"- `{s['slide_id']}`（`{s['slide_key']}` / {s.get('chapter_id', 'CH01')}）：{s['claim']} "
            f"[表达 `{s['expression_object']}` ｜ 载体 `{s['best_carrier']}` ｜ 情绪 `{s['emotion_role']}` {s['emotion_intensity']}/5]"
        )
    writer.write_agents_block(project / "AGENTS.md", "\n".join(agents_lines))
    writer.save()

    # Register in project-state.json
    if state_path.is_file():
        mk = dict(state.get("makeover") or {})
        mk["narrative_plan_path"] = plan_path.resolve().relative_to(project.resolve()).as_posix()
        mk["restored_draft_path"] = "content/draft/proposal-draft.md"
        state["makeover"] = mk
        state["chapters"] = state_chapters
        state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if writer.kept:
        print("Kept edited files (fresh output written beside them; rerun with --force to overwrite):")
        for item in writer.kept:
            print(f"- {item}")
    print(
        f"Compiled narrative & carrier plan: {len(deck_slides)} slide(s), {len(chapters_order)} chapter(s) "
        f"→ proposal-draft.md, AGENTS.md, deck-spec.json, calibration-production-check.md & speaker-notes.md"
    )
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("scaffold", "validate", "compile"):
        p = sub.add_parser(name)
        p.add_argument("--project", required=True, help="Proposal project directory")
        p.add_argument(
            "--plan",
            default="content/makeover/narrative-plan.json",
            help="Narrative plan JSON path (project-relative or absolute)",
        )
        if name == "compile":
            p.add_argument("--force", action="store_true", help="Overwrite generated files even if edited since the last compile")
    return parser.parse_args()


def main() -> int:
    for stream in (sys.stdout, sys.stderr):  # Windows 旧控制台打印中文不报错
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = parse_args()
    project = Path(args.project).expanduser().resolve()
    plan_path = Path(args.plan)
    if not plan_path.is_absolute():
        plan_path = (project / plan_path).resolve()

    if args.cmd == "scaffold":
        return scaffold_plan(project, plan_path)
    if args.cmd == "validate":
        if not plan_path.is_file():
            print(f"ERROR: narrative plan not found: {plan_path}", file=sys.stderr)
            return 1
        errors = validate_plan_data(project, load_json(plan_path))
        if errors:
            print("Narrative plan validation failed:")
            for e in errors:
                print(f"- {e}")
            return 1
        print(f"Narrative plan PASS: {plan_path}")
        return 0
    if args.cmd == "compile":
        if not plan_path.is_file():
            print(f"ERROR: narrative plan not found: {plan_path}", file=sys.stderr)
            return 1
        return compile_plan(project, plan_path, force=args.force)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
