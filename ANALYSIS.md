# Analysis — MRP-Driven Supply Continuity & PO Tracker

Synthetic manufacturing scenario (seed 42), 12 weeks from 14 Dec 2026.
All numbers from `data/processed/kpi_summary.json` and the processed CSVs.

## Findings

1. **Timing, not quantity, is the constraint.** Median cover is ~12.5
   weeks and open POs total ₹6.65 crore, yet 31 of 60 parts are at risk
   and 11 hit a projected shortage (19 shortage part-weeks). Supply
   arrives in the wrong weeks: 55 PO lines need pulling in (₹1.96 cr)
   while 55 others can be pushed out (₹2.07 cr of cash deferred).
2. **Lead time has already been missed on 41 planned releases** across
   23 parts. Those needs cannot be met by normal ordering; they require
   expedites, split shipments or alternate sourcing, and they dominate
   the 34 P1-Critical actions.
3. **Excess and shortage coexist.** ₹1.70 crore sits above 12-week
   demand + safety stock — concentrated in electronics/sensors
   (Signal Amplifier ₹54.4 lakh at 23.5 weeks cover, Heater Controller
   ₹27.5 lakh, Proximity Sensor ₹24.7 lakh) — while machined parts
   carry the most shortage parts (4 of 12). Cash is locked in the wrong
   categories.
4. **Supplier risk is concentrated.** Average OTIF is 89.7%, but
   GlobalParts Sourcing runs at 60.0% OTIF with a 3.19% defect rate and
   ₹79.8 lakh of open exposure; AirLogic Valves (85.5%, 22.8-day average
   delay) and CircuitNest India (84.3%) are the watch list. The top
   P1 actions cluster on the weakest suppliers.
5. **Process hygiene is leaking value.** 21 overdue PO lines (₹48.6 lakh)
   have no firm recovery date, 24 lines lack supplier acknowledgement
   (no commitment on qty/date/price), 6 lines are blocked on 3-way-match
   exceptions, and 10 parts have stock frozen on quality hold — each
   silently distorting the MRP picture until dispositioned.
6. **Demand upside breaks the plan quickly.** At +20% MPS demand,
   shortage parts rise 11 → 20 and planned order value jumps 61%
   (₹1.59 cr → ₹2.55 cr), because most replenishment sits inside
   supplier lead times where supply cannot respond.

## Recommendations (prioritised)

1. **This week — protect production:** work the 34 P1 actions first;
   confirm pull-in dates or part-shipments on the 55 pull-in lines,
   starting with critical parts needed in weeks 1–2; place expedite /
   alternate-source orders for the 23 past-due parts.
2. **This week — release cash:** agree 4-week push-outs on the 55
   push-out lines (₹2.07 cr deferred) before goods arrive and convert
   to paid inventory; freeze new orders on parts above 12 weeks cover.
3. **Within 2 weeks — fix commitments:** close the 24 missing
   acknowledgements and re-date the 21 overdue lines with firm ETAs;
   an unacknowledged PO is not supply.
4. **Within 2 weeks — unblock stock and payments:** quality disposition
   on the 10 held parts (accept / rework / return) and Finance clearing
   of the 6 three-way-match holds so payment approval is not the reason
   a supplier deprioritises the next shipment.
5. **This quarter — de-risk supply:** dual-source or reallocate volume
   away from the D/C-grade suppliers, raise safety stock selectively
   where lead-time variability (not demand) drives shortages, and move
   excess electronics/sensors to consignment or return-to-supplier
   where contracts allow.
6. **Ongoing — run the cycle:** refresh MPS, inventory and PO ETAs
   weekly; re-run MRP and re-issue the exception list. The value is in
   the cadence, not the one-time report.

## Risks & caveats

- Synthetic scenario: findings demonstrate method, not a real factory.
- Push-out deferral assumes suppliers accept rescheduling without
  penalty; pull-ins may carry expedite premiums not modelled here.
- Excess valuation is at unit cost and assumes no obsolescence write-off;
  E&Z disposition may recover only part of the ₹1.70 crore.
- Weekly buckets hide within-week sequencing; a part “covered” in a week
  can still stop a line if it arrives Friday for a Monday build.
