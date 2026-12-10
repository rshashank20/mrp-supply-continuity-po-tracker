"""Generate a reproducible SYNTHETIC manufacturing scenario dataset.

This is not real company data. It models a precision / semiconductor-
equipment-style factory buying machined parts, electronics, sensors,
pneumatics, cables and fasteners, so the MRP / PO-tracking logic can be
demonstrated and audited end to end. Fixed seed => identical output.
"""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
PLANNING_START = date(2026, 12, 14)  # Monday; week 1 starts here
HORIZON_WEEKS = 12
ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"

SUPPLIERS = [
    # id, name (fictional), categories, base OTIF, defect %, lead-time CV
    ("SUP01", "PrecisionWorks Components", ["Machined Parts"], 0.93, 0.8, 0.15),
    ("SUP02", "Apex CNC Systems", ["Machined Parts", "Fasteners"], 0.86, 1.6, 0.28),
    ("SUP03", "VoltEdge Electronics", ["Electronics"], 0.91, 0.5, 0.18),
    ("SUP04", "CircuitNest India", ["Electronics", "Cables & Harness"], 0.82, 1.9, 0.35),
    ("SUP05", "SenseCore Instruments", ["Sensors"], 0.95, 0.4, 0.12),
    ("SUP06", "PneumaFlow Controls", ["Pneumatics"], 0.89, 1.1, 0.22),
    ("SUP07", "AirLogic Valves", ["Pneumatics", "Sensors"], 0.78, 2.6, 0.42),
    ("SUP08", "HarnessPro Cables", ["Cables & Harness"], 0.90, 0.9, 0.20),
    ("SUP09", "TorqueFast Hardware", ["Fasteners"], 0.96, 0.6, 0.10),
    ("SUP10", "MechaSeal Industries", ["Machined Parts", "Pneumatics"], 0.84, 1.4, 0.30),
    ("SUP11", "OptiSignal Devices", ["Sensors", "Electronics"], 0.88, 1.2, 0.25),
    ("SUP12", "GlobalParts Sourcing", ["Fasteners", "Cables & Harness", "Electronics"], 0.75, 3.1, 0.48),
]

PART_TEMPLATES = {
    "Machined Parts": ["Vacuum Flange", "Chamber Bracket", "Precision Shaft", "Mounting Plate",
                       "Valve Body", "Heat Sink Block", "Guide Rail Block", "Seal Housing",
                       "Motor Adapter", "Alignment Fixture", "Gas Manifold Block", "Bearing Housing"],
    "Electronics": ["Controller PCB", "Power Supply Module", "Stepper Driver", "I/O Expansion Board",
                    "Signal Amplifier", "Relay Module", "Encoder Interface", "Heater Controller",
                    "Safety Interlock Board", "Communication Gateway"],
    "Sensors": ["Pressure Transducer", "Temperature Sensor RTD", "Flow Sensor", "Proximity Sensor",
                "Vacuum Gauge Sensor", "Position Encoder", "Humidity Sensor", "Current Sensor",
                "Optical Limit Sensor", "Level Sensor"],
    "Pneumatics": ["Solenoid Valve", "Pneumatic Cylinder", "Pressure Regulator", "Flow Control Valve",
                   "Air Filter Regulator", "Vacuum Ejector", "Check Valve", "Fitting Manifold",
                   "Proportional Valve", "Quick Exhaust Valve"],
    "Cables & Harness": ["Motor Power Cable", "Sensor Harness", "Control Panel Harness", "Ethernet Cable Assembly",
                         "Heater Cable", "Encoder Cable", "Grounding Strap", "Interconnect Harness",
                         "Power Distribution Cable", "Signal Cable Assembly"],
    "Fasteners": ["SHCS Bolt M6 SS", "Hex Nut M8 SS", "Flat Washer M6", "Threaded Insert M5",
                  "Dowel Pin 6mm", "Spring Washer M8", "Cable Tie Pack", "Panel Screw M4"],
}
COST_RANGE = {  # INR unit cost range by category
    "Machined Parts": (1200, 26000), "Electronics": (2500, 38000), "Sensors": (1500, 24000),
    "Pneumatics": (700, 15000), "Cables & Harness": (350, 6500), "Fasteners": (15, 300),
}
LEAD_RANGE = {  # supplier lead time, days
    "Machined Parts": (21, 49), "Electronics": (28, 63), "Sensors": (21, 49),
    "Pneumatics": (14, 42), "Cables & Harness": (14, 35), "Fasteners": (7, 21),
}
ASSEMBLIES = [
    ("ASM01", "Vacuum Chamber Module", 4), ("ASM02", "Gas Delivery Panel", 6),
    ("ASM03", "Wafer Handling Stage", 3), ("ASM04", "Thermal Control Unit", 5),
    ("ASM05", "Pneumatic Control Cabinet", 7), ("ASM06", "Sensor Integration Rack", 5),
]


