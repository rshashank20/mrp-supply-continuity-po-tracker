# MRP-Driven Supply Continuity & PO Tracker

A buyer’s exception-management system for a precision-equipment factory:
it explodes a 12-week production plan (MPS) through assembly BOMs, nets
demand against stock and open purchase orders week by week, and converts
the result into a **prioritised action list** — pull-ins, push-outs,
expedites, overdue-PO escalation, missing acknowledgements, quality-hold
disposition and 3-way-match payment holds — each with an owner, a need
date, a recommended date and a documented risk score.

> **Data honesty:** the dataset is a **reproducible synthetic manufacturing
> scenario** (fixed seed, generated in `src/generate_data.py`). It is not
> real company data and uses fictional supplier names. The value of the
> project is the MRP logic, exception rules and decision outputs, which
> transfer directly to real ERP extracts with the same schema.

## Headline findings (computed, traceable to `data/processed/`)

Planning horizon: 12 weeks from 14 Dec 2026 · 60 purchased parts ·
6 assemblies · 12 suppliers · 180 open PO lines worth **₹6.65 crore**.

| Finding | Number |
|---|---|
| Parts at risk (shortage or below safety stock inside lead time) | **31 of 60** |
| Parts with projected shortage (PAB < 0 before planned orders) | **11** (19 shortage part-weeks) |
| Planned orders required over 12 weeks | **₹1.59 crore** |
| Past-due planned releases (normal lead time already missed) | **41** across 23 parts |
| Pull-in actions (PO ETA > 7 days after need date) | **55 lines, ₹1.96 crore** |
| Push-out actions (>12 weeks cover, arriving within 4 weeks) | **55 lines, ₹2.07 crore cash deferred** |
| Excess inventory (supply above 12-week demand + safety stock) | **₹1.70 crore** |
| Overdue PO lines | **21 lines, ₹48.6 lakh** |
| Missing supplier acknowledgements | **24 lines** |
| 3-way-match exceptions (payment held) | **6 lines** |
| Parts with stock blocked on quality hold | **10** |
| Average supplier OTIF | **89.7%** (worst: GlobalParts Sourcing, 60.0%, ₹79.8 lakh open exposure) |

**The story:** total supply is not the problem — median cover is ~12.5
weeks. **Timing is.** The same factory simultaneously has 11 parts heading
into shortage and ₹1.70 crore of excess, because POs arrive in the wrong
weeks. The buyer’s highest-value moves are rescheduling (55 pull-ins,
55 push-outs), not placing more orders.

**Sensitivity — demand +20%, supply unchanged:** parts in shortage rise
11 → 20, shortage part-weeks 19 → 42, planned order value rises
₹1.59 cr → ₹2.55 cr (+61%), past-due releases 41 → 51. Inside supplier
lead times, supply cannot flex; the buffer is safety stock plus pull-ins
negotiated before the shortage week.

## Why this maps to a Buyer I role

| Buyer responsibility | Where it lives in this project |
|---|---|
| Ensure supply continuity for manufacturing | Time-phased MRP + shortage-risk actions (`mrp_time_phased.csv`) |
| Follow up orders, verify delivery, approve payment | PO tracker, overdue escalation, 3-way-match payment holds |
| Pull-ins / push-outs to meet MRP demand | Exception engine classification with need vs ETA dates |
| Drive inventory & E&Z reduction | Excess value per part, push-out working-capital deferral |
| RFQ / lowest cost with quality & reliability | Supplier scorecard (OTIF, defect rate, open exposure) |
| Resolve supply issues cross-functionally | Every action carries an owner: Buyer / Planning / Supplier Quality / Finance |
| Shortage, supplier-capability, PO management | Risk-scored action list (34 P1-Critical of 203 actions) |

## How the MRP engine works

Weekly buckets, single-level BOM explosion, per purchased part:

