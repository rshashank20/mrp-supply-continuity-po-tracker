"""Streamlit dashboard for the MRP Supply Continuity & PO Tracker.

Run:  streamlit run app.py
Data: data/processed/*.csv produced by src/build_outputs.py
Synthetic manufacturing scenario — not real company data.
"""
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).parent
PROC = ROOT / "data" / "processed"

st.set_page_config(page_title="MRP Supply Continuity & PO Tracker", layout="wide")
st.title("MRP-Driven Supply Continuity & PO Tracker")
st.caption("12-week horizon · synthetic manufacturing scenario (seeded) — not real company data")


@st.cache_data
def load(name):
    return pd.read_csv(PROC / f"{name}.csv")


actions = load("exception_actions")
risk = load("item_risk")
tracker = load("po_tracker")
scorecard = load("supplier_scorecard")
mrp = load("mrp_time_phased")

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Parts at risk", int(risk.risk_status.isin(["SHORTAGE", "BELOW SAFETY STOCK"]).sum()))
c2.metric("P1-Critical actions", int((actions.priority == "P1-Critical").sum()))
c3.metric("Overdue POs", int(tracker.overdue.sum()))
c4.metric("Excess inventory", f"₹{risk.excess_value_inr.sum()/100000:.1f} L")
push = actions[actions.action_type == "PUSH_OUT"].value_inr.sum()
c5.metric("Cash deferred (push-outs)", f"₹{push/100000:.1f} L")

st.subheader("Exception actions")
col_a, col_b, col_c = st.columns(3)
types = col_a.multiselect("Action type", sorted(actions.action_type.unique()))
owners = col_b.multiselect("Owner", sorted(actions.action_owner.unique()))
min_score = col_c.slider("Minimum risk score", 0, 100, 0)
view = actions[actions.risk_score >= min_score]
if types:
    view = view[view.action_type.isin(types)]
if owners:
    view = view[view.action_owner.isin(owners)]
st.dataframe(view, use_container_width=True, hide_index=True)

st.subheader("Inventory cover vs excess value (top excess parts)")
st.bar_chart(risk.nlargest(12, "excess_value_inr").set_index("part_name").excess_value_inr)

st.subheader("Supplier OTIF %")
st.bar_chart(scorecard.set_index("supplier_name").otif_pct)
st.dataframe(scorecard, use_container_width=True, hide_index=True)

st.subheader("Part MRP drill-down")
part = st.selectbox("Part", sorted(mrp.part_id.unique()))
st.dataframe(mrp[mrp.part_id == part], use_container_width=True, hide_index=True)
st.line_chart(mrp[mrp.part_id == part].set_index("week")[
    ["gross_requirement", "projected_available_balance", "safety_stock"]])
