"""Formatted Excel workbook + self-contained static HTML dashboard."""
from __future__ import annotations

import html
import re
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

    score_cols = ["supplier_id", "supplier_name", "categories", "deliveries", "otd_pct",
                  "in_full_pct", "otif_pct",
                  "avg_delay_days", "defect_rate_pct", "open_po_lines", "open_po_value_inr",
                  "reliability_grade", "payment_terms_days"]
    ws = _sheet(wb, "Supplier Scorecard", scorecard[score_cols],
                money_cols=("open_po_value_inr",), pct_cols=("otd_pct", "in_full_pct", "otif_pct", "defect_rate_pct"),
                widths={"supplier_name": 28, "categories": 36})
    ws.conditional_formatting.add(f"G2:G{len(scorecard)+1}", CellIsRule(
        operator="lessThan", formula=["80"], fill=PatternFill("solid", fgColor="F8CBCC")))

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
        ("otd_pct", "On-time delivery: share of historical deliveries received on the promised date"),
        ("in_full_pct", "Share of historical deliveries received in full"),
        ("otif_pct", "OTIF = delivered on time AND in full; grade A >90, B 85-90, C 80-85, D <=80"),
    ], columns=["field", "definition"])
    _sheet(wb, "Data Dictionary", dictionary, widths={"field": 30, "definition": 105})

    wb.save(root / "MRP_Supply_Continuity_PO_Tracker.xlsx")


def _cr(v: float) -> str:
    """INR in crore / lakh, the way Indian buyers read it."""
    if abs(v) >= 1e7:
        return f"₹{v / 1e7:.2f} crore"
    if abs(v) >= 1e5:
        return f"₹{v / 1e5:.1f} lakh"
    return f"₹{v:,.0f}"


KPI_START, KPI_END = "<!-- KPI:START -->", "<!-- KPI:END -->"


def kpi_block(k: dict) -> str:
    """Markdown headline-findings block. README numbers are generated from
    kpi_summary.json, so they can never drift from the data."""
    s = k["sensitivity_demand_plus_20pct"]
    rows = [
        ("Parts at risk (shortage, or below safety stock inside lead time)", f"**{k['parts_at_risk']} of {k['parts']}**"),
        ("Parts with projected shortage (PAB < 0 before planned orders)", f"**{k['parts_projected_shortage']}** ({k['shortage_part_weeks']} shortage part-weeks)"),
        ("Planned orders required over 12 weeks", f"**{_cr(k['planned_order_value_inr'])}**"),
        ("Past-due planned releases (normal lead time already missed)", f"**{k['past_due_planned_releases']}** across {k['expedite_actions']} parts"),
        ("Pull-in actions (PO lands after the need date)", f"**{k['pull_in_actions']} lines, {_cr(k['pull_in_value_inr'])}**"),
        ("Push-out actions (excess cover, PO landing soon)", f"**{k['push_out_actions']} lines, {_cr(k['working_capital_deferred_inr'])} cash deferred**"),
        ("Excess inventory (supply above 12-week demand + safety stock)", f"**{_cr(k['excess_inventory_value_inr'])}**"),
        ("Overdue PO lines", f"**{k['overdue_po_lines']} lines, {_cr(k['overdue_po_value_inr'])}**"),
        ("Missing supplier acknowledgements", f"**{k['missing_ack_actions']} lines**"),
        ("3-way-match exceptions (payment held)", f"**{k['three_way_match_exceptions']} lines**"),
        ("Parts with stock blocked on quality hold", f"**{k['quality_hold_parts']}**"),
        ("Average supplier OTIF (on time **and** in full)", f"**{k['avg_supplier_otif_pct']}%** (on-time only: {k['avg_supplier_otd_pct']}%)"),
        ("Weakest supplier", f"**{k['worst_supplier']}**: {k['worst_supplier_otif_pct']}% OTIF, {_cr(k['worst_supplier_open_exposure_inr'])} open exposure"),
    ]
    table = "| Finding | Number |\n|---|---|\n" + "\n".join(f"| {a} | {b} |" for a, b in rows)
    return (
        f"{KPI_START}\n"
        f"Planning horizon: 12 weeks from {k['planning_start']} · {k['parts']} purchased parts · "
        f"{k['suppliers']} suppliers · {k['open_po_lines']} open PO lines worth **{_cr(k['open_po_value_inr'])}**.\n\n"
        f"{table}\n\n"
        f"**The story:** total supply is not the problem (median cover is {k['median_weeks_of_cover']} weeks). "
        f"**Timing is.** The same factory has {k['parts_projected_shortage']} parts heading into shortage and "
        f"{_cr(k['excess_inventory_value_inr'])} of excess, because POs land in the wrong weeks. The buyer's "
        f"highest-value moves are rescheduling ({k['pull_in_actions']} pull-ins, {k['push_out_actions']} push-outs) "
        f"and expediting, not placing more orders.\n\n"
        f"**Sensitivity, demand +20% with supply unchanged:** parts in shortage "
        f"{s['base_parts_projected_shortage']} → {s['scenario_parts_projected_shortage']}, shortage part-weeks "
        f"{s['base_shortage_part_weeks']} → {s['scenario_shortage_part_weeks']}, planned order value "
        f"{_cr(s['base_planned_order_value_inr'])} → {_cr(s['scenario_planned_order_value_inr'])}, past-due releases "
        f"{s['base_past_due_releases']} → {s['scenario_past_due_releases']}. Inside supplier lead times supply cannot flex; "
        f"the buffer is safety stock plus pull-ins negotiated before the shortage week.\n"
        f"{KPI_END}")


