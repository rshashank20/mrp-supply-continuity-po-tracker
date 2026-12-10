"""Integration tests on the committed processed outputs (run build_outputs.py first)."""
import json
from pathlib import Path

import pandas as pd
import pytest

from generate_data import generate
from reports import KPI_END, KPI_START, analysis_md, kpi_block

ROOT = Path(__file__).resolve().parents[1]
PROC, RAW = ROOT / "data" / "processed", ROOT / "data" / "raw"
pytestmark = pytest.mark.skipif(not (PROC / "kpi_summary.json").exists(),
                                reason="run python src/build_outputs.py first")


def _p(name):
    return pd.read_csv(PROC / f"{name}.csv")


def test_mrp_identities_hold_for_every_row():
    mrp, items = _p("mrp_time_phased"), pd.read_csv(RAW / "item_master.csv").set_index("part_id")
    assert (mrp.groupby("part_id").week.nunique() == 12).all()
    assert (mrp.net_requirement >= 0).all()
    gap = mrp.projected_available_balance - (mrp.pab_before_planned + mrp.planned_order_receipt)
    assert gap.abs().max() < 0.2   # rounding only
    bought = mrp[mrp.planned_order_receipt > 0]
    moq, lot = items.loc[bought.part_id, "moq"].values, items.loc[bought.part_id, "lot_multiple"].values
    assert (bought.planned_order_receipt.values >= moq).all()
    assert ((lot == 1) | (bought.planned_order_receipt.values % lot == 0)).all()


def test_kpis_match_the_csvs():
    k, actions, tracker = json.loads((PROC / "kpi_summary.json").read_text()), _p("exception_actions"), _p("po_tracker")
    assert k["total_actions"] == len(actions)
    assert k["p1_critical_actions"] == (actions.priority == "P1-Critical").sum()
    assert k["pull_in_actions"] == (actions.action_type == "PULL_IN").sum()
    assert k["overdue_po_lines"] == tracker.overdue.sum()
    assert tracker.po_id.is_unique


def test_no_part_is_both_pulled_in_and_pushed_out():
    a = _p("exception_actions")
    assert not set(a[a.action_type == "PULL_IN"].part_id) & set(a[a.action_type == "PUSH_OUT"].part_id)


def test_otif_never_exceeds_on_time_delivery():
    s = _p("supplier_scorecard")
    assert (s.otif_pct <= s.otd_pct + 1e-9).all() and (s.otif_pct <= s.in_full_pct + 1e-9).all()


def test_generator_is_reproducible():
    a, b = generate(), generate()
    for name in a:
        pd.testing.assert_frame_equal(a[name], b[name])


def test_readme_headline_numbers_match_kpi_summary():
    k = json.loads((PROC / "kpi_summary.json").read_text())
    text = (ROOT / "README.md").read_text()
    assert kpi_block(k) in text, "README KPI block is stale: rerun python src/build_outputs.py"
    assert text.count(KPI_START) == 1 and text.count(KPI_END) == 1


def test_analysis_md_is_in_sync_with_data():
    k = json.loads((PROC / "kpi_summary.json").read_text())
    expected = analysis_md(k, _p("item_risk"), _p("supplier_scorecard"), _p("exception_actions"))
    assert (ROOT / "ANALYSIS.md").read_text() == expected, "ANALYSIS.md is stale: rerun build_outputs.py"
