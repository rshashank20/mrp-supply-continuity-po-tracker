"""Streamlit dashboard for the MRP Supply Continuity & PO Tracker.

Run:  streamlit run app.py
Data: data/processed/* produced by `python src/build_outputs.py`
Synthetic manufacturing scenario, not real company data.
"""
import json
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).parent
PROC = ROOT / "data" / "processed"

st.set_page_config(page_title="MRP Supply Continuity & PO Tracker", layout="wide")
st.title("MRP-Driven Supply Continuity & PO Tracker")

if not (PROC / "exception_actions.csv").exists():
    st.error("Processed data not found. Run `python src/build_outputs.py` first.")
    st.stop()


@st.cache_data
def load(name: str) -> pd.DataFrame:
    return pd.read_csv(PROC / f"{name}.csv")


def cr(v: float) -> str:
    return f"₹{v / 1e7:.2f} cr" if abs(v) >= 1e7 else f"₹{v / 1e5:.1f} L"


k = json.loads((PROC / "kpi_summary.json").read_text())
actions, risk, tracker = load("exception_actions"), load("item_risk"), load("po_tracker")
scorecard, mrp = load("supplier_scorecard"), load("mrp_time_phased")
st.caption(f"12-week horizon from {k['planning_start']} · synthetic manufacturing scenario (seeded), not real company data")

tab_over, tab_act, tab_heat, tab_po, tab_sup, tab_part = st.tabs(
    ["Overview", "Actions", "Shortage heatmap", "PO tracker", "Suppliers", "Part drill-down"])

with tab_over:
    a = st.columns(4)
    a[0].metric("Parts at risk", f"{k['parts_at_risk']} / {k['parts']}", f"{k['parts_projected_shortage']} in shortage", delta_color="off")
    a[1].metric("P1-Critical actions", k["p1_critical_actions"], f"of {k['total_actions']}", delta_color="off")
    a[2].metric("Overdue PO lines", k["overdue_po_lines"], cr(k["overdue_po_value_inr"]), delta_color="off")
    a[3].metric("Past-due releases", k["past_due_planned_releases"], f"{k['expedite_actions']} parts to expedite", delta_color="off")
    b = st.columns(4)
    b[0].metric("Pull-ins", k["pull_in_actions"], cr(k["pull_in_value_inr"]), delta_color="off")
    b[1].metric("Push-outs", k["push_out_actions"], f"{cr(k['working_capital_deferred_inr'])} cash deferred", delta_color="off")
    b[2].metric("Excess inventory", cr(k["excess_inventory_value_inr"]))
    b[3].metric("Avg supplier OTIF", f"{k['avg_supplier_otif_pct']}%", f"worst {k['worst_supplier_otif_pct']}%", delta_color="off")
    left, right = st.columns([1, 2])
    left.subheader("Actions by type")
    left.bar_chart(actions.action_type.value_counts())
    right.subheader("Work this first")
    right.dataframe(actions.head(10)[["priority", "risk_score", "action_type", "part_name", "supplier_id",
                                      "value_inr", "need_date", "action_owner"]], hide_index=True)
    s = k["sensitivity_demand_plus_20pct"]
    st.info(f"**Demand +20%:** parts in shortage {s['base_parts_projected_shortage']} → "
            f"{s['scenario_parts_projected_shortage']}, past-due releases {s['base_past_due_releases']} → "
            f"{s['scenario_past_due_releases']}. Supply cannot flex inside supplier lead times.")

with tab_act:
    c = st.columns(4)
    types = c[0].multiselect("Action type", sorted(actions.action_type.unique()))
    owners = c[1].multiselect("Owner", sorted(actions.action_owner.unique()))
    prios = c[2].multiselect("Priority", sorted(actions.priority.unique()))
    min_score = c[3].slider("Minimum risk score", 0, 100, 0)
    view = actions[actions.risk_score >= min_score]
    for col, chosen in (("action_type", types), ("action_owner", owners), ("priority", prios)):
        if chosen:
            view = view[view[col].isin(chosen)]
    st.caption(f"{len(view)} of {len(actions)} actions")
    st.dataframe(view, hide_index=True)
    st.download_button("Download filtered actions (CSV)", view.to_csv(index=False), "actions.csv", "text/csv")

with tab_heat:
    st.caption("Projected balance before planned orders. Red = shortage, amber = below safety stock.")
    n = st.slider("Parts shown", 5, 40, 20)
    at_risk = risk[risk.risk_status.isin(["SHORTAGE", "BELOW SAFETY STOCK"])].copy()
    at_risk["tier"] = at_risk.risk_status.ne("SHORTAGE").astype(int)
    ids = at_risk.sort_values(["tier", "first_shortage_week", "first_below_safety_week"]).head(n).part_name
    sub = mrp[mrp.part_name.isin(ids)]
    vals = sub.pivot(index="part_name", columns="week", values="pab_before_planned").loc[ids]
    flag = sub.pivot(index="part_name", columns="week", values="below_safety_stock").loc[ids].astype(bool)
    css = pd.DataFrame("", index=vals.index, columns=vals.columns)
    css = css.mask(flag, "background-color:#fde3b5").mask(vals < 0, "background-color:#f4a6a6;font-weight:600")
    st.dataframe(vals.style.apply(lambda _: css, axis=None).format("{:.0f}"))

with tab_po:
    c = st.columns(3)
    timing = c[0].multiselect("Timing action", sorted(tracker.timing_action.unique()))
    sup = c[1].multiselect("Supplier", sorted(tracker.supplier_id.unique()))
    only_overdue = c[2].checkbox("Overdue only")
    view = tracker
    if timing:
        view = view[view.timing_action.isin(timing)]
    if sup:
        view = view[view.supplier_id.isin(sup)]
    if only_overdue:
        view = view[view.overdue]
    st.caption(f"{len(view)} PO lines · open value {cr(view.open_value_inr.sum())}")
    st.dataframe(view, hide_index=True)

with tab_sup:
    st.dataframe(scorecard[["supplier_name", "categories", "deliveries", "otd_pct", "in_full_pct", "otif_pct",
                            "avg_delay_days", "defect_rate_pct", "open_po_lines", "open_po_value_inr",
                            "reliability_grade"]], hide_index=True)
    x, y = st.columns(2)
    x.subheader("OTIF % (on time and in full)")
    x.bar_chart(scorecard.set_index("supplier_name").otif_pct)
    y.subheader("Open PO exposure (INR)")
    y.bar_chart(scorecard.set_index("supplier_name").open_po_value_inr)

with tab_part:
    labels = (risk.part_id + " · " + risk.part_name).tolist()
    pick = st.selectbox("Part", labels)
    pid = pick.split(" · ")[0]
    r = risk[risk.part_id == pid].iloc[0]
    m = st.columns(4)
    m[0].metric("Status", r.risk_status)
    m[1].metric("Weeks of cover", r.weeks_of_cover)
    m[2].metric("Excess value", cr(r.excess_value_inr))
    m[3].metric("Lead time (days)", r.lead_time_days)
    part_mrp = mrp[mrp.part_id == pid]
    st.line_chart(part_mrp.set_index("week")[["gross_requirement", "projected_available_balance", "safety_stock"]])
    st.dataframe(part_mrp, hide_index=True)
    st.subheader("Open POs for this part")
    st.dataframe(tracker[tracker.part_id == pid][["po_id", "supplier_id", "promised_date", "revised_eta",
                                                 "open_qty", "open_value_inr", "ack_status", "timing_action"]],
                 hide_index=True)
