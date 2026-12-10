"""Time-phased MRP engine + exception classification.

Core logic (weekly buckets, single-level BOM explosion):

    Gross requirement(w)   = sum over assemblies of MPS(w) x usage x (1 + scrap%)
    Available stock        = on-hand - allocated - quality hold
    PAB before planned(w)  = PAB(w-1) + scheduled receipts(w) - gross(w)
    Net requirement(w)     = max(0, safety stock - PAB before planned(w))
    Planned order receipt  = lot-size(net requirement)   [MOQ + lot multiple]
    PAB(w)                 = PAB before planned(w) + planned order receipt(w)
    Planned order release  = receipt week - ceil(lead time days / 7)

A planned release before week 1 is past-due: the part cannot be covered
by a normal-lead-time order, so it becomes an expedite / pull-in action.
"""
from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np
import pandas as pd

PLANNING_START = date(2026, 12, 14)   # Monday; week 1 starts here
HORIZON_WEEKS = 12
EXCESS_COVER_WEEKS = 12      # above this, supply is "excess" (push-out candidate)
PULL_IN_TOLERANCE_DAYS = 7   # ETA later than need date + this => pull-in
PUSH_OUT_WINDOW_WEEKS = 4    # push-out only if the PO lands within this window
PUSH_OUT_DEFER_WEEKS = 4     # how far a push-out defers the receipt


def week_start(week: int) -> date:
    return PLANNING_START + timedelta(weeks=week - 1)