def week_start(week: int) -> date:
    """1-indexed planning week -> Monday date."""
    return PLANNING_START + timedelta(weeks=week - 1)


def generate() -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(SEED)

    suppliers = pd.DataFrame([
        {"supplier_id": s[0], "supplier_name": s[1], "categories": "; ".join(s[2]),
         "base_otif": s[3], "base_defect_rate_pct": s[4], "lead_time_cv": s[5],
         "payment_terms_days": int(rng.choice([30, 45, 60]))}
        for s in SUPPLIERS])

    # ---- Item master: 60 purchased parts ----
    parts = []
    pid = 0
    for category, names in PART_TEMPLATES.items():
        cat_suppliers = [s for s in SUPPLIERS if category in s[2]]
        for name in names:
            pid += 1
            primary = cat_suppliers[rng.integers(len(cat_suppliers))]
            alternates = [s for s in cat_suppliers if s[0] != primary[0]]
            alternate = alternates[rng.integers(len(alternates))] if alternates else primary
            lo, hi = COST_RANGE[category]
            cost = float(np.exp(rng.uniform(np.log(lo), np.log(hi))))
            lead = int(rng.integers(*LEAD_RANGE[category]))
            if category == "Fasteners":
                moq, lot = int(rng.choice([200, 500, 1000])), int(rng.choice([100, 250]))
            elif cost > 20000:
                moq, lot = int(rng.choice([1, 2, 5])), 1
            elif cost > 5000:
                moq, lot = int(rng.choice([5, 10, 20])), int(rng.choice([1, 5]))
            else:
                moq, lot = int(rng.choice([20, 50, 100])), int(rng.choice([5, 10, 25]))
            parts.append({
                "part_id": f"P{pid:03d}", "part_name": name, "category": category,
                "unit_cost_inr": round(cost, 2), "lead_time_days": lead,
                "moq": moq, "lot_multiple": lot,
                "primary_supplier_id": primary[0], "alternate_supplier_id": alternate[0],
                "criticality": rng.choice(["Critical", "Major", "Minor"], p=[0.3, 0.45, 0.25]),
            })
    items = pd.DataFrame(parts)
    assert len(items) == 60

    # ---- BOM: common parts shared across assemblies ----
    bom_rows = []
    # popularity weights: a few common parts appear in many assemblies
    weights = rng.gamma(shape=1.2, scale=1.0, size=len(items))
    weights /= weights.sum()
    for asm_id, _name, _base in ASSEMBLIES:
        n_parts = int(rng.integers(16, 23))
        chosen = rng.choice(items.index.values, size=n_parts, replace=False, p=weights)
        for idx in chosen:
            part = items.iloc[idx]
            usage = (int(rng.choice([4, 8, 12, 16, 24])) if part.category == "Fasteners"
                      else int(rng.choice([1, 1, 1, 2, 2, 3, 4])))
            bom_rows.append({
                "assembly_id": asm_id, "part_id": part.part_id, "usage_qty": usage,
                "scrap_factor_pct": round(float(rng.uniform(0, 4)), 2),
            })
    bom = pd.DataFrame(bom_rows).drop_duplicates(["assembly_id", "part_id"])
    # Every purchased part must be consumed by at least one assembly,
    # otherwise it has zero demand and meaningless cover/excess numbers.
    missing = sorted(set(items.part_id) - set(bom.part_id))
    extra = []
    for part_id in missing:
        part = items[items.part_id == part_id].iloc[0]
        extra.append({"assembly_id": ASSEMBLIES[rng.integers(len(ASSEMBLIES))][0],
                      "part_id": part_id,
                      "usage_qty": int(rng.choice([8, 16])) if part.category == "Fasteners" else 1,
                      "scrap_factor_pct": round(float(rng.uniform(0, 3)), 2)})
    if extra:
        bom = pd.concat([bom, pd.DataFrame(extra)], ignore_index=True)

    # Weekly gross demand per part drives safety stock + inventory realism.
    assemblies = pd.DataFrame(ASSEMBLIES, columns=["assembly_id", "assembly_name", "base_weekly_demand"])
    mps_rows = []
    for _, asm in assemblies.iterrows():
        for wk in range(1, HORIZON_WEEKS + 1):
            seasonal = 1 + 0.18 * np.sin(wk / 2.2) + (0.25 if wk >= 9 else 0)  # demand ramp late horizon
            qty = max(1, int(round(asm.base_weekly_demand * seasonal * rng.uniform(0.75, 1.3))))
            mps_rows.append({"assembly_id": asm.assembly_id, "week": wk,
                             "week_start": week_start(wk), "demand_qty": qty})
    mps = pd.DataFrame(mps_rows)

    gross = (mps.merge(bom, on="assembly_id")
             .assign(g=lambda d: d.demand_qty * d.usage_qty * (1 + d.scrap_factor_pct / 100))
             .groupby("part_id").g.sum())
    avg_weekly = (gross / HORIZON_WEEKS).reindex(items.part_id).fillna(0.5)

    # Safety stock ~ demand during lead-time variability buffer (documented in README)
    sup_cv = suppliers.set_index("supplier_id").lead_time_cv
    items["avg_weekly_demand"] = items.part_id.map(avg_weekly).round(2)
    items["safety_stock"] = [
        max(1, int(np.ceil(avg_weekly[p] * np.sqrt(lt / 7) * cv * 1.65)))
        for p, lt, cv in zip(items.part_id, items.lead_time_days,
                             items.primary_supplier_id.map(sup_cv))]
    annual_value = items.avg_weekly_demand * 52 * items.unit_cost_inr
    items["abc_class"] = pd.cut(annual_value.rank(pct=True), [0, 0.5, 0.8, 1.0],
                                labels=["C", "B", "A"]).astype(str)

    # ---- Inventory snapshot ----
    inv_rows = []
    for _, part in items.iterrows():
        weekly = max(avg_weekly[part.part_id], 0.5)
        cover_weeks = float(rng.choice([rng.uniform(0.5, 2.5), rng.uniform(2.5, 7.0), rng.uniform(7.0, 12.0)],
                                       p=[0.25, 0.60, 0.15]))  # some tight, some excess
        on_hand = int(cover_weeks * weekly + rng.uniform(0, weekly))
        allocated = int(on_hand * rng.uniform(0, 0.45))
        quality_hold = int(on_hand * rng.uniform(0.05, 0.3)) if rng.random() < 0.18 else 0
        quality_hold = min(quality_hold, max(on_hand - allocated, 0))
        inv_rows.append({"part_id": part.part_id, "on_hand_qty": on_hand,
                         "allocated_qty": allocated, "quality_hold_qty": quality_hold,
                         "warehouse": rng.choice(["Stores-A", "Stores-B", "Bonded Stores"])})
    inventory = pd.DataFrame(inv_rows)

    # ---- Open purchase orders (~180 lines) ----
    po_rows = []
    part_weights = (np.sqrt(items.avg_weekly_demand) + 1)  # log-ish: fasteners must not hog all POs
    part_weights = (part_weights / part_weights.sum()).values
    for i in range(1, 181):
        part = items.iloc[rng.choice(len(items), p=part_weights)]
        supplier_id = part.primary_supplier_id if rng.random() < 0.82 else part.alternate_supplier_id
        sup = suppliers[suppliers.supplier_id == supplier_id].iloc[0]
        weekly = max(avg_weekly[part.part_id], 0.5)
        qty = int(max(part.moq, np.ceil(weekly * rng.uniform(1.0, 4.0) / part.lot_multiple) * part.lot_multiple))
        eta_offset = int(rng.choice([rng.integers(-21, 0), rng.integers(0, 29), rng.integers(29, 78)],
                                    p=[0.15, 0.45, 0.40]))
        promised = PLANNING_START + timedelta(days=eta_offset)
        order_date = promised - timedelta(days=int(part.lead_time_days * rng.uniform(0.9, 1.1)))
        # Supplier reliability drives slippage of the revised ETA.
        slip_days = 0
        if rng.random() > sup.base_otif:
            slip_days = int(rng.integers(4, 24) * (0.6 + sup.lead_time_cv))
        revised = promised + timedelta(days=slip_days)
        received = 0
        if revised < PLANNING_START + timedelta(days=7) and rng.random() < 0.6:
            received = int(qty * rng.uniform(0.3, 0.9))  # partial receipts on old POs
        open_qty = qty - received
        ack = rng.choice(["Acknowledged", "Acknowledged", "Acknowledged", "Pending", "Revised date proposed"],
                         p=[0.72, 0.05, 0.03, 0.12, 0.08]) if slip_days else \
            rng.choice(["Acknowledged", "Pending"], p=[0.88, 0.12])
        po_rows.append({
            "po_id": f"PO{26000 + i}", "po_line": 1, "part_id": part.part_id,
            "supplier_id": supplier_id, "order_date": order_date,
            "promised_date": promised, "revised_eta": revised,
            "ordered_qty": qty, "received_qty": received, "open_qty": open_qty,
            "unit_price_inr": round(part.unit_cost_inr * float(rng.uniform(0.94, 1.09)), 2),
            "ack_status": ack,
            "receipt_exception": bool(received > 0 and rng.random() < 0.28),
            "billing_exception": bool(received > 0 and rng.random() < 0.22),
            "buyer": rng.choice(["Buyer-1", "Buyer-2", "Buyer-3"]),
        })
    pos = pd.DataFrame(po_rows)
    pos["open_value_inr"] = (pos.open_qty * pos.unit_price_inr).round(2)

    # ---- Supplier delivery history (last ~6 months, for scorecard) ----
    hist_rows = []
    for _, sup in suppliers.iterrows():
        for _ in range(int(rng.integers(35, 70))):
            promised = PLANNING_START - timedelta(days=int(rng.integers(7, 180)))
            on_time = rng.random() < sup.base_otif
            delay = 0 if on_time else int(rng.integers(2, 30) * (0.6 + sup.lead_time_cv))
            qty = int(rng.integers(5, 500))
            defects = int(rng.binomial(qty, min(sup.base_defect_rate_pct / 100, 0.2)))
            hist_rows.append({"supplier_id": sup.supplier_id, "promised_date": promised,
                              "actual_date": promised + timedelta(days=delay),
                              "delay_days": delay, "qty_received": qty, "defect_qty": defects,
                              "in_full": bool(rng.random() < 0.94)})
    history = pd.DataFrame(hist_rows)

    return {"suppliers": suppliers, "item_master": items, "assemblies": assemblies,
            "bom": bom, "mps_demand": mps, "inventory_snapshot": inventory,
            "open_purchase_orders": pos, "supplier_delivery_history": history}


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    for name, df in generate().items():
        df.to_csv(RAW / f"{name}.csv", index=False)
        print(f"{name}: {len(df)} rows -> data/raw/{name}.csv")


if __name__ == "__main__":
    main()