```
Gross requirement(w)  = Σ assemblies MPS(w) × BOM usage × (1 + scrap%)
Available stock       = on-hand − allocated − quality hold
PAB before planned(w) = PAB(w−1) + scheduled receipts(w) − gross(w)
Net requirement(w)    = max(0, safety stock − PAB before planned(w))
Planned receipt(w)    = lot-size(net requirement)   [MOQ + lot multiple]
PAB(w)                = PAB before planned(w) + planned receipt(w)
Planned release       = receipt week − ceil(lead time days / 7)
```

Safety stock ≈ `z(1.65) × avg weekly demand × √(lead-time weeks) × supplier
lead-time CV` — parts from unreliable suppliers carry more buffer.
Scheduled receipts are open PO quantities bucketed by revised-ETA week
(overdue ETAs land in week 1 and are flagged separately). A planned
release before week 1 is **past-due**: normal lead time can no longer
cover the need, so it becomes an expedite / alternate-source action.

Exception rules (all thresholds documented in `src/mrp_engine.py`):
pull-in if ETA > need date + 7 days; push-out if cover > 12 weeks, no
near-term need, and ETA within 4 weeks (defer 4 weeks); plus overdue,
missing-ack, quality-hold and 3-way-match flags. Risk score (0–100) =
action-type base + criticality + value band + urgency.

## Data model

Raw (`data/raw/`, generated): `item_master` (60 parts: category, ABC,
criticality, cost, lead time, MOQ, lot multiple, safety stock,
primary/alternate supplier) · `bom` (122 lines, common parts across
assemblies, scrap factor) · `mps_demand` (6 assemblies × 12 weeks) ·
`inventory_snapshot` (on-hand / allocated / quality hold) ·
`open_purchase_orders` (180 lines: promised vs revised ETA, ordered /
received / open qty, price, ack status, receipt & billing exceptions) ·
`suppliers` + `supplier_delivery_history` (OTIF / defect history).

Processed (`data/processed/`): `mrp_time_phased` (720 rows) ·
`exception_actions` (203) · `po_tracker` (180) · `item_risk` (60) ·
`supplier_scorecard` (12) · `kpi_summary.json`.

## Run it

```bash
pip install -r requirements.txt
python src/generate_data.py     # regenerate the synthetic scenario (seed 42)
python src/build_outputs.py     # MRP + actions + KPIs + Excel + HTML
pytest -q                       # formula / lot-sizing / classification tests
streamlit run app.py            # interactive dashboard
```

No-install viewing: open `dashboard.html` (self-contained) or
`MRP_Supply_Continuity_PO_Tracker.xlsx` (README, KPI dashboard, Actions,
MRP, PO Tracker, Item Risk, Supplier Scorecard, Data Dictionary).

## Assumptions & limitations

- Synthetic scenario data with fictional suppliers; parameters (lead
  times, OTIF, costs) are realistic ranges, not measurements.
- Single-level BOM (purchased parts only); no sub-assembly MRP levels,
  capacity constraints, or supplier capacity limits.
- Weekly buckets; demand is MPS-driven with no forecast-error model
  beyond the +20% sensitivity scenario.
- Overdue PO receipts are assumed to arrive in week 1; in reality the
  buyer must confirm a firm date — hence the overdue escalation actions.
- Push-out savings are **cash deferred**, not cost saved; pull-in value
  is exposure protected, not savings. Excess value is at unit cost.
- Prices are static; no FX, freight, duty or payment-terms optimisation
  (that belongs to the RFQ/total-cost project).

## Interview talking points

1. Walk one part through gross → net → lot-sizing → release offset, and
   explain why a past-due release changes the conversation with the
   supplier from “place an order” to “expedite / split-ship / alternate”.
2. Why pull-ins and push-outs coexist: aggregate cover hides timing.
3. Why quality-hold and allocated stock are excluded from available —
   and what happens to the MRP picture when quality disposition lands.
4. How the risk score prioritises 203 actions into 34 P1s, and its limits.
5. What the +20% scenario proves about lead-time inflexibility.

**Explain-back check:** recompute the week-1 net requirement for any part
by hand from `item_master`, `inventory_snapshot`, `bom`, `mps_demand`
and `open_purchase_orders`, and match it to `mrp_time_phased.csv`.
