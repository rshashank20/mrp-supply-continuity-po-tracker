"""Build all processed outputs: MRP table, exception actions, PO tracker,
item risk, supplier scorecard, KPI summary (+ sensitivity scenario),
Excel workbook and static HTML dashboard.

Run:  python src/generate_data.py && python src/build_outputs.py
"""
from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from generate_data import generate
from mrp_engine import (EXCESS_COVER_WEEKS, PLANNING_START, PUSH_OUT_DEFER_WEEKS,
                        classify_po_timing, eta_to_week, priority_band,
                        risk_score, run_mrp, week_start)

ROOT = Path(__file__).resolve().parents[1]
RAW, PROC = ROOT / "data" / "raw", ROOT / "data" / "processed"


def load_raw() -> dict[str, pd.DataFrame]:
    if not (RAW / "item_master.csv").exists():
        RAW.mkdir(parents=True, exist_ok=True)
        for name, df in generate().items():
            df.to_csv(RAW / f"{name}.csv", index=False)
    data = {p.stem: pd.read_csv(p) for p in RAW.glob("*.csv")}
    for col in ["order_date", "promised_date", "revised_eta"]:
        data["open_purchase_orders"][col] = pd.to_datetime(data["open_purchase_orders"][col]).dt.date
    return data


def item_risk(items, inventory, mrp, pos) -> pd.DataFrame:
    rows = []
    inv = inventory.set_index("part_id")
    open_po = pos[pos.open_qty > 0].groupby("part_id").open_qty.sum()
    for part in items.itertuples():
        m = mrp[mrp.part_id == part.part_id]
        snap = inv.loc[part.part_id]
        available = snap.on_hand_qty - snap.allocated_qty - snap.quality_hold_qty
        total_gross = m.gross_requirement.sum()
        weekly = total_gross / 12 if total_gross else 0
        supply = available + open_po.get(part.part_id, 0)
        cover = supply / weekly if weekly else np.inf
        excess_qty = max(0.0, supply - total_gross - part.safety_stock)
        first_short = m[m.projected_shortage]
        first_below = m[m.below_safety_stock]
        rows.append({
            "part_id": part.part_id, "part_name": part.part_name, "category": part.category,
            "abc_class": part.abc_class, "criticality": part.criticality,
            "primary_supplier_id": part.primary_supplier_id,
            "unit_cost_inr": part.unit_cost_inr, "lead_time_days": part.lead_time_days,
            "available_qty": available, "quality_hold_qty": snap.quality_hold_qty,
            "open_po_qty": int(open_po.get(part.part_id, 0)),
            "gross_requirement_12w": round(total_gross, 1),
            "weeks_of_cover": round(min(cover, 99), 1),
            "excess_qty": round(excess_qty, 1),
            "excess_value_inr": round(excess_qty * part.unit_cost_inr, 2),
            "first_below_safety_week": int(first_below.week.min()) if len(first_below) else None,
            "first_shortage_week": int(first_short.week.min()) if len(first_short) else None,
            "planned_order_qty": int(m.planned_order_receipt.sum()),
            "planned_order_value_inr": round(m.planned_order_receipt.sum() * part.unit_cost_inr, 2),
            "past_due_releases": int(m.release_past_due.sum()),
            # Below-safety-stock only counts as risk when it happens inside
            # the supplier lead time (too late for a normal replenishment).
            "risk_status": ("SHORTAGE" if len(first_short) else
                            "BELOW SAFETY STOCK" if len(first_below) and
                            int(first_below.week.min()) <= -(-part.lead_time_days // 7) else
                            "EXCESS" if cover > EXCESS_COVER_WEEKS else "HEALTHY"),
        })
    return pd.DataFrame(rows).sort_values(
        ["risk_status", "excess_value_inr"], ascending=[True, False])


def supplier_scorecard(suppliers, history, pos) -> pd.DataFrame:
    hist = history.copy()
    hist["on_time"] = hist.delay_days == 0
    hist["otif"] = hist.on_time & hist.in_full
    agg = hist.groupby("supplier_id").agg(
        deliveries=("delay_days", "size"),
        otd_pct=("on_time", lambda s: round(s.mean() * 100, 1)),
        in_full_pct=("in_full", lambda s: round(s.mean() * 100, 1)),
        otif_pct=("otif", lambda s: round(s.mean() * 100, 1)),
        avg_delay_days=("delay_days", lambda s: round(s[s > 0].mean(), 1) if (s > 0).any() else 0),
        qty_received=("qty_received", "sum"), defect_qty=("defect_qty", "sum")).reset_index()
    agg["defect_rate_pct"] = (agg.defect_qty / agg.qty_received * 100).round(2)
    open_agg = pos[pos.open_qty > 0].groupby("supplier_id").agg(
        open_po_lines=("po_id", "size"), open_po_value_inr=("open_value_inr", "sum")).reset_index()
    out = suppliers.merge(agg, on="supplier_id").merge(open_agg, on="supplier_id", how="left")
    out["reliability_grade"] = pd.cut(out.otif_pct, [0, 80, 85, 90, 100],
                                      labels=["D-At risk", "C-Watch", "B-Reliable", "A-Excellent"]).astype(str)
    return out.sort_values("otif_pct", ascending=False)


def build_actions(items, inventory, mrp, pos, risk) -> pd.DataFrame:
    item = items.set_index("part_id")
    risk_i = risk.set_index("part_id")
    actions = []

    def add(action_type, part_id, supplier_id, qty, value, need_date, eta,
            recommended, owner, detail):
        part = item.loc[part_id]
        days = (need_date - PLANNING_START).days if need_date else None
        score = risk_score(action_type, part.criticality, value, days)
        actions.append({
            "action_type": action_type, "priority": priority_band(score), "risk_score": score,
            "part_id": part_id, "part_name": part.part_name, "category": part.category,
            "criticality": part.criticality, "supplier_id": supplier_id,
            "qty": round(float(qty), 1), "value_inr": round(float(value), 2),
            "need_date": need_date, "current_eta": eta, "recommended_date": recommended,
            "action_owner": owner, "detail": detail})

    # 1) Planned orders whose release is already past-due / inside lead time.
    # One consolidated action per part (first occurrence): later past-due
    # releases for the same part are covered by the same expedite programme.
    seen_expedite, seen_shortage = set(), set()
    for r in mrp[(mrp.planned_order_receipt > 0)].itertuples():
        part = item.loc[r.part_id]
        need = week_start(r.week)
        if r.release_past_due and r.part_id not in seen_expedite:
            seen_expedite.add(r.part_id)
            add("EXPEDITE_NEW_ORDER", r.part_id, part.primary_supplier_id,
                r.planned_order_receipt, r.planned_order_receipt * part.unit_cost_inr,
                need, None, need, "Buyer",
                f"Net requirement in week {r.week}; normal {part.lead_time_days}-day lead time "
                f"means release was due week {r.planned_release_week}. Expedite, split shipment, "
                f"or source from alternate {part.alternate_supplier_id}.")
        elif r.projected_shortage and r.part_id not in seen_shortage:
            seen_shortage.add(r.part_id)
            add("SHORTAGE_RISK", r.part_id, part.primary_supplier_id,
                r.planned_order_receipt, r.planned_order_receipt * part.unit_cost_inr,
                need, None, week_start(max(r.planned_release_week, 1)), "Planning",
                f"PAB goes negative in week {r.week} before planned receipt; release planned "
                f"order in week {r.planned_release_week} and confirm supplier capacity.")

    # 2) Open-PO level actions
    for po in pos[pos.open_qty > 0].itertuples():
        part = item.loc[po.part_id]
        r = risk_i.loc[po.part_id]
        need_week = r.first_below_safety_week
        need_date = week_start(int(need_week)) if pd.notna(need_week) else None
        timing = classify_po_timing(po.revised_eta, need_date, r.weeks_of_cover)
        if timing == "PULL_IN":
            add("PULL_IN", po.part_id, po.supplier_id, po.open_qty, po.open_value_inr,
                need_date, po.revised_eta, need_date - timedelta(days=2), "Buyer",
                f"{po.po_id} ETA {po.revised_eta} is after need date {need_date} "
                f"(stock breaches safety stock week {int(need_week)}). Pull in / part-ship.")
        elif timing == "PUSH_OUT":
            add("PUSH_OUT", po.part_id, po.supplier_id, po.open_qty, po.open_value_inr,
                None, po.revised_eta, po.revised_eta + timedelta(weeks=PUSH_OUT_DEFER_WEEKS), "Buyer",
                f"{po.po_id}: {r.weeks_of_cover:.1f} weeks of cover already; deferring {PUSH_OUT_DEFER_WEEKS} weeks "
                f"defers INR {po.open_value_inr:,.0f} of cash outflow without supply risk.")
        if po.revised_eta < PLANNING_START:
            add("OVERDUE_PO", po.part_id, po.supplier_id, po.open_qty, po.open_value_inr,
                po.promised_date, po.revised_eta, PLANNING_START, "Buyer",
                f"{po.po_id} promised {po.promised_date}, revised ETA {po.revised_eta} already "
                f"past with {po.open_qty} units open. Escalate and get firm date.")
        if po.ack_status != "Acknowledged":
            add("MISSING_ACK", po.part_id, po.supplier_id, po.open_qty, po.open_value_inr,
                None, po.revised_eta, PLANNING_START + timedelta(days=3), "Buyer",
                f"{po.po_id} acknowledgement status: {po.ack_status}. No firm supplier "
                f"commitment on qty/date/price.")
        if po.receipt_exception or po.billing_exception:
            kinds = [k for k, f in [("receipt qty/quality mismatch", po.receipt_exception),
                                    ("invoice price/qty mismatch", po.billing_exception)] if f]
            add("THREE_WAY_MATCH", po.part_id, po.supplier_id, po.received_qty,
                po.received_qty * po.unit_price_inr, None, po.revised_eta,
                PLANNING_START + timedelta(days=5), "Finance",
                f"{po.po_id}: {' + '.join(kinds)}. Hold payment until PO-receipt-invoice match clears.")

    # 3) Quality hold blocking available stock
    for snap in inventory[inventory.quality_hold_qty > 0].itertuples():
        part = item.loc[snap.part_id]
        add("QUALITY_HOLD", snap.part_id, part.primary_supplier_id, snap.quality_hold_qty,
            snap.quality_hold_qty * part.unit_cost_inr, None, None,
            PLANNING_START + timedelta(days=7), "Supplier Quality",
            f"{snap.quality_hold_qty} units on quality hold are excluded from available stock; "
            f"disposition (accept/rework/return) changes the MRP picture.")

    return (pd.DataFrame(actions)
            .sort_values(["risk_score", "value_inr"], ascending=False)
            .reset_index(drop=True))


def po_tracker(pos, items, risk) -> pd.DataFrame:
    df = pos.merge(items[["part_id", "part_name", "category", "criticality"]], on="part_id")
    risk_i = risk.set_index("part_id")
    df["eta_week"] = df.revised_eta.apply(eta_to_week)
    df["days_late_vs_promise"] = [(r - p).days for r, p in zip(df.revised_eta, df.promised_date)]
    df["overdue"] = (df.revised_eta < PLANNING_START) & (df.open_qty > 0)
    df["part_risk_status"] = df.part_id.map(risk_i.risk_status)
    df["timing_action"] = [
        classify_po_timing(r.revised_eta,
                           week_start(int(risk_i.loc[r.part_id].first_below_safety_week))
                           if pd.notna(risk_i.loc[r.part_id].first_below_safety_week) else None,
                           risk_i.loc[r.part_id].weeks_of_cover) if r.open_qty > 0 else "CLOSED"
        for r in df.itertuples()]
    return df.sort_values(["overdue", "revised_eta", "po_id"],
                          ascending=[False, True, True]).reset_index(drop=True)


def compute_kpis(items, mrp, actions, pos, risk, scorecard) -> dict:
    def act(t):
        return actions[actions.action_type == t]
    overdue = pos[(pos.revised_eta < PLANNING_START) & (pos.open_qty > 0)]
    kpis = {
        "planning_start": str(PLANNING_START), "horizon_weeks": 12,
        "parts": int(len(items)), "suppliers": int(scorecard.supplier_id.nunique()),
        "open_po_lines": int((pos.open_qty > 0).sum()),
        "open_po_value_inr": round(float(pos.loc[pos.open_qty > 0, "open_value_inr"].sum()), 2),
        "parts_at_risk": int((risk.risk_status.isin(["SHORTAGE", "BELOW SAFETY STOCK"])).sum()),
        "parts_projected_shortage": int((risk.risk_status == "SHORTAGE").sum()),
        "shortage_part_weeks": int(mrp.projected_shortage.sum()),
        "planned_order_value_inr": round(float(risk.planned_order_value_inr.sum()), 2),
        "past_due_planned_releases": int(mrp.release_past_due.sum()),
        "excess_inventory_value_inr": round(float(risk.excess_value_inr.sum()), 2),
        "overdue_po_lines": int(len(overdue)),
        "overdue_po_value_inr": round(float(overdue.open_value_inr.sum()), 2),
        "pull_in_actions": int(len(act("PULL_IN"))),
        "pull_in_value_inr": round(float(act("PULL_IN").value_inr.sum()), 2),
        "push_out_actions": int(len(act("PUSH_OUT"))),
        "working_capital_deferred_inr": round(float(act("PUSH_OUT").value_inr.sum()), 2),
        "expedite_actions": int(len(act("EXPEDITE_NEW_ORDER"))),
        "missing_ack_actions": int(len(act("MISSING_ACK"))),
        "three_way_match_exceptions": int(len(act("THREE_WAY_MATCH"))),
        "quality_hold_parts": int(len(act("QUALITY_HOLD"))),
        "total_actions": int(len(actions)),
        "p1_critical_actions": int((actions.priority == "P1-Critical").sum()),
        "median_weeks_of_cover": round(float(risk.weeks_of_cover.median()), 1),
        "excess_parts": int((risk.risk_status == "EXCESS").sum()),
        "healthy_parts": int((risk.risk_status == "HEALTHY").sum()),
        "avg_supplier_otif_pct": round(float(scorecard.otif_pct.mean()), 1),
        "avg_supplier_otd_pct": round(float(scorecard.otd_pct.mean()), 1),
        "worst_supplier": scorecard.iloc[-1].supplier_name,
        "worst_supplier_otif_pct": float(scorecard.iloc[-1].otif_pct),
        "worst_supplier_open_exposure_inr": round(float(scorecard.iloc[-1].open_po_value_inr), 2),
    }
    return kpis


def sensitivity(data, base_mrp, base_risk) -> dict:
    """Demand +20% scenario: rerun MRP, compare shortage exposure."""
    mrp2 = run_mrp(data["item_master"], data["inventory_snapshot"], data["mps_demand"],
                   data["bom"], data["open_purchase_orders"], demand_multiplier=1.2)
    risk2 = item_risk(data["item_master"], data["inventory_snapshot"], mrp2,
                      data["open_purchase_orders"])
    return {
        "scenario": "MPS demand +20% across all assemblies, supply unchanged",
        "base_parts_projected_shortage": int((base_risk.risk_status == "SHORTAGE").sum()),
        "scenario_parts_projected_shortage": int((risk2.risk_status == "SHORTAGE").sum()),
        "base_shortage_part_weeks": int(base_mrp.projected_shortage.sum()),
        "scenario_shortage_part_weeks": int(mrp2.projected_shortage.sum()),
        "base_planned_order_value_inr": round(float(base_risk.planned_order_value_inr.sum()), 2),
        "scenario_planned_order_value_inr": round(float(risk2.planned_order_value_inr.sum()), 2),
        "base_past_due_releases": int(base_mrp.release_past_due.sum()),
        "scenario_past_due_releases": int(mrp2.release_past_due.sum()),
    }


def main() -> None:
    PROC.mkdir(parents=True, exist_ok=True)
    data = load_raw()
    items, inv, pos = data["item_master"], data["inventory_snapshot"], data["open_purchase_orders"]
    mrp = run_mrp(items, inv, data["mps_demand"], data["bom"], pos)
    risk = item_risk(items, inv, mrp, pos)
    scorecard = supplier_scorecard(data["suppliers"], data["supplier_delivery_history"], pos)
    actions = build_actions(items, inv, mrp, pos, risk)
    tracker = po_tracker(pos, items, risk)
    kpis = compute_kpis(items, mrp, actions, pos, risk, scorecard)
    kpis["sensitivity_demand_plus_20pct"] = sensitivity(data, mrp, risk)

    mrp_out = mrp.merge(items[["part_id", "part_name", "category"]], on="part_id")
    for name, df in [("mrp_time_phased", mrp_out), ("exception_actions", actions),
                     ("po_tracker", tracker), ("item_risk", risk),
                     ("supplier_scorecard", scorecard)]:
        df.to_csv(PROC / f"{name}.csv", index=False)
        print(f"{name}: {len(df)} rows")
    (PROC / "kpi_summary.json").write_text(json.dumps(kpis, indent=2))
    print(json.dumps(kpis, indent=2))

    from reports import build_excel, build_html, update_readme, write_analysis
    build_excel(ROOT, kpis, mrp_out, actions, tracker, risk, scorecard)
    build_html(ROOT, kpis, actions, risk, scorecard, mrp_out)
    update_readme(ROOT, kpis)
    write_analysis(ROOT, kpis, risk, scorecard, actions)
    try:  # optional README preview image (needs matplotlib)
        from make_preview import build_preview
        build_preview(ROOT, risk, mrp_out, actions, scorecard)
    except ImportError:
        print("matplotlib not installed: skipped docs/dashboard_preview.png")
    print("Excel + HTML dashboard + README KPI block written.")


if __name__ == "__main__":
    main()
