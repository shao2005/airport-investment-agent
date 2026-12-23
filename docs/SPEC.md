# Spec: Airport Investment Intelligence Agent

Status: **v1.1** (examiner answers added 2026-12-23). Design choices marked **[DECIDED]** are logged in [DECISIONS.md](DECISIONS.md); the examiners' answers are in section 9.

## 1. Problem

A firm that invests in US airport modernization wants an AI agent that helps analysts find airports where a renovation (mainly terminal and capacity expansion) is most likely to pay off, because demand for flights and passengers outgrows what the airport can handle today.

The agent must answer questions in a chat, back its answers with public data and deterministic scoring, explain its reasoning, handle follow-ups, and be honest about assumptions and uncertainty.

## 2. User

- **Who:** an investment analyst. Comfortable with numbers, not an aviation specialist, and not a developer.
- **What they do with the answer:** build a shortlist of airports to study further. The agent is a screening tool, not an investment decision.
- **What they need from an answer:** a clear result, the numbers behind it, where the numbers came from, and how much to trust them.

## 3. Example questions and how each one is interpreted

| # | Question (from the assignment) | My interpretation | Type |
|---|---|---|---|
| Q1 | Which airports in New England are strong candidates for terminal expansion? | Rank commercial airports in CT, MA, ME, NH, RI, VT by the expansion score (section 5). | Ranking |
| Q2 | Compare LA and Santa Ana airport congestion levels. | Compare LAX and SNA on the congestion KPIs. "LA" is read as LAX, not BUR, LGB or ONT, and the answer says so. | Comparison |
| Q3 | What is the percentage of long haul flights out of Anchorage airport? | Share of departures from ANC that are long haul (definition in section 4). | Single metric |
| Q4 | What is the unmet flight demand in SFO airport and why? | Estimate demand pressure at SFO with proxies, then explain the drivers. | Metric + explanation |

The agent must also handle follow-ups such as "why is Boston ranked first?", "what if we ignore delays?" or "now do the same for Texas".

## 4. Key definitions

These drive both the data we need and the scoring. Each one has options and a recommendation.

### 4.1 Congestion **[DECIDED: D-003]**
How close the airport runs to its limit.
- **A. Delay based:** share of flights delayed, average departure delay, average taxi-out time (BTS on-time data). Easy to get and easy to explain, but delays also come from weather and airlines, not only from the airport.
- **B. Utilization based:** passengers or flights compared with the airport's capacity (gates, runways). The most direct measure, but capacity data is not in one clean public API.
- **C. Both, as a blend.**
- **Chosen: A, plus traffic per runway as a simple utilization proxy** where runway counts are available. Clear and data backed, and the limits are stated.

### 4.2 Long haul **[DECIDED: D-004]**
- **A. Distance threshold** on great-circle distance, for example over 3,000 miles. Simple and deterministic.
- **B. Flight time threshold**, for example over 6 hours. Closer to how airlines talk, but needs schedule times.
- **Also decide:** do we count by flights, seats or passengers? And do cargo flights count? This matters a lot for Anchorage, which is one of the busiest cargo airports in the world, so most of its long haul flights are freighters to Asia.
- **Chosen: A, counted by departing flights. The headline is the share of all flights, with the passenger and cargo split right below it**, with the threshold stated in every answer. The examiners left passenger vs cargo to us (section 9).

### 4.3 Unmet demand **[DECIDED: D-005]**
There is no public number for demand that was not served, so this is always an estimate from proxies:
- **Load factor:** passengers divided by seats on routes from the airport. Above about 85% suggests flights are full and people are turned away.
- **Growth gap:** passenger growth faster than seat or flight growth.
- **Congestion:** high delays suggest the airport cannot add flights.
- **Chosen: combine load factor and growth gap into a "demand pressure" indicator**, and present it as an indicator, not a passenger count.
- **The "why":** comes from the data (which routes are full, when delays happen) plus known context, such as SFO's closely spaced parallel runways losing capacity in fog. Context that does not come from our data must be labelled as such.

