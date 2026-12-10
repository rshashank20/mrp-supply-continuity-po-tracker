"""Formatted Excel workbook + self-contained static HTML dashboard."""
from __future__ import annotations

import html
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

NAVY, TEAL, LIGHT = "0F2A44", "0E7C7B", "EAF2F8"
INR = '₹#,##0'
PCT = '0.0"%"'


def _sheet(wb, title, df, money_cols=(), pct_cols=(), widths=None):
    ws = wb.create_sheet(title)
    for c, col in enumerate(df.columns, 1):
        cell = ws.cell(row=1, column=c, value=col)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=NAVY)
        cell.alignment = Alignment(horizontal="center", wrap_text=True)
    for r, row in enumerate(df.itertuples(index=False), 2):
        for c, (col, val) in enumerate(zip(df.columns, row), 1):
            cell = ws.cell(row=r, column=c, value=val)
            if col in money_cols and isinstance(val, (int, float)):
                cell.number_format = INR
            if col in pct_cols and isinstance(val, (int, float)):
                cell.number_format = PCT
            if r % 2 == 0:
                cell.fill = PatternFill("solid", fgColor=LIGHT)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for c, col in enumerate(df.columns, 1):
        w = (widths or {}).get(col, min(34, max(12, len(str(col)) + 4)))
        ws.column_dimensions[get_column_letter(c)].width = w
    return ws


