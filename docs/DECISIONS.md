# Decision log

Each decision: what was decided, the options, why, and who decided. Open items are decided by me (Shai); Claude brings options and a recommendation.

| ID | Decision | Status | Options considered | Why |
|---|---|---|---|---|
| D-001 | Work spec-first: spec, then data, scoring, architecture, build in small commits, evaluate, write up. | Decided | Build first and document after | The assignment values reasoning and clarity over completeness; a spec makes the reasoning reviewable. |
| D-002 | Ask the examiners about unclear requirements instead of guessing. | Decided | Assume and document | Open questions are in SPEC.md section 9. |
| D-003 | Congestion = delay KPIs (share delayed, avg departure delay, avg taxi-out) plus traffic per runway as a utilization proxy. | Decided (Shai) | Delay based / utilization based / both | Delay data is public and easy to explain; clean capacity data is not. Limit: delays also come from weather and airlines. See SPEC.md 4.1 |
| D-004 | Long haul = great-circle distance over 3,000 miles, counted by departing flights, passenger and cargo shown separately. | Decided (Shai), cargo question sent to examiners | Distance / flight time; flights / seats / passengers | Deterministic and simple. Cargo split matters for ANC. See SPEC.md 4.2 |
| D-005 | Unmet demand = "demand pressure" indicator from load factor and growth gap, presented as an estimate, not a passenger count. | Decided (Shai) | Load factor / growth gap / congestion | No public measure of unserved demand exists. See SPEC.md 4.3 |
| D-006 | Score = blend of demand pressure (about 60%) and size + growth (about 40%); weights shown in answers and adjustable in follow-ups. Exact weights set in step 3. | Decided (Shai) | Demand pressure / revenue potential / both | Pressure alone favours small, briefly crowded airports; size alone favours big airports with spare room. See SPEC.md 5 |
