"""Hand-checkable tests for MRP formulas and PO timing classification."""
import sys
from datetime import date
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mrp_engine import (classify_po_timing, lot_size, net_requirement,  # noqa: E402
                        risk_score, run_mrp)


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


def _mini_inputs():
    items = pd.DataFrame([{
        "part_id": "P001", "part_name": "Seal Kit", "category": "Machined Parts",
        "unit_cost_inr": 1000, "lead_time_days": 14, "moq": 10, "lot_multiple": 10,
        "safety_stock": 30, "primary_supplier_id": "SUP01",
        "alternate_supplier_id": "SUP02", "criticality": "Critical"}])
    inventory = pd.DataFrame([{"part_id": "P001", "on_hand_qty": 50,
                               "allocated_qty": 20, "quality_hold_qty": 0}])
    # 100 assemblies in week 1, 2 seal kits each -> gross 200.
    mps = pd.DataFrame([{"assembly_id": "ASM01", "week": 1, "demand_qty": 100}])
    bom = pd.DataFrame([{"assembly_id": "ASM01", "part_id": "P001",
                         "usage_qty": 2, "scrap_factor_pct": 0}])
    pos = pd.DataFrame([{"part_id": "P001", "open_qty": 80,
                         "revised_eta": date(2026, 12, 14)}])  # week 1 receipt
    return items, inventory, mps, bom, pos


def test_pab_and_planned_order_week1():
    mrp = run_mrp(*_mini_inputs())
    w1 = mrp[mrp.week == 1].iloc[0]
    # Available 30 + receipts 80 - gross 200 = -90 (shortage before planned)
    assert w1.pab_before_planned == -90
    assert w1.projected_shortage
    # Net = 30 - (-90) = 120, lot-sized to 120; PAB restored to safety stock.
    assert w1.net_requirement == 120
    assert w1.planned_order_receipt == 120
    assert w1.projected_available_balance == 30
    # 14-day lead time -> release week 1-2 = -1 -> past due / expedite.
    assert w1.planned_release_week == -1
    assert w1.release_past_due


def test_quality_hold_excluded_from_available():
    items, inventory, mps, bom, pos = _mini_inputs()
    inventory.loc[0, "quality_hold_qty"] = 30  # available drops 30 -> 0
    mrp = run_mrp(items, inventory, mps, bom, pos)
    assert mrp[mrp.week == 1].iloc[0].pab_before_planned == -120


def test_classify_pull_in_and_push_out():
    start = date(2026, 12, 14)
    # ETA after need date -> pull in, regardless of cover.
    assert classify_po_timing(date(2027, 1, 20), date(2027, 1, 4), 2.0, start) == "PULL_IN"
    # >8 weeks cover and PO arrives within 4 weeks -> push out.
    assert classify_po_timing(date(2026, 12, 28), None, 14.0, start) == "PUSH_OUT"
    # Healthy cover, ETA before need -> on track.
    assert classify_po_timing(date(2026, 12, 28), date(2027, 1, 18), 4.0, start) == "ON_TRACK"
    # Excess cover but PO arrives late in horizon -> not a push-out candidate.
    assert classify_po_timing(date(2027, 2, 15), None, 14.0, start) == "ON_TRACK"


def test_risk_score_ordering():
    urgent = risk_score("EXPEDITE_NEW_ORDER", "Critical", 600_000, -5)
    minor = risk_score("PUSH_OUT", "Minor", 5_000, None)
    assert urgent > minor
    assert 0 <= minor <= urgent <= 100