def build_excel(root: Path, kpis, mrp, actions, tracker, risk, scorecard) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "README"
    lines = [
        ("MRP-Driven Supply Continuity & PO Tracker", 16, True),
        ("Synthetic manufacturing scenario (seeded, reproducible) — NOT real company data.", 11, False),
        ("Planning start: " + kpis["planning_start"] + " | Horizon: 12 weeks | Currency: INR", 11, False),
        ("", 11, False),
        ("How to use this workbook", 13, True),
        ("1. KPI Dashboard — headline supply-risk and working-capital numbers.", 11, False),
        ("2. Actions — prioritised buyer/planning/quality/finance exception list (start with P1).", 11, False),
        ("3. MRP — week-by-week gross/net requirements and projected available balance per part.", 11, False),
        ("4. PO Tracker — every open PO with ETA, lateness and pull-in/push-out classification.", 11, False),
        ("5. Item Risk — per-part cover, excess value and first shortage week.", 11, False),
        ("6. Supplier Scorecard — OTIF, defect rate and open exposure by supplier.", 11, False),
        ("7. Data Dictionary — field definitions and formulas.", 11, False),
    ]
    for i, (text, size, bold) in enumerate(lines, 1):
        c = ws.cell(row=i, column=1, value=text)
        c.font = Font(size=size, bold=bold, color=NAVY if bold else "222222")
    ws.column_dimensions["A"].width = 110

    dash = wb.create_sheet("KPI Dashboard")
    dash["A1"] = "Supply Continuity KPI Dashboard (synthetic scenario)"
    dash["A1"].font = Font(size=15, bold=True, color=NAVY)
    labels = [
        ("Parts planned", kpis["parts"], "0"), ("Suppliers", kpis["suppliers"], "0"),
        ("Open PO lines", kpis["open_po_lines"], "0"),
        ("Open PO value", kpis["open_po_value_inr"], INR),
        ("Parts at risk (shortage / below safety stock)", kpis["parts_at_risk"], "0"),
        ("Parts with projected shortage (PAB < 0)", kpis["parts_projected_shortage"], "0"),
        ("Shortage part-weeks", kpis["shortage_part_weeks"], "0"),
        ("Planned order value (12w)", kpis["planned_order_value_inr"], INR),
        ("Past-due planned releases (expedite)", kpis["past_due_planned_releases"], "0"),
        ("Excess inventory value", kpis["excess_inventory_value_inr"], INR),
        ("Overdue PO lines", kpis["overdue_po_lines"], "0"),
        ("Overdue PO value", kpis["overdue_po_value_inr"], INR),
        ("Pull-in actions / value", kpis["pull_in_actions"], "0"),
        ("Pull-in value", kpis["pull_in_value_inr"], INR),
        ("Push-out actions", kpis["push_out_actions"], "0"),
        ("Working capital deferred by push-outs", kpis["working_capital_deferred_inr"], INR),
        ("Missing supplier acknowledgements", kpis["missing_ack_actions"], "0"),
        ("3-way match exceptions (payment hold)", kpis["three_way_match_exceptions"], "0"),
        ("P1-Critical actions", kpis["p1_critical_actions"], "0"),
        ("Average supplier OTIF", kpis["avg_supplier_otif_pct"], PCT),
    ]
    dash["A2"], dash["B2"] = "Metric", "Value"
    for cell in ("A2", "B2"):
        dash[cell].font = Font(bold=True, color="FFFFFF")
        dash[cell].fill = PatternFill("solid", fgColor=TEAL)
    for i, (label, val, fmt) in enumerate(labels, 3):
        dash.cell(row=i, column=1, value=label)
        c = dash.cell(row=i, column=2, value=val)
        c.number_format = fmt
        c.font = Font(bold=True)
        if i % 2:
            dash.cell(row=i, column=1).fill = PatternFill("solid", fgColor=LIGHT)
            c.fill = PatternFill("solid", fgColor=LIGHT)
    s = kpis["sensitivity_demand_plus_20pct"]
    r = len(labels) + 5
    dash.cell(row=r, column=1, value="Sensitivity: MPS demand +20% (supply unchanged)").font = \
        Font(size=12, bold=True, color=NAVY)
    for label, val, fmt in [
            ("Parts in shortage: base -> scenario",
             f"{s['base_parts_projected_shortage']} -> {s['scenario_parts_projected_shortage']}", "@"),
            ("Shortage part-weeks: base -> scenario",
             f"{s['base_shortage_part_weeks']} -> {s['scenario_shortage_part_weeks']}", "@"),
            ("Planned order value (scenario)", s["scenario_planned_order_value_inr"], INR),
            ("Past-due releases: base -> scenario",
             f"{s['base_past_due_releases']} -> {s['scenario_past_due_releases']}", "@")]:
        r += 1
        dash.cell(row=r, column=1, value=label)
        c = dash.cell(row=r, column=2, value=val)
        c.number_format = fmt
        c.font = Font(bold=True)
    dash.column_dimensions["A"].width = 58
    dash.column_dimensions["B"].width = 26

    ws = _sheet(wb, "Actions", actions, money_cols=("value_inr",),
                widths={"detail": 80, "part_name": 30})
    ws.conditional_formatting.add(f"B2:B{len(actions)+1}", FormulaRule(
        formula=['$B2="P1-Critical"'], fill=PatternFill("solid", fgColor="F8CBCC")))
    ws.conditional_formatting.add(f"C2:C{len(actions)+1}", CellIsRule(
        operator="greaterThanOrEqual", formula=["80"],
        fill=PatternFill("solid", fgColor="F8CBCC"), font=Font(bold=True)))

    mrp_cols = ["part_id", "part_name", "category", "week", "week_start", "gross_requirement",
                "scheduled_receipts", "pab_before_planned", "safety_stock", "net_requirement",
                "planned_order_receipt", "projected_available_balance", "planned_release_week",
                "release_past_due", "projected_shortage"]
    ws = _sheet(wb, "MRP", mrp[mrp_cols], widths={"part_name": 30})
    ws.conditional_formatting.add(f"H2:H{len(mrp)+1}", CellIsRule(
        operator="lessThan", formula=["0"], fill=PatternFill("solid", fgColor="F8CBCC")))
    ws.conditional_formatting.add(f"N2:N{len(mrp)+1}", FormulaRule(
        formula=["$N2=TRUE"], fill=PatternFill("solid", fgColor="FCE5CD")))

    tracker_cols = ["po_id", "part_id", "part_name", "supplier_id", "order_date", "promised_date",
                    "revised_eta", "eta_week", "days_late_vs_promise", "ordered_qty", "received_qty",
                    "open_qty", "unit_price_inr", "open_value_inr", "ack_status", "overdue",
                    "part_risk_status", "timing_action", "buyer"]
    ws = _sheet(wb, "PO Tracker", tracker[tracker_cols],
                money_cols=("unit_price_inr", "open_value_inr"), widths={"part_name": 30})
    ws.conditional_formatting.add(f"P2:P{len(tracker)+1}", FormulaRule(
        formula=["$P2=TRUE"], fill=PatternFill("solid", fgColor="F8CBCC")))

    ws = _sheet(wb, "Item Risk", risk,
                money_cols=("unit_cost_inr", "excess_value_inr", "planned_order_value_inr"),
                widths={"part_name": 30})
    ws.conditional_formatting.add(f"V2:V{len(risk)+1}", FormulaRule(
        formula=['$V2="SHORTAGE"'], fill=PatternFill("solid", fgColor="F8CBCC")))

    score_cols = ["supplier_id", "supplier_name", "categories", "deliveries", "otif_pct",
                  "avg_delay_days", "defect_rate_pct", "open_po_lines", "open_po_value_inr",
                  "reliability_grade", "payment_terms_days"]
    ws = _sheet(wb, "Supplier Scorecard", scorecard[score_cols],
                money_cols=("open_po_value_inr",), pct_cols=("otif_pct", "defect_rate_pct"),
                widths={"supplier_name": 28, "categories": 36})
    ws.conditional_formatting.add(f"E2:E{len(scorecard)+1}", CellIsRule(
        operator="lessThan", formula=["85"], fill=PatternFill("solid", fgColor="F8CBCC")))

    dictionary = pd.DataFrame([
        ("gross_requirement", "MPS demand x BOM usage x (1 + scrap%), per part per week"),
        ("scheduled_receipts", "Open PO qty bucketed into its revised-ETA week (overdue -> week 1)"),
        ("pab_before_planned", "Projected available balance before planned orders: prior PAB + receipts - gross"),
        ("net_requirement", "max(0, safety stock - PAB before planned)"),
        ("planned_order_receipt", "Net requirement rounded up to MOQ and lot multiple"),
        ("planned_release_week", "Receipt week - ceil(lead time days / 7); < 1 means past-due / expedite"),
        ("projected_available_balance", "PAB after planned receipt; must stay >= safety stock"),
        ("weeks_of_cover", "(Available stock + open PO qty) / average weekly gross requirement"),
        ("excess_value_inr", "max(0, supply - 12w gross - safety stock) x unit cost"),
        ("risk_score", "0-100: action-type base + criticality + value band + urgency (see mrp_engine.risk_score)"),
        ("PULL_IN", "Open PO ETA is after the date stock breaches safety stock"),
        ("PUSH_OUT", ">12 weeks cover and PO arrives within 4 weeks; defer 4 weeks to defer cash outflow"),
        ("THREE_WAY_MATCH", "PO / goods-receipt / invoice mismatch; payment held until cleared"),
        ("otif_pct", "Share of historical deliveries received on the promised date"),
    ], columns=["field", "definition"])
    _sheet(wb, "Data Dictionary", dictionary, widths={"field": 30, "definition": 105})

    wb.save(root / "MRP_Supply_Continuity_PO_Tracker.xlsx")