def eta_to_week(eta: pd.Timestamp) -> int:
    """Map an ETA date to a planning week. Overdue ETAs land in week 1
    (they are assumed to arrive immediately, and flagged separately)."""
    days = (pd.Timestamp(eta).date() - PLANNING_START).days
    return max(1, days // 7 + 1)


def net_requirement(gross: float, safety_stock: float, available: float,
                    scheduled_receipts: float) -> float:
    """Single-period net requirement: what must still be arranged."""
    return max(0.0, gross + safety_stock - available - scheduled_receipts)


def lot_size(net_req: float, moq: int, lot_multiple: int) -> int:
    """Round a net requirement up to MOQ and lot multiple. 0 stays 0."""
    if net_req <= 0:
        return 0
    qty = max(math.ceil(net_req), moq)
    if lot_multiple > 1:
        qty = math.ceil(qty / lot_multiple) * lot_multiple
    return int(qty)


def gross_requirements(mps: pd.DataFrame, bom: pd.DataFrame,
                       demand_multiplier: float = 1.0) -> pd.DataFrame:
    """Explode MPS through the BOM -> gross requirement per part per week."""
    merged = mps.merge(bom, on="assembly_id")
    merged["gross_qty"] = (merged.demand_qty * demand_multiplier * merged.usage_qty
                           * (1 + merged.scrap_factor_pct / 100))
    return (merged.groupby(["part_id", "week"], as_index=False).gross_qty.sum())


def scheduled_receipts(pos: pd.DataFrame) -> pd.DataFrame:
    """Open PO quantities bucketed by revised-ETA week (within horizon)."""
    df = pos[pos.open_qty > 0].copy()
    df["week"] = df.revised_eta.apply(eta_to_week)
    df = df[df.week <= HORIZON_WEEKS]
    return df.groupby(["part_id", "week"], as_index=False).open_qty.sum() \
             .rename(columns={"open_qty": "scheduled_receipt_qty"})


def run_mrp(items: pd.DataFrame, inventory: pd.DataFrame, mps: pd.DataFrame,
            bom: pd.DataFrame, pos: pd.DataFrame,
            demand_multiplier: float = 1.0) -> pd.DataFrame:
    """Full time-phased MRP table: one row per part per week."""
    gross = gross_requirements(mps, bom, demand_multiplier)
    receipts = scheduled_receipts(pos)
    gross_map = {(r.part_id, r.week): r.gross_qty for r in gross.itertuples()}
    sr_map = {(r.part_id, r.week): r.scheduled_receipt_qty for r in receipts.itertuples()}
    inv = inventory.set_index("part_id")

    rows = []
    for part in items.itertuples():
        snap = inv.loc[part.part_id]
        available = snap.on_hand_qty - snap.allocated_qty - snap.quality_hold_qty
        pab = float(available)
        lead_weeks = math.ceil(part.lead_time_days / 7)
        for week in range(1, HORIZON_WEEKS + 1):
            g = float(gross_map.get((part.part_id, week), 0.0))
            sr = float(sr_map.get((part.part_id, week), 0.0))
            pab_before = pab + sr - g
            net = max(0.0, part.safety_stock - pab_before)
            planned_receipt = lot_size(net, part.moq, part.lot_multiple)
            pab = pab_before + planned_receipt
            release_week = week - lead_weeks if planned_receipt > 0 else None
            rows.append({
                "part_id": part.part_id, "week": week, "week_start": week_start(week),
                "gross_requirement": round(g, 1), "scheduled_receipts": sr,
                "pab_before_planned": round(pab_before, 1),
                "safety_stock": part.safety_stock, "net_requirement": round(net, 1),
                "planned_order_receipt": planned_receipt,
                "projected_available_balance": round(pab, 1),
                "planned_release_week": release_week,
                "release_past_due": bool(planned_receipt > 0 and release_week < 1),
                "below_safety_stock": bool(pab_before < part.safety_stock),
                "projected_shortage": bool(pab_before < 0),
            })
    return pd.DataFrame(rows)


def classify_po_timing(eta: date, need_date: date | None, excess_cover_weeks: float,
                       planning_start: date = PLANNING_START) -> str:
    """Classify an open PO line for buyer action.

    PULL_IN  : ETA lands more than 7 days after the date the part is needed,
               and the part is not in excess (an excess part never needs
               supply pulled forward).
    PUSH_OUT : part has > 12 weeks of cover, no near-term need, and the PO
               arrives within 4 weeks, so cash can be deferred without
               hurting supply.
    ON_TRACK : neither.

    PULL_IN and PUSH_OUT are mutually exclusive by construction (cover <= 12
    vs. > 12 weeks), so one part never gets contradictory advice.
    """
    is_excess = excess_cover_weeks > EXCESS_COVER_WEEKS
    if (need_date is not None and not is_excess
            and eta > need_date + timedelta(days=PULL_IN_TOLERANCE_DAYS)):
        return "PULL_IN"
    near_term_need = need_date is not None and need_date <= planning_start + timedelta(weeks=6)
    if (is_excess and not near_term_need
            and eta <= planning_start + timedelta(weeks=PUSH_OUT_WINDOW_WEEKS)):
        return "PUSH_OUT"
    return "ON_TRACK"


def risk_score(action_type: str, criticality: str, value_inr: float,
               days_to_need: int | None) -> int:
    """Documented 0-100 priority score.

    Base by action type + criticality weight + value band + urgency.
    """
    base = {"EXPEDITE_NEW_ORDER": 45, "SHORTAGE_RISK": 42, "PULL_IN": 38,
            "OVERDUE_PO": 34, "QUALITY_HOLD": 26, "MISSING_ACK": 18,
            "THREE_WAY_MATCH": 16, "PUSH_OUT": 10}.get(action_type, 10)
    crit = {"Critical": 25, "Major": 14, "Minor": 5}.get(criticality, 5)
    value_pts = 15 if value_inr >= 500_000 else 10 if value_inr >= 100_000 \
        else 5 if value_inr >= 25_000 else 2
    if days_to_need is None:
        urgency = 4
    elif days_to_need < 0:
        urgency = 15
    elif days_to_need <= 14:
        urgency = 12
    elif days_to_need <= 35:
        urgency = 8
    else:
        urgency = 4
    return min(100, base + crit + value_pts + urgency)


def priority_band(score: int) -> str:
    return "P1-Critical" if score >= 80 else "P2-High" if score >= 62 \
        else "P3-Medium" if score >= 45 else "P4-Low"