### 4.4 Strong candidate for terminal expansion
An airport that scores high on the expansion score in section 5, with enough data to trust the score.

## 5. Scoring: what "profitable renovation" means **[DECIDED: D-006]**

The score must be deterministic code, not an LLM opinion. The question is what it should reward.

- **Option 1. Demand pressure:** reward airports where demand is close to or above capacity (congestion + load factor + growth). Logic: expansion pays off where there is demand that today cannot be served.
- **Option 2. Revenue potential:** reward size and growth (passengers × growth), since airport revenue (passenger fees, parking, retail) scales with passengers. Logic: a renovation pays off where revenue will grow.
- **Option 3. Both, with a weight on each**, for example 60% demand pressure and 40% growth and scale.
- **Chosen: Option 3.** Pressure alone favours small airports that are temporarily crowded; size alone favours airports that are big but have room. The weights are shown in every answer, and the analyst can ask to change them in a follow-up.

Not in the score (non-goal): construction cost, funding, regulation, airport financial statements. We mention them as limits.

Details (exact KPIs, normalization, weights, what happens with missing data) are step 3, the scoring design.

## 6. What a good answer looks like

Every answer must:
1. Lead with the direct answer (a ranking, a number, a comparison).
2. Show the numbers behind it, in a small table where useful.
3. Name the data source and the time period (for example "BTS T-100, Jan to Dec 2025").
4. State the definitions and assumptions used ("long haul = over 3,000 miles").
5. Flag uncertainty: missing data, proxies, small samples, stale data.
6. Never invent numbers. If the data is not there, say so.

## 7. Scope

**In scope**
- US commercial service airports.
- The four question types above, and follow-ups on them.
- A deterministic scoring module with unit tests.
- An LLM that picks tools, calls them, and explains the results.
- A simple chat UI. Voice only if time is left.
- Optional, last: a hosted demo of the same app, so a reviewer can try it from a link (D-021). It needs a usage limit, because a public link spends our API key.

**Non-goals**
- Financial modelling (ROI, cost of construction, financing).
- Real-time data. A recent historical period is enough for an investment question.
- Non-US airports, except as destinations for route data.
- Production hardening (auth, scaling, monitoring).

## 8. Assumptions

- Public data may come from downloadable datasets, cached in the repo, not only from live APIs. Confirmed by the examiners.
- I can pick the LLM provider, as long as I explain why. Confirmed by the examiners; the reasoning is in [ARCHITECTURE.md](ARCHITECTURE.md) B.
- Whoever runs the agent locally supplies their own API key. The examiners did not answer this part, so it is still an assumption.
- Running locally from the README is enough, no deployment. Confirmed by the examiners, who added that a hosted version is easier to test.
- The most recent full year of data is the analysis period.

## 9. Questions to the examiners, answered 2026-12-23

1. Is it OK to combine live public APIs (for example the FAA NAS Status API for delays and the data.transportation.gov Socrata API) with public downloadable datasets cached in the repo (for example the BTS T-100 Segment and FAA passenger boardings files)? The official passenger and route counts are published only as downloads.
   - **Answer:** Yes.
2. Is there an expected LLM provider or language? Will you run it with your own API key, or should it work without one?
   - **Answer:** No, you should explain why you choose it. (The API key part was not answered.)
3. Is running locally enough, or do you expect a hosted demo?
   - **Answer:** Enough, but easier to test. (Read as: local is enough, hosted is easier to test.)
4. For "long haul flights out of Anchorage", do you mean passenger flights only, or cargo too?
   - **Answer:** It's your decision. (See D-004.)

## 10. Success criteria

- All four example questions get an answer that meets section 6.
- At least three follow-up questions work in one conversation.
- The scoring module has unit tests and gives the same result every time.
- A reviewer can clone the repo and run it in under 10 minutes using the README.
- The design doc explains scoring, tradeoffs and where AI is used.