def _bars(df, label_col, value_col, fmt="{:,.0f}", color="#0e7c7b"):
    mx = df[value_col].max() or 1
    rows = []
    for r in df.itertuples():
        label = html.escape(str(getattr(r, label_col)))
        val = getattr(r, value_col)
        rows.append(f'<div class="bar-row"><span class="bar-label">{label}</span>'
                    f'<div class="bar-track"><div class="bar" style="width:{val/mx*100:.1f}%;'
                    f'background:{color}"></div></div>'
                    f'<span class="bar-val">{fmt.format(val)}</span></div>')
    return "\n".join(rows)


def build_html(root: Path, kpis, actions, risk, scorecard) -> None:
    def inr(v):
        return f"₹{v/100000:.2f} L" if abs(v) >= 100000 else f"₹{v:,.0f}"
    cards = [
        ("Parts at risk", kpis["parts_at_risk"], f"{kpis['parts_projected_shortage']} in projected shortage"),
        ("Past-due releases", kpis["past_due_planned_releases"], "expedite / pull-in needed"),
        ("Overdue POs", kpis["overdue_po_lines"], inr(kpis["overdue_po_value_inr"]) + " open value"),
        ("Pull-in actions", kpis["pull_in_actions"], inr(kpis["pull_in_value_inr"])),
        ("Push-out actions", kpis["push_out_actions"], inr(kpis["working_capital_deferred_inr"]) + " cash deferred"),
        ("Excess inventory", inr(kpis["excess_inventory_value_inr"]), "above 12w demand + safety stock"),
        ("Open PO value", inr(kpis["open_po_value_inr"]), f"{kpis['open_po_lines']} lines"),
        ("Avg supplier OTIF", f"{kpis['avg_supplier_otif_pct']}%", f"worst: {kpis['worst_supplier']} {kpis['worst_supplier_otif_pct']}%"),
    ]
    card_html = "\n".join(
        f'<div class="card"><div class="card-num">{v}</div><div class="card-label">{label}</div>'
        f'<div class="card-sub">{sub}</div></div>' for label, v, sub in cards)
    top_actions = actions.head(15)
    action_rows = "\n".join(
        f"<tr><td>{r.priority}</td><td>{r.risk_score}</td><td>{r.action_type}</td>"
        f"<td>{html.escape(r.part_name)}</td><td>{r.supplier_id}</td><td>{r.qty:,.0f}</td>"
        f"<td>{inr(r.value_inr)}</td><td>{r.need_date or '-'}</td><td>{r.current_eta or '-'}</td>"
        f"<td>{r.action_owner}</td></tr>" for r in top_actions.itertuples())
    excess = risk.nlargest(8, "excess_value_inr")
    s = kpis["sensitivity_demand_plus_20pct"]
    doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>MRP Supply Continuity &amp; PO Tracker</title>
