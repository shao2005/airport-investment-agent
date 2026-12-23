# Scoring design

Status: **decided**. Each decision below lists the options considered, the recommendation, and what Shai chose (D-009 to D-014, D-022 and D-023 in [DECISIONS.md](DECISIONS.md)). The code is in `src/airport_agent/scoring/`.

This page turns the definitions in [SPEC.md](SPEC.md) sections 4 and 5 into exact formulas. It covers the **expansion score** (Q1 and its follow-ups) and the three single metrics: **congestion** (Q2), **long haul share** (Q3) and **demand pressure** (Q4). Everything here is deterministic code: same data in, same numbers out. The LLM never computes a score; it only calls the scoring tools and explains their output.

Data and period come from [DATA.md](DATA.md): BTS T-100 Segment (All Carriers), BTS On-Time, OurAirports runways, CY2025 with CY2024 for growth.

## 1. The KPIs

Every KPI is computed per airport, for CY2025, from departing traffic unless stated. "Higher" always means "more reason to expand", so no KPI needs to be flipped.

| KPI | Formula | Source | Feeds |
|---|---|---|---|
| **Size** | Departing passengers, scheduled passenger service (class F), domestic + international | T-100 | Size + growth |
| **Passenger growth** | pax 2025 / pax 2024 − 1 | T-100 | Size + growth |
| **Load factor** | Departing passengers / departing seats, class F | T-100 | Demand pressure |
| **Growth gap** | Passenger growth − seat growth (percentage points). Positive means demand grew faster than the seats airlines added. | T-100 | Demand pressure |
| **Taxi-out** | Average taxi-out minutes of departures | On-Time | Congestion |
| **Flights per runway** | (Departures + arrivals performed, all service classes) / open runways | T-100 + OurAirports | Congestion |
| **Delays** | Mean of the percentiles of (a) share of departures delayed 15+ min and (b) average departure delay | On-Time | Congestion |

Notes:
- **Open runway** = OurAirports runway row (one row is one physical strip, both directions) that is not closed, paved, and at least 4,000 ft. Short and grass strips are GA only and would make busy airports look roomier than they are.
- T-100 does not count general aviation or military flights, so flights per runway understates load at mixed-use airports. Stated as a limit.
- **Average departure delay** counts a flight that leaves early as 0 minutes, so early flights don't hide real delays (D-022).
- **Delays** combines two delay measures into one, so that delays, which also come from weather and airlines (D-003), carry no more weight than taxi-out or runway use.

## 2. Decisions

### D-009. Which airports get scored (the universe)
- **A. Every airport with at least 10,000 departing passengers in 2025.** That is the FAA's line for a "primary" commercial airport (about 380 airports). Airports under the FAA's small hub size (0.05% of US passengers, about 500k) get a lower confidence label (exact rule in section 3, D-024), because one route opening or closing swings their numbers.
- **B. Hubs only** (about 140 large, medium and small hubs). Cleaner numbers, but a New England question would silently drop places like Bangor or Lebanon.
- **C. No threshold.** Includes airports with a handful of flights, where every percentage is noise.
- **Chosen: [DECIDED: D-009] A.** Answers questions about any commercial airport, and the label carries the uncertainty instead of hiding the airport.

### D-010. How KPIs are put on one scale (normalization)
KPIs come in different units (minutes, %, passengers), so each must be turned into 0 to 100 before they can be added.
- **A. Percentile rank across all scored US airports.** "BOS taxi-out is higher than 88% of US airports" becomes 88. Robust to outliers (ATL's size doesn't squash everyone else), and easy for an analyst to read. Downside: it shows order, not distance, so two airports a minute apart in taxi-out can be several points apart.
- **B. Min-max scaling** (0 = lowest airport, 100 = highest). Keeps distances, but one extreme airport compresses all the others into a narrow band.
- **C. Z-scores.** Statistically neat, but "1.3 standard deviations" means little to an analyst, and skewed KPIs like size still need a log first.
- **Also: national or local comparison?** Percentiles are always computed against **all US airports**, not only the airports in the question. That way BOS has the same score whether the analyst asks about New England or the whole country, and a "top of New England" airport can still be shown as only average nationally.
- **Chosen: [DECIDED: D-010] A, national.** This also handles the issue in DATA.md section 3 that load factor is high almost everywhere: it is ranked relative to other airports, not against a fixed 85% bar.

### D-011. Where congestion sits in the score
D-005 defines demand pressure from load factor and growth gap; SPEC section 5 option 1 also lists congestion.
- **A. Congestion is part of demand pressure.** Load factor and growth gap say flights are full and demand is growing; congestion says the airport itself is running out of room. A terminal or capacity project pays off where both are true.
- **B. Congestion is a third pillar** next to demand pressure and size + growth. Easier to switch off in a follow-up ("ignore delays"), but it changes D-006's 60/40 split into three parts.
- **C. Leave congestion out of the score** and show it only as context. Then the score never looks at the airport's own capacity, which is the thing a renovation fixes.
- **Chosen: [DECIDED: D-011] A.** Keeps D-006 as decided. "Ignore delays" still works as a follow-up by setting the congestion weight to 0 (section 3).

### D-012. Exact weights
D-006 set about 60% demand pressure and 40% size + growth.

| Component | A. Equal inside each pillar (chosen) | B. Load factor led | C. Size led |
|---|---|---|---|
| Load factor | 20 | 30 | 20 |
| Growth gap | 20 | 15 | 20 |
| Congestion (taxi-out, flights per runway, delays: 1/3 each) | 20 | 15 | 20 |
| **Demand pressure total** | **60** | **60** | **60** |
| Size | 25 | 25 | 30 |
| Passenger growth | 15 | 15 | 10 |
| **Size + growth total** | **40** | **40** | **40** |

