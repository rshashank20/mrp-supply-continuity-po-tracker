"""Hand-checkable tests for MRP formulas, lot sizing and PO timing rules."""
from datetime import date

import pandas as pd

from mrp_engine import (classify_po_timing, eta_to_week, gross_requirements, lot_size,
                        net_requirement, priority_band, risk_score, run_mrp,
                        scheduled_receipts)


def test_net_requirement_worked_example():
    # Gross 200, safety 30, available 30, scheduled receipts 80 -> order 120.
    assert net_requirement(200, 30, 30, 80) == 120


def test_net_requirement_never_negative():
    assert net_requirement(50, 10, 100, 100) == 0


def test_lot_sizing_moq_and_multiple():
    assert lot_size(0, moq=50, lot_multiple=25) == 0
    assert lot_size(10, moq=50, lot_multiple=25) == 50     # MOQ binds
    assert lot_size(121, moq=50, lot_multiple=25) == 125   # round up to multiple
    assert lot_size(120, moq=1, lot_multiple=1) == 120     # lot-for-lot


def test_eta_to_week_buckets_and_overdue():
    assert eta_to_week(pd.Timestamp("2026-12-01")) == 1    # overdue lands in week 1
    assert eta_to_week(pd.Timestamp("2026-12-14")) == 1
    assert eta_to_week(pd.Timestamp("2026-12-20")) == 1    # Sunday of week 1
    assert eta_to_week(pd.Timestamp("2026-12-21")) == 2


def test_gross_requirement_scrap_and_demand_multiplier():
    mps = pd.DataFrame([{"assembly_id": "A", "week": 1, "demand_qty": 100}])
    bom = pd.DataFrame([{"assembly_id": "A", "part_id": "P", "usage_qty": 2, "scrap_factor_pct": 5}])
    assert abs(gross_requirements(mps, bom).gross_qty.iloc[0] - 210) < 1e-9
    assert abs(gross_requirements(mps, bom, 1.2).gross_qty.iloc[0] - 252) < 1e-9


def test_scheduled_receipts_filters_and_buckets():
    pos = pd.DataFrame([
        {"part_id": "P", "open_qty": 0, "revised_eta": date(2026, 12, 30)},   # closed line
        {"part_id": "P", "open_qty": 10, "revised_eta": date(2026, 12, 1)},   # overdue -> week 1
        {"part_id": "P", "open_qty": 5, "revised_eta": date(2026, 12, 28)},   # week 3
        {"part_id": "P", "open_qty": 99, "revised_eta": date(2027, 4, 1)},    # beyond horizon
    ])
    got = scheduled_receipts(pos).set_index("week").scheduled_receipt_qty.to_dict()
    assert got == {1: 10, 3: 5}


def _mini_inputs():
    items = pd.DataFrame([{
        "part_id": "P001", "part_name": "Seal Kit", "category": "Machined Parts",
        "unit_cost_inr": 1000, "lead_time_days": 14, "moq": 10, "lot_multiple": 10,
        "safety_stock": 30, "primary_supplier_id": "SUP01",
        "alternate_supplier_id": "SUP02", "criticality": "Critical"}])
    inventory = pd.DataFrame([{"part_id": "P001", "on_hand_qty": 50,
                               "allocated_qty": 20, "quality_hold_qty": 0}])
    mps = pd.DataFrame([{"assembly_id": "ASM01", "week": 1, "demand_qty": 100}])   # 2 per assembly -> gross 200
    bom = pd.DataFrame([{"assembly_id": "ASM01", "part_id": "P001",
                         "usage_qty": 2, "scrap_factor_pct": 0}])
    pos = pd.DataFrame([{"part_id": "P001", "open_qty": 80, "revised_eta": date(2026, 12, 14)}])
    return items, inventory, mps, bom, pos


def test_pab_and_planned_order_week1():
    mrp = run_mrp(*_mini_inputs())
    w1 = mrp[mrp.week == 1].iloc[0]
    assert w1.pab_before_planned == -90          # 30 + 80 - 200
    assert w1.projected_shortage
    assert w1.net_requirement == 120             # 30 - (-90)
    assert w1.planned_order_receipt == 120
    assert w1.projected_available_balance == 30  # restored to safety stock
    assert w1.planned_release_week == -1         # 14-day lead time -> 1 - 2 = -1
    assert w1.release_past_due


def test_quality_hold_excluded_from_available():
    items, inventory, mps, bom, pos = _mini_inputs()
    inventory.loc[0, "quality_hold_qty"] = 30   # available drops 30 -> 0
    mrp = run_mrp(items, inventory, mps, bom, pos)
    assert mrp[mrp.week == 1].iloc[0].pab_before_planned == -120


def test_classify_pull_in_and_push_out():
    start = date(2026, 12, 14)
    assert classify_po_timing(date(2027, 1, 20), date(2027, 1, 4), 2.0, start) == "PULL_IN"
    # >12 weeks cover and PO arrives within 4 weeks -> push out.
    assert classify_po_timing(date(2026, 12, 28), None, 14.0, start) == "PUSH_OUT"
    assert classify_po_timing(date(2026, 12, 28), date(2027, 1, 18), 4.0, start) == "ON_TRACK"
    assert classify_po_timing(date(2027, 2, 15), None, 14.0, start) == "ON_TRACK"


def test_pull_in_and_push_out_are_mutually_exclusive_at_cover_boundary():
    start = date(2026, 12, 14)
    late_eta, need = date(2027, 1, 20), date(2027, 1, 4)
    assert classify_po_timing(late_eta, need, 12.0, start) == "PULL_IN"      # 12.0 is not excess
    assert classify_po_timing(late_eta, need, 12.1, start) != "PULL_IN"      # excess parts are never pulled in
    assert classify_po_timing(date(2026, 12, 28), None, 12.0, start) == "ON_TRACK"
    assert classify_po_timing(date(2026, 12, 28), None, 12.1, start) == "PUSH_OUT"


def test_risk_score_ordering_and_bounds():
    urgent = risk_score("EXPEDITE_NEW_ORDER", "Critical", 600_000, -5)
    minor = risk_score("PUSH_OUT", "Minor", 5_000, None)
    assert urgent > minor
    assert 0 <= minor <= urgent <= 100


def test_priority_band_thresholds():
    assert [priority_band(x) for x in (80, 79, 62, 61, 45, 44)] == [
        "P1-Critical", "P2-High", "P2-High", "P3-Medium", "P3-Medium", "P4-Low"]