<style>
body{{font-family:system-ui,Segoe UI,Arial,sans-serif;margin:0;background:#f4f7fa;color:#17222e}}
header{{background:#0f2a44;color:#fff;padding:22px 32px}}
header h1{{margin:0;font-size:22px}} header p{{margin:6px 0 0;opacity:.85;font-size:13px}}
main{{padding:24px 32px;max-width:1240px;margin:auto}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:14px}}
.card{{background:#fff;border-radius:10px;padding:16px;box-shadow:0 1px 4px rgba(0,0,0,.08)}}
.card-num{{font-size:26px;font-weight:700;color:#0f2a44}}
.card-label{{font-weight:600;margin-top:2px}} .card-sub{{color:#5a6b7c;font-size:12px;margin-top:2px}}
section{{background:#fff;border-radius:10px;padding:18px 20px;margin-top:18px;box-shadow:0 1px 4px rgba(0,0,0,.08)}}
h2{{font-size:16px;color:#0f2a44;margin:0 0 12px}}
table{{width:100%;border-collapse:collapse;font-size:13px}}
th,td{{text-align:left;padding:7px 8px;border-bottom:1px solid #e3ebf2}}
th{{background:#eaf2f8}}
.bar-row{{display:flex;align-items:center;gap:10px;margin:6px 0;font-size:13px}}
.bar-label{{width:260px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.bar-track{{flex:1;background:#eaf2f8;border-radius:4px;height:14px}}
.bar{{height:14px;border-radius:4px}} .bar-val{{width:110px;text-align:right;font-weight:600}}
.note{{color:#5a6b7c;font-size:12px}}
</style></head><body>
<header><h1>MRP-Driven Supply Continuity &amp; PO Tracker</h1>
<p>12-week horizon from {kpis['planning_start']} &middot; {kpis['parts']} purchased parts &middot;
{kpis['suppliers']} suppliers &middot; Synthetic manufacturing scenario (seeded) — not real company data</p></header>
<main>
<div class="cards">{card_html}</div>
<section><h2>Top 15 exception actions (of {kpis['total_actions']})</h2>
<table><tr><th>Priority</th><th>Score</th><th>Action</th><th>Part</th><th>Supplier</th>
<th>Qty</th><th>Value</th><th>Need date</th><th>Current ETA</th><th>Owner</th></tr>
{action_rows}</table>
<p class="note">Full list with recommended dates and detail: data/processed/exception_actions.csv or the Excel workbook.</p></section>
<section><h2>Excess inventory value by part (top 8)</h2>
{_bars(excess, "part_name", "excess_value_inr", fmt="₹{:,.0f}", color="#c0392b")}</section>
<section><h2>Supplier OTIF % (historical deliveries)</h2>
{_bars(scorecard, "supplier_name", "otif_pct", fmt="{:.1f}%")}</section>
<section><h2>Sensitivity: demand +20%</h2>
<p>Parts in projected shortage rise from <b>{s['base_parts_projected_shortage']}</b> to
<b>{s['scenario_parts_projected_shortage']}</b>; shortage part-weeks from
<b>{s['base_shortage_part_weeks']}</b> to <b>{s['scenario_shortage_part_weeks']}</b>;
planned order value rises to <b>{inr(s['scenario_planned_order_value_inr'])}</b> and past-due
releases from <b>{s['base_past_due_releases']}</b> to <b>{s['scenario_past_due_releases']}</b>.
Supply does not flex inside supplier lead times — the buffer is safety stock plus pull-ins.</p></section>
</main></body></html>"""
    (root / "dashboard.html").write_text(doc)