- Inside size + growth, size gets more weight than growth in every option, because one year of growth is noisy (a single new route can add 20% at a small airport), while size is the revenue base that fees and retail scale with.
- **Chosen: [DECIDED: D-012] A.** Equal weights are the easiest to explain and defend; there is no data to calibrate against (we have no list of "renovations that paid off"), so any finer split would be a guess dressed up as precision. The analyst can change weights in a follow-up.

### D-013. Missing data
Some airports lack some KPIs: On-Time covers only the large US carriers, so a small airport served by regional or foreign carriers may have no taxi-out or delay data, and a few airports have no runway match.
- **A. Reweight and flag.** Drop the missing KPI and spread its weight over the other KPIs in the same pillar. Every answer names which KPIs were missing. If more than 25 of the 100 points are missing, the airport is shown as "not enough data" and not ranked.
- **B. Fill with the national median.** Keeps every airport in the ranking, but quietly invents a middle value.
- **C. Drop the airport.** Simple, but an airport could vanish from a New England list without the analyst knowing why.
- **Minimum sample:** On-Time KPIs only count if the airport has at least 365 departures in the year (about one a day); otherwise they are treated as missing.
- **Chosen: [DECIDED: D-013] A.** Never invents a number (SPEC section 6) and always says what is missing.

### D-014. Showing how stable a rank is
The 60/40 split is a judgement call, so a rank that only holds at exactly 60/40 should be flagged.
- **A. Sensitivity check on every ranking.** Re-run the ranking at 50/50 and 70/30. If an airport's rank moves by more than 3 places, or by more than 5% of the list when that is more (20 places in a national ranking, D-025), it gets a "rank sensitive to weights" note.
- **B. No check.** Simpler output.
- **Chosen: [DECIDED: D-014] A.** Cheap to compute, and it is a concrete way to "state uncertainty", which the assignment asks for.

## 3. The expansion score (Q1)

With the decisions above:

```
score = Σ weight_k × percentile_k          (0 to 100, one decimal)
percentile_k = percentile rank of KPI k among all scored US airports that have it
             = airports ranked below / (airports − 1) × 100; ties share the average rank
```

- **Ranking:** filter to the airports in the question (for example CT, MA, ME, NH, RI, VT), sort by score. Ties go to the larger airport, then alphabetical by code, so the order is always the same.
- **Growth from a small base:** an airport that had under 10,000 passengers in 2024 is scored as usual but marked, because its growth is mostly one new route (Carlsbad went from about 1,900 to 40,000). With no 2024 passengers at all, both growth KPIs are missing.
- **Confidence label:** *high* (all KPIs present, small hub or bigger), *medium* (one KPI missing, or under 500k passengers with all KPIs present), *low* (more than one KPI missing, or under 500k passengers with any KPI missing) (D-024). Labels are shown next to every score.
- **Explanation:** the tool returns each KPI's raw value, percentile and points, so the agent can say "BOS ranks first mainly on congestion (taxi-out in the top 10% nationally) and size".
- **Follow-ups that change the score:** the analyst can set any weight, including 0 ("ignore delays" sets *delays* to 0). Weights are re-scaled to sum to 100, and the answer shows the weights used next to the default.

Illustration only, made-up numbers: an airport at the 90th percentile for load factor, 60th for growth gap, 80th for congestion, 70th for size and 40th for growth scores 0.20×90 + 0.20×60 + 0.20×80 + 0.25×70 + 0.15×40 = 69.5.

## 4. The single metrics

### Congestion comparison (Q2, D-003)
- Show the raw KPIs side by side (taxi-out minutes, flights per runway, share delayed 15+ min, average departure delay), each with its national percentile, plus the congestion sub-score (the 1/3 each blend).
- Say which airport is more congested on each KPI, rather than only one overall verdict, because the KPIs can disagree (a small airport can have short taxi times but high flights per runway).
- State the limits: On-Time is large US carriers, domestic flights only; delays also reflect weather and airlines.

### Long haul share (Q3, D-004)
```
share = departures performed with distance > 3,000 miles / all departures performed
```
- From T-100 All Carriers, departing from the airport, CY2025. Distance is T-100's own `DISTANCE` field (great-circle statute miles between the two airports), so no distance code is needed.
- Headline: the share across **all departing flights**, with passenger flights (service classes F and L) and cargo flights (G and P) shown separately right below (Shai's choice; the examiners left it to us, see D-004).
- The line stays at 3,000 miles (D-023). The share is also computed at 2,800 and 3,200 miles, and if either differs by more than 5 percentage points the result is marked as sensitive to the line. Anchorage is: 31% at 3,000 miles, 41% at 2,800, 23% at 3,200.
- Also shows the main long haul destinations, so the number can be checked by eye.

### Demand pressure and unmet demand (Q4, D-005)
- The demand pressure sub-score (load factor, growth gap, congestion) with each KPI's value and percentile, presented as an **indicator, not a passenger count**.
- If seats grew faster than passengers, the result says so, because the growth gap then does not point to unmet demand. SFO in 2025 is such a case.
- **The why, from data:** the 10 busiest routes, fullest first, the growth gap (passengers vs seats), and the congestion KPIs.
- **The why, from context:** known facts not in our data (for example SFO's closely spaced parallel runways losing capacity in fog) are labelled as outside context.

## 5. What the score does not cover
Construction cost, funding, regulation, land, airport finances and airline strategy (SPEC section 5 non-goals). A high score means "worth studying", not "will pay off".
