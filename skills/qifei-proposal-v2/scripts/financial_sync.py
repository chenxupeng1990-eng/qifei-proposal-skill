#!/usr/bin/env python3
"""Single-source financial model compiler for Qifei proposals.

Reads one canonical JSON model (e.g. content/financial-model.json), deterministically
computes VAT tax-included share (vat / (1 + vat)), GP1, GP2, GP3, and EBT across channels,
and emits synchronized outputs from the exact same numbers:
  1. Computed JSON (--out-json, default content/financial-computed.json)
  2. 3-column GP funnel HTML/SVG fragment (--out-html, via chart_components.py)
  3. Speaker notes financial summary block (--out-notes)
  4. Live-formula Excel workbook (--out-excel, requires openpyxl)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from chart_components import fmt_pct, render_gp_funnel_3col  # noqa: E402


def pct(rate: float) -> float:
    return round(float(rate) * 100.0, 2)


def compute_model(model: dict) -> dict:
    """Compute channel P&L metrics deterministically from a single financial-model.json."""
    vat_statutory = float(model.get("vat_statutory_rate", 0.13))
    vat_included_rate = vat_statutory / (1.0 + vat_statutory) if vat_statutory > 0 else 0.0
    default_supply = float(model.get("supply_discount_rate", 0.30))
    default_hr = float(model.get("backoffice_hr_rate", 0.0))

    computed_channels: list[dict] = []
    for idx, ch in enumerate(model.get("channels") or [], start=1):
        cid = str(ch.get("id") or f"channel_{idx}")
        sale_disc = float(ch.get("sale_discount_rate", 1.0))
        supply_rate = float(ch.get("supply_discount_rate", default_supply))
        fee_on_net = bool(ch.get("fee_on_net_revenue", False))
        scale = sale_disc if fee_on_net else 1.0

        gross_rrp = 100.0
        price_discount = round((1.0 - sale_disc) * 100.0, 2)
        net_revenue = round(sale_disc * 100.0, 2)
        cogs = round(supply_rate * 100.0, 2)
        gp1 = round(net_revenue - cogs, 2)

        platform_fee = round(float(ch.get("platform_fee_rate", 0.0)) * scale * 100.0, 2)
        logistics = round(float(ch.get("logistics_rate", 0.0)) * scale * 100.0, 2)
        apply_vat = bool(ch.get("apply_vat", True))
        if ch.get("tax_loss_override") is not None:
            vat_share = 0.0
            customs_loss = 0.0
            tax_total = round(float(ch["tax_loss_override"]) * scale * 100.0, 2)
        else:
            vat_share = round(vat_included_rate * scale * 100.0, 2) if apply_vat else 0.0
            customs_loss = round(float(ch.get("customs_loss_rate", 0.0)) * scale * 100.0, 2)
            tax_total = round(vat_share + customs_loss, 2)

        fixed_fulfillment = round(platform_fee + logistics + tax_total, 2)
        gp2 = round(gp1 - fixed_fulfillment, 2)

        commission = round(float(ch.get("commission_rate", 0.0)) * scale * 100.0, 2)
        marketing = round(float(ch.get("marketing_rate", 0.0)) * scale * 100.0, 2)
        display_prop_training = round(float(ch.get("display_prop_training_rate", 0.0)) * scale * 100.0, 2)
        channel_variable = round(commission + marketing + display_prop_training, 2)

        gp3 = round(gp2 - channel_variable, 2)
        hr_rate = round(float(ch.get("backoffice_hr_rate", default_hr)) * 100.0, 2)
        ebt = round(gp3 - hr_rate, 2)

        breakdown: list[dict] = []
        if price_discount > 0:
            breakdown.append({
                "label": f"成交折让（{sale_disc * 10:.1f}折售卖）",
                "label_en": f"Price Discount ({sale_disc * 100:.0f}% realized)",
                "pct": -price_discount,
                "display": fmt_pct(-price_discount, signed=True),
            })
        breakdown.append({
            "label": f"直接进货成本（{supply_rate * 10:.1f}折供货）",
            "label_en": f"Direct COGS ({supply_rate * 100:.0f}% of RRP)",
            "pct": -cogs,
            "display": fmt_pct(-cogs, signed=True),
        })
        if fixed_fulfillment > 0:
            detail_zh_parts = []
            detail_en_parts = []
            if platform_fee > 0:
                detail_zh_parts.append(f"扣点 {platform_fee:.1f}%")
                detail_en_parts.append(f"Platform {platform_fee:.1f}%")
            if logistics > 0:
                detail_zh_parts.append(f"物流 {logistics:.1f}%")
                detail_en_parts.append(f"Logistics {logistics:.1f}%")
            if vat_share > 0:
                detail_zh_parts.append(f"增值税 {vat_share:.1f}%[含税折算]")
                detail_en_parts.append(f"VAT {vat_share:.1f}%[incl.]")
            if customs_loss > 0:
                detail_zh_parts.append(f"关税退损 {customs_loss:.1f}%")
                detail_en_parts.append(f"Duty/Loss {customs_loss:.1f}%")
            if not detail_zh_parts and tax_total > 0:
                detail_zh_parts.append(f"税损 {tax_total:.1f}%")
                detail_en_parts.append(f"Tax/Loss {tax_total:.1f}%")
            breakdown.append({
                "label": f"固定履约（{' + '.join(detail_zh_parts)}）",
                "label_en": f"Fulfillment ({' + '.join(detail_en_parts)})",
                "pct": -fixed_fulfillment,
                "display": fmt_pct(-fixed_fulfillment, signed=True),
            })
        if channel_variable > 0:
            var_zh, var_en = [], []
            if commission > 0:
                var_zh.append(f"佣金 {commission:.1f}%")
                var_en.append(f"Commission {commission:.1f}%")
            if marketing > 0:
                var_zh.append(f"市场费 {marketing:.1f}%")
                var_en.append(f"Marketing {marketing:.1f}%")
            if display_prop_training > 0:
                var_zh.append(f"陈列/道具/培训 {display_prop_training:.1f}%")
                var_en.append(f"Display/Props/Training {display_prop_training:.1f}%")
            breakdown.append({
                "label": f"渠道费与推广（{' + '.join(var_zh)}）",
                "label_en": f"Channel & Promo ({' + '.join(var_en)})",
                "pct": -channel_variable,
                "display": fmt_pct(-channel_variable, signed=True),
            })
        breakdown.append({
            "label": "GP3 净贡献" + (f"（未计人力中后台 {hr_rate:.1f}%）" if hr_rate > 0 else ""),
            "label_en": "GP3 Net Contribution" + (f" (pre-HR {hr_rate:.1f}%)" if hr_rate > 0 else ""),
            "pct": gp3,
            "display": fmt_pct(gp3, signed=True),
            "highlight": True,
        })

        computed_channels.append({
            "id": cid,
            "name": ch.get("name") or cid,
            "name_en": ch.get("name_en") or ch.get("name") or cid,
            "subtitle": ch.get("subtitle") or "",
            "subtitle_en": ch.get("subtitle_en") or ch.get("subtitle") or "",
            "badge": ch.get("badge") or ("亏损警示" if gp3 < 0 else "正向贡献"),
            "badge_en": ch.get("badge_en") or ("Loss Alert" if gp3 < 0 else "Positive"),
            "takeaway": ch.get("takeaway") or "",
            "takeaway_en": ch.get("takeaway_en") or ch.get("takeaway") or "",
            "fee_on_net_revenue": fee_on_net,
            "gross_rrp_pct": gross_rrp,
            "sale_discount_rate": sale_disc,
            "price_discount_pct": price_discount,
            "net_revenue_pct": net_revenue,
            "supply_discount_rate": supply_rate,
            "cogs_pct": cogs,
            "gp1_pct": gp1,
            "platform_fee_pct": platform_fee,
            "logistics_pct": logistics,
            "vat_included_pct": vat_share,
            "customs_loss_pct": customs_loss,
            "tax_total_pct": tax_total,
            "fixed_fulfillment_pct": fixed_fulfillment,
            "gp2_pct": gp2,
            "commission_pct": commission,
            "marketing_pct": marketing,
            "display_prop_training_pct": display_prop_training,
            "channel_variable_cost_pct": channel_variable,
            "gp3_pct": gp3,
            "backoffice_hr_pct": hr_rate,
            "ebt_pct": ebt,
            "breakdown": breakdown,
        })

    return {
        "model_name": model.get("model_name") or "Channel P&L Model",
        "currency": model.get("currency") or "RMB",
        "vat_statutory_rate": vat_statutory,
        "vat_statutory_pct": pct(vat_statutory),
        "vat_included_rate": round(vat_included_rate, 6),
        "vat_included_pct": round(vat_included_rate * 100.0, 2),
        "default_supply_discount_rate": default_supply,
        "target_gp1_pct": model.get("target_gp1_pct"),
        "target_ebt_pct": model.get("target_ebt_pct"),
        "negotiation_ask": model.get("negotiation_ask") or "",
        "negotiation_ask_en": model.get("negotiation_ask_en") or "",
        "channels": computed_channels,
    }


def render_notes_block(computed: dict, lang: str = "zh") -> str:
    lines: list[str] = []
    if lang == "en":
        lines.append(f"### Financial Summary ({computed['model_name']})")
        lines.append(
            f"- VAT conversion: statutory {computed['vat_statutory_pct']:.1f}% → "
            f"{computed['vat_included_pct']:.1f}% of tax-inclusive retail price (`vat / (1 + vat)`)."
        )
        for ch in computed["channels"]:
            lines.append(
                f"- **{ch['name_en']}**: Net Rev {ch['net_revenue_pct']:.1f}%, "
                f"COGS {ch['cogs_pct']:.1f}%, GP1 {ch['gp1_pct']:.1f}%, "
                f"Fulfillment {ch['fixed_fulfillment_pct']:.1f}%, GP2 {ch['gp2_pct']:.1f}%, "
                f"Channel/Promo {ch['channel_variable_cost_pct']:.1f}%, "
                f"**GP3 {fmt_pct(ch['gp3_pct'], signed=True)}**"
                + (f", EBT {fmt_pct(ch['ebt_pct'], signed=True)}" if ch["backoffice_hr_pct"] > 0 else "")
            )
        if computed.get("negotiation_ask_en"):
            lines.append(f"- **Commercial Ask**: {computed['negotiation_ask_en']}")
    else:
        lines.append(f"### 财务测算摘要（{computed['model_name']}）")
        lines.append(
            f"- 增值税口径：国内法定销项税率 {computed['vat_statutory_pct']:.1f}%，折合含税零售价占比 "
            f"{computed['vat_included_pct']:.1f}%（`{computed['vat_statutory_pct']:.1f}% / (1 + {computed['vat_statutory_pct']:.1f}%)`）。"
        )
        for ch in computed["channels"]:
            lines.append(
                f"- **{ch['name']}**：净营收 {ch['net_revenue_pct']:.1f}%、进货成本 {ch['cogs_pct']:.1f}%、"
                f"GP1 {ch['gp1_pct']:.1f}%、固定履约 {ch['fixed_fulfillment_pct']:.1f}%、GP2 {ch['gp2_pct']:.1f}%、"
                f"渠道费与推广 {ch['channel_variable_cost_pct']:.1f}%、"
                f"**GP3 {fmt_pct(ch['gp3_pct'], signed=True)}**"
                + (f"（扣人力中后台 {ch['backoffice_hr_pct']:.1f}% 后 EBT {fmt_pct(ch['ebt_pct'], signed=True)}）" if ch["backoffice_hr_pct"] > 0 else "")
            )
        if computed.get("negotiation_ask"):
            lines.append(f"- **商务谈判诉求**：{computed['negotiation_ask']}")
    return "\n".join(lines) + "\n"


def write_live_excel(computed: dict, out_excel: Path) -> None:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment
    except ImportError as exc:
        raise RuntimeError("openpyxl is required for --out-excel (pip install openpyxl)") from exc

    wb = Workbook()
    ws = wb.active
    ws.title = "Channel_GP_Model"

    font_header = Font(bold=True, color="FFFFFF")
    fill_header = PatternFill("solid", fgColor="2D4739")
    font_input = Font(color="0000FF")  # Blue editable inputs
    font_formula = Font(color="000000")
    font_total = Font(bold=True, color="1F2A24")
    fill_total = PatternFill("solid", fgColor="EDF3EF")

    ws["A1"] = "Statutory VAT Rate"
    ws["B1"] = computed["vat_statutory_rate"]
    ws["B1"].font = font_input
    ws["B1"].number_format = "0.0%"

    ws["A2"] = "VAT % of Tax-Inclusive Price"
    ws["B2"] = "=B1/(1+B1)"
    ws["B2"].font = font_formula
    ws["B2"].number_format = "0.0%"

    headers = ["Metric"] + [ch["name"] for ch in computed["channels"]]
    row_start = 4
    for col_idx, text in enumerate(headers, start=1):
        cell = ws.cell(row=row_start, column=col_idx, value=text)
        cell.font = font_header
        cell.fill = fill_header
        cell.alignment = Alignment(horizontal="center")

    row_labels = [
        (5, "Gross RRP Base", "input"),
        (6, "Realized Sale Discount Rate", "input"),
        (7, "Net Revenue (% of RRP)", "formula"),
        (8, "Direct Supply Cost (COGS)", "input"),
        (9, "GP1 (Gross Profit 1)", "total"),
        (10, "Platform Fee", "input"),
        (11, "Logistics", "input"),
        (12, "VAT (Tax-Inclusive Share)", "formula"),
        (13, "Customs & Return Loss", "input"),
        (14, "Fixed Fulfillment Subtotal", "formula"),
        (15, "GP2 (Post-Fulfillment)", "total"),
        (16, "KOL / Channel Commission", "input"),
        (17, "Marketing Investment", "input"),
        (18, "Offline Display / Props / Training", "input"),
        (19, "Channel & Promo Subtotal", "formula"),
        (20, "GP3 (Channel Contribution)", "total"),
        (21, "Backoffice & HR Allocation", "input"),
        (22, "EBT (Operating Contribution)", "total"),
    ]
    for r, label, kind in row_labels:
        c = ws.cell(row=r, column=1, value=label)
        if kind == "total":
            c.font = font_total
            c.fill = fill_total

    for idx, ch in enumerate(computed["channels"], start=2):
        col = ws.cell(row=row_start, column=idx).column_letter
        scale_expr = f"*{col}6" if ch["fee_on_net_revenue"] else ""
        vat_expr = f"=$B$2{scale_expr}" if ch["vat_included_pct"] > 0 else "=0"
        values = {
            5: (1.0, "input"),
            6: (ch["sale_discount_rate"], "input"),
            7: (f"={col}5*{col}6", "formula"),
            8: (ch["supply_discount_rate"], "input"),
            9: (f"={col}7-{col}8", "total"),
            10: (ch["platform_fee_pct"] / 100.0, "input"),
            11: (ch["logistics_pct"] / 100.0, "input"),
            12: (vat_expr, "formula"),
            13: (ch["customs_loss_pct"] / 100.0, "input"),
            14: (f"=SUM({col}10:{col}13)", "formula"),
            15: (f"={col}9-{col}14", "total"),
            16: (ch["commission_pct"] / 100.0, "input"),
            17: (ch["marketing_pct"] / 100.0, "input"),
            18: (ch["display_prop_training_pct"] / 100.0, "input"),
            19: (f"=SUM({col}16:{col}18)", "formula"),
            20: (f"={col}15-{col}19", "total"),
            21: (ch["backoffice_hr_pct"] / 100.0, "input"),
            22: (f"={col}20-{col}21", "total"),
        }
        for r, (val, kind) in values.items():
            cell = ws.cell(row=r, column=idx, value=val)
            cell.number_format = "0.0%"
            if kind == "input":
                cell.font = font_input
            elif kind == "total":
                cell.font = font_total
                cell.fill = fill_total
            else:
                cell.font = font_formula

    ws.column_dimensions["A"].width = 34
    for idx in range(2, len(computed["channels"]) + 2):
        ws.column_dimensions[ws.cell(row=4, column=idx).column_letter].width = 20

    out_excel.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_excel)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, help="Input financial-model.json path")
    parser.add_argument("--out-json", help="Write computed financial JSON here")
    parser.add_argument("--out-html", help="Write rendered 3-column GP funnel HTML/SVG fragment here")
    parser.add_argument("--out-notes", help="Write synchronized speaker-notes Markdown block here")
    parser.add_argument("--out-excel", help="Write live-formula Excel (.xlsx) workbook here")
    parser.add_argument("--tokens", help="Optional deck/design-tokens.json path for HTML palette")
    parser.add_argument("--lang", choices=("zh", "en"), default="zh", help="Output language for HTML/notes")
    return parser.parse_args()


def main() -> int:
    # Windows 旧控制台（cp1252 等）打印中文不报错
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = parse_args()
    model_path = Path(args.model).expanduser().resolve()
    if not model_path.is_file():
        print(f"ERROR: financial model not found: {model_path}", file=sys.stderr)
        return 1

    model = json.loads(model_path.read_text(encoding="utf-8"))
    computed = compute_model(model)

    if args.out_json:
        p = Path(args.out_json)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(computed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Computed JSON → {p}")

    if args.out_html:
        tokens = json.loads(Path(args.tokens).read_text(encoding="utf-8")) if args.tokens else None
        html_fragment = render_gp_funnel_3col(
            computed["channels"],
            tokens=tokens,
            title=computed["model_name"],
            lang=args.lang,
        )
        p = Path(args.out_html)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(html_fragment + "\n", encoding="utf-8")
        print(f"Funnel HTML → {p}")

    if args.out_notes:
        p = Path(args.out_notes)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(render_notes_block(computed, lang=args.lang), encoding="utf-8")
        print(f"Notes block → {p}")

    if args.out_excel:
        p = Path(args.out_excel)
        write_live_excel(computed, p)
        print(f"Live-formula Excel → {p}")

    if not any((args.out_json, args.out_html, args.out_notes, args.out_excel)):
        print(json.dumps(computed, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