def update_readme(root: Path, k: dict) -> None:
    path = root / "README.md"
    text = path.read_text()
    new = re.sub(re.escape(KPI_START) + r".*?" + re.escape(KPI_END),
                 lambda _: kpi_block(k), text, flags=re.S)
    path.write_text(new)


def _bars(df, label_col, value_col, fmt="{:,.0f}", color="#0e7c7b"):
    mx = df[value_col].max() or 1
    rows = []
    for r in df.itertuples():
        label = html.escape(str(getattr(r, label_col)))
        val = getattr(r, value_col)
        rows.append(f'<div class="bar-row"><span class="bar-label">{label}</span>'
                    f'<div class="bar-track"><div class="bar" style="width:{val/mx*100:.1f}%;'
                    f'background:{color}"></div></div><span class="bar-val">{fmt.format(val)}</span></div>')
    return "\n".join(rows)


def _heatmap(mrp, risk, n=14) -> str:
    """Parts x weeks grid of projected balance: red = shortage, amber = below safety stock."""
    at_risk = risk[risk.risk_status.isin(["SHORTAGE", "BELOW SAFETY STOCK"])].copy()
    at_risk["tier"] = at_risk.risk_status.ne("SHORTAGE").astype(int)
    at_risk = at_risk.sort_values(["tier", "first_shortage_week", "first_below_safety_week"]).head(n)
    rows = []
    for p in at_risk.itertuples():
        m = mrp[mrp.part_id == p.part_id].sort_values("week")
        cells = "".join(
            f'<td class="{"s" if r.pab_before_planned < 0 else "w" if r.below_safety_stock else "o"}">'
            f'{r.pab_before_planned:.0f}</td>' for r in m.itertuples())
        rows.append(f"<tr><th>{html.escape(p.part_name)}</th>{cells}</tr>")
    head = "".join(f"<th>W{w}</th>" for w in range(1, 13))
    return f'<div class="scroll"><table class="hm"><tr><th></th>{head}</tr>{"".join(rows)}</table></div>'


_TEMPLATE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>MRP Supply Continuity &amp; PO Tracker</title>
<style>
body{font-family:system-ui,Segoe UI,Arial,sans-serif;margin:0;background:#f4f7fa;color:#17222e}
header{background:#0f2a44;color:#fff;padding:22px 32px}
header h1{margin:0;font-size:22px} header p{margin:6px 0 0;opacity:.85;font-size:13px}
main{padding:24px 32px;max-width:1240px;margin:auto}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:14px}
.card{background:#fff;border-radius:10px;padding:16px;box-shadow:0 1px 4px rgba(0,0,0,.08)}
.card-num{font-size:26px;font-weight:700;color:#0f2a44}.card-label{font-weight:600;margin-top:2px}
.card-sub{color:#5a6b7c;font-size:12px;margin-top:2px}
section{background:#fff;border-radius:10px;padding:18px 20px;margin-top:18px;box-shadow:0 1px 4px rgba(0,0,0,.08)}
h2{font-size:16px;color:#0f2a44;margin:0 0 4px}.sub{color:#5a6b7c;font-size:12px;margin:0 0 12px}
.scroll{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:13px}
th,td{text-align:left;padding:7px 8px;border-bottom:1px solid #e3ebf2}th{background:#eaf2f8}
.hm th{white-space:nowrap}.hm td{text-align:center;min-width:44px}
.s{background:#f4a6a6;font-weight:600}.w{background:#fde3b5}.o{background:#d9efdf}
.bar-row{display:flex;align-items:center;gap:10px;margin:6px 0;font-size:13px}
.bar-label{width:240px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.bar-track{flex:1;background:#eaf2f8;border-radius:4px;height:14px}.bar{height:14px;border-radius:4px}
.bar-val{width:120px;text-align:right;font-weight:600}
.ctl{display:flex;gap:8px;margin-bottom:10px;flex-wrap:wrap}
button,select{border:1px solid #c5d3df;background:#fff;border-radius:6px;padding:5px 10px;font-size:13px;cursor:pointer}
button.on{background:#0f2a44;color:#fff}.note{color:#5a6b7c;font-size:12px}
@media(max-width:700px){main{padding:14px}.bar-label{width:120px}}
</style></head><body>
<header><h1>MRP-Driven Supply Continuity &amp; PO Tracker</h1>
<p>12-week horizon from __START__ &middot; __PARTS__ purchased parts &middot; __SUPPLIERS__ suppliers &middot; Synthetic manufacturing scenario (seeded), not real company data</p></header>
<main>
<div class="cards">__CARDS__</div>
<section><h2>Work this first</h2><p class="sub">Top __NTOP__ of __TOTAL__ exception actions by risk score. Full list: data/processed/exception_actions.csv</p>
<div class="ctl"><button class="on" data-pri="">All</button><button data-pri="P1">P1 Critical</button><button data-pri="P2">P2 High</button>
<select id="own"><option value="">All owners</option>__OWNERS__</select></div>
<div class="scroll"><table id="act"><thead><tr><th>Priority</th><th>Score</th><th>Action</th><th>Part</th><th>Supplier</th><th>Qty</th><th>Value</th><th>Need date</th><th>Current ETA</th><th>Owner</th></tr></thead><tbody>__ACTIONS__</tbody></table></div></section>
<section><h2>Shortage heatmap</h2><p class="sub">Projected balance before planned orders, by week. Red = shortage (below zero), amber = below safety stock, green = covered.</p>__HEATMAP__</section>
<section><h2>Where the actions are</h2><p class="sub">Count of exception actions by type</p>__MIX__</section>
<section><h2>Excess inventory value by part (top 8)</h2>__EXCESS__</section>
<section><h2>Supplier OTIF % (on time and in full)</h2>__OTIF__
<h2 style="margin-top:18px">Open PO exposure by supplier</h2>__EXPOSURE__</section>
<section><h2>Sensitivity: demand +20%</h2><p>__SENS__</p></section>
</main>
<script>
const rows=[...document.querySelectorAll('#act tbody tr')];let pri='',own='';
function f(){rows.forEach(r=>r.hidden=(pri&&!r.dataset.p.startsWith(pri))||(own&&r.dataset.o!==own));}
document.querySelectorAll('[data-pri]').forEach(b=>b.onclick=()=>{pri=b.dataset.pri;
document.querySelectorAll('[data-pri]').forEach(x=>x.classList.toggle('on',x===b));f();});
document.getElementById('own').onchange=e=>{own=e.target.value;f();};
</script></body></html>"""


def build_html(root: Path, kpis, actions, risk, scorecard, mrp) -> None:
    cards = [
        ("Parts at risk", kpis["parts_at_risk"], f"{kpis['parts_projected_shortage']} in projected shortage"),
        ("Past-due releases", kpis["past_due_planned_releases"], "expedite / alternate source"),
        ("Overdue POs", kpis["overdue_po_lines"], _cr(kpis["overdue_po_value_inr"]) + " open"),
        ("Pull-in actions", kpis["pull_in_actions"], _cr(kpis["pull_in_value_inr"]) + " protected"),
        ("Push-out actions", kpis["push_out_actions"], _cr(kpis["working_capital_deferred_inr"]) + " cash deferred"),
        ("Excess inventory", _cr(kpis["excess_inventory_value_inr"]), "above 12w demand + safety stock"),
        ("Open PO value", _cr(kpis["open_po_value_inr"]), f"{kpis['open_po_lines']} lines"),
        ("Avg supplier OTIF", f"{kpis['avg_supplier_otif_pct']}%",
         f"worst: {kpis['worst_supplier']} {kpis['worst_supplier_otif_pct']}%"),
    ]
    card_html = "".join(f'<div class="card"><div class="card-num">{v}</div>'
                        f'<div class="card-label">{a}</div><div class="card-sub">{b}</div></div>'
                        for a, v, b in cards)
    top = actions.head(25)
    action_rows = "".join(
        f'<tr data-p="{r.priority}" data-o="{r.action_owner}"><td>{r.priority}</td><td>{r.risk_score}</td>'
        f'<td>{r.action_type}</td><td>{html.escape(r.part_name)}</td><td>{r.supplier_id}</td><td>{r.qty:,.0f}</td>'
        f'<td>{_cr(r.value_inr)}</td><td>{r.need_date if pd.notna(r.need_date) else "-"}</td>'
        f'<td>{r.current_eta if pd.notna(r.current_eta) else "-"}</td><td>{r.action_owner}</td></tr>'
        for r in top.itertuples())
    owners = "".join(f"<option>{o}</option>" for o in sorted(top.action_owner.unique()))
    mix = actions.action_type.value_counts().rename_axis("action").reset_index(name="n")
    s = kpis["sensitivity_demand_plus_20pct"]
    sens = (f"Parts in projected shortage rise from <b>{s['base_parts_projected_shortage']}</b> to "
            f"<b>{s['scenario_parts_projected_shortage']}</b>; shortage part-weeks from "
            f"<b>{s['base_shortage_part_weeks']}</b> to <b>{s['scenario_shortage_part_weeks']}</b>; planned order "
            f"value to <b>{_cr(s['scenario_planned_order_value_inr'])}</b>; past-due releases from "
            f"<b>{s['base_past_due_releases']}</b> to <b>{s['scenario_past_due_releases']}</b>. Supply does not flex "
            f"inside supplier lead times, so the buffer is safety stock plus pull-ins agreed early.")
    doc = _TEMPLATE
    for token, value in {
        "__START__": kpis["planning_start"], "__PARTS__": kpis["parts"], "__SUPPLIERS__": kpis["suppliers"],
        "__CARDS__": card_html, "__NTOP__": len(top), "__TOTAL__": kpis["total_actions"],
        "__OWNERS__": owners, "__ACTIONS__": action_rows, "__HEATMAP__": _heatmap(mrp, risk),
        "__MIX__": _bars(mix, "action", "n", color="#0f2a44"),
        "__EXCESS__": _bars(risk.nlargest(8, "excess_value_inr"), "part_name", "excess_value_inr",
                            fmt="₹{:,.0f}", color="#c0392b"),
        "__OTIF__": _bars(scorecard, "supplier_name", "otif_pct", fmt="{:.1f}%"),
        "__EXPOSURE__": _bars(scorecard.sort_values("open_po_value_inr", ascending=False),
                              "supplier_name", "open_po_value_inr", fmt="₹{:,.0f}", color="#7a5195"),
        "__SENS__": sens}.items():
        doc = doc.replace(token, str(value))
    (root / "dashboard.html").write_text(doc)


def analysis_md(k: dict, risk, scorecard, actions) -> str:
    """ANALYSIS.md text, generated from the processed data so it never goes stale."""
    sens = k["sensitivity_demand_plus_20pct"]
    top_excess = risk.nlargest(3, "excess_value_inr")
    excess_txt = ", ".join(f"{r.part_name} {_cr(r.excess_value_inr)} at {r.weeks_of_cover} weeks cover"
                           for r in top_excess.itertuples())
    short = risk[risk.risk_status == "SHORTAGE"].category.value_counts()
    cat_total = risk.category.value_counts()
    cat = short.index[0]
    weak = scorecard[scorecard.reliability_grade.str[0].isin(["C", "D"])].sort_values("otif_pct")
    weak_txt = "; ".join(f"{r.supplier_name} ({r.otif_pct}% OTIF, {r.avg_delay_days}-day average delay when late)"
                         for r in weak.itertuples())
    p1 = actions[actions.priority == "P1-Critical"]
    p1_weak = int(p1.supplier_id.isin(weak.supplier_id).sum())
    return f"""# Analysis: MRP-Driven Supply Continuity & PO Tracker

Synthetic manufacturing scenario (seed 42), 12 weeks from {k['planning_start']}. Generated by
`python src/build_outputs.py` from `data/processed/`; every number below is computed, not typed.

## Findings

1. **Timing, not quantity, is the constraint.** Median cover is {k['median_weeks_of_cover']} weeks and open POs total
   {_cr(k['open_po_value_inr'])}, yet {k['parts_at_risk']} of {k['parts']} parts are at risk and
   {k['parts_projected_shortage']} hit a projected shortage ({k['shortage_part_weeks']} shortage part-weeks). Supply
   arrives in the wrong weeks: {k['pull_in_actions']} PO lines need pulling in ({_cr(k['pull_in_value_inr'])}) while
   {k['push_out_actions']} others can be pushed out ({_cr(k['working_capital_deferred_inr'])} of cash deferred).
2. **Lead time has already been missed on {k['past_due_planned_releases']} planned releases** across
   {k['expedite_actions']} parts. Normal ordering cannot meet those needs; they require expedites, split shipments or
   alternate sourcing.
3. **Excess and shortage coexist.** {_cr(k['excess_inventory_value_inr'])} sits above 12-week demand plus safety
   stock, led by {excess_txt}. Meanwhile {cat} carries the most shortage parts ({short.iloc[0]} of {cat_total[cat]}).
   Cash is locked in the wrong places.
4. **Supplier reliability is uneven.** Average OTIF (on time and in full) is {k['avg_supplier_otif_pct']}%, against
   {k['avg_supplier_otd_pct']}% on-time alone, so in-full failures matter. The weakest is {k['worst_supplier']} at
   {k['worst_supplier_otif_pct']}% with {_cr(k['worst_supplier_open_exposure_inr'])} of open exposure. Watch list: {weak_txt}.
   {p1_weak} of {len(p1)} P1 actions sit with these C/D-grade suppliers.
5. **Process hygiene is leaking value.** {k['overdue_po_lines']} overdue PO lines ({_cr(k['overdue_po_value_inr'])}) have no
   firm recovery date, {k['missing_ack_actions']} lines lack supplier acknowledgement (no commitment on quantity, date or
   price), {k['three_way_match_exceptions']} lines are blocked on 3-way-match exceptions, and {k['quality_hold_parts']} parts
   have stock frozen on quality hold.
6. **Demand upside breaks the plan quickly.** At +20% demand, parts in shortage go {sens['base_parts_projected_shortage']} →
   {sens['scenario_parts_projected_shortage']} and planned order value goes {_cr(sens['base_planned_order_value_inr'])} →
   {_cr(sens['scenario_planned_order_value_inr'])}, because most replenishment sits inside supplier lead times.

## Recommendations (prioritised)

1. **This week, protect production:** work the {k['p1_critical_actions']} P1 actions first; confirm pull-in dates or
   part-shipments on the {k['pull_in_actions']} pull-in lines; place expedite or alternate-source orders for the
   {k['expedite_actions']} past-due parts.
2. **This week, release cash:** agree 4-week push-outs on the {k['push_out_actions']} push-out lines
   ({_cr(k['working_capital_deferred_inr'])} deferred) before goods arrive; freeze new orders on parts above 12 weeks cover.
3. **Within 2 weeks, fix commitments:** close the {k['missing_ack_actions']} missing acknowledgements and re-date the
   {k['overdue_po_lines']} overdue lines with firm ETAs. An unacknowledged PO is not supply.
4. **Within 2 weeks, unblock stock and payments:** quality disposition on the {k['quality_hold_parts']} held parts, and
   Finance clearing of the {k['three_way_match_exceptions']} three-way-match holds so payment is not the reason a supplier
   deprioritises the next shipment.
5. **This quarter, de-risk supply:** dual-source or reallocate volume away from C/D-grade suppliers, raise safety stock
   where lead-time variability (not demand) drives shortages, and move excess stock to consignment or return-to-supplier
   where contracts allow.
6. **Ongoing, run the cycle:** refresh MPS, inventory and PO ETAs weekly; re-run MRP and re-issue the exception list.
   The value is in the cadence, not the one-time report.

## Risks and caveats

- Synthetic scenario: findings demonstrate method, not a real factory.
- Push-out deferral assumes suppliers accept rescheduling without penalty; pull-ins may carry expedite premiums not modelled.
- Excess is valued at unit cost with no obsolescence write-off; disposition may recover only part of it.
- Weekly buckets hide within-week sequencing; a part "covered" in a week can still stop a line if it arrives Friday for a Monday build.
"""


def write_analysis(root: Path, k: dict, risk, scorecard, actions) -> None:
    (root / "ANALYSIS.md").write_text(analysis_md(k, risk, scorecard, actions))
