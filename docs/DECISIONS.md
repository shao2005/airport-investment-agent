# Decision log

Each decision: what was decided, the options, why, and who decided. Open items are decided by me (Shai); Claude brings options and a recommendation.

## Examiner answers (2026-12-23)

Questions were sent as part of D-002. Full wording is in [SPEC.md](SPEC.md) section 9.

| # | Question | Answer | Effect |
|---|---|---|---|
| 1 | Live public APIs plus cached public downloads? | Yes. | Confirms D-007 (hybrid data access). |
| 2 | Expected LLM provider or language? Whose API key? | No expected provider or language; explain the choice. The API key part was not answered. | Confirms D-016 and D-019. The "why Claude" reasoning is in ARCHITECTURE.md B. The README will explain how to supply a key. |
| 3 | Is local enough, or is a hosted demo expected? | Local is enough; hosted is easier to test. | Local stays the requirement; adds D-021 (optional hosted demo). |
| 4 | Anchorage long haul: passenger only, or cargo too? | Our decision. | D-004 now sets the headline: all flights, with the passenger and cargo split below. |

## Decisions

| ID | Decision | Status | Options considered | Why |
|---|---|---|---|---|
| D-001 | Work spec-first: spec, then data, scoring, architecture, build in small commits, evaluate, write up. | Decided | Build first and document after | The assignment values reasoning and clarity over completeness; a spec makes the reasoning reviewable. |
| D-002 | Ask the examiners about unclear requirements instead of guessing. | Decided, answered 2026-12-23 | Assume and document | Questions and answers are in SPEC.md section 9. |
| D-003 | Congestion = delay KPIs (share delayed, avg departure delay, avg taxi-out) plus traffic per runway as a utilization proxy. | Decided (Shai) | Delay based / utilization based / both | Delay data is public and easy to explain; clean capacity data is not. Limit: delays also come from weather and airlines. See SPEC.md 4.1 |
| D-004 | Long haul = great-circle distance over 3,000 miles, counted by departing flights. The headline is the share of all flights, with the passenger and cargo split right below it. | Decided (Shai); headline added 2026-12-23 after the examiners left passenger vs cargo to us | Distance / flight time; flights / seats / passengers | Deterministic and simple. The question says "flights", so all flights lead; the split shows how much is cargo, which matters for ANC. See SPEC.md 4.2 |
| D-005 | Unmet demand = "demand pressure" indicator from load factor and growth gap, presented as an estimate, not a passenger count. | Decided (Shai) | Load factor / growth gap / congestion | No public measure of unserved demand exists. See SPEC.md 4.3 |
| D-006 | Score = blend of demand pressure (about 60%) and size + growth (about 40%); weights shown in answers and adjustable in follow-ups. Exact weights set in step 3. | Decided (Shai) | Demand pressure / revenue potential / both | Pressure alone favours small, briefly crowded airports; size alone favours big airports with spare room. See SPEC.md 5 |
| D-007 | Data access: core analysis on a committed snapshot of public BTS/OurAirports files built by a re-runnable script, plus a live data.bts.gov (Socrata) API tool. | Decided (Shai) | Snapshot only / live APIs only / hybrid | No single API gives route distance, seats and delays; a snapshot keeps scores deterministic and runnable offline, the live tool covers "use public APIs". See DATA.md 4 |
| D-008 | Sources: BTS T-100 Segment (All Carriers), BTS On-Time Reporting Carrier, OurAirports; FAA enplanements as cross-check. Period CY2025, growth vs CY2024. | Decided (Shai) | + FAA ASPM, OpenSky, commercial APIs (rejected: account, coverage, cost) | One dataset (T-100) feeds four of five metrics, so numbers agree. 2025 is the last complete year everywhere. See DATA.md 1-3 |
| D-015 | Agent loop: a hand-written tool-use loop on the Anthropic Messages API (about 80 lines), capped at 8 tool rounds, streaming each step to the UI and saving a trace per turn. | Decided (Shai) | SDK Tool Runner / LangGraph or LangChain / Anthropic Managed Agents | The loop is small and is the part a reviewer most wants to read. Full control over step streaming, caps and eval traces, no beta or framework dependency. See ARCHITECTURE.md A |
| D-016 | LLM: Claude Opus 5.5, model name set in `.env` so it can be switched in one line. | Decided (Shai); examiners expect no specific provider, only a reason | Claude Sonnet 5.5 / Claude Haiku 5.5 / another provider | Strongest at choosing tools and sticking to the data; about 5 to 10 cents a question. See ARCHITECTURE.md B |
| D-017 | Tools: one deterministic, unit-tested tool per question type (find_airports, rank_expansion_candidates, compare_congestion, long_haul_share, demand_pressure, airport_profile, live_bts_query). Each returns numbers plus source, period, definitions and caveats. The LLM never computes a number. | Decided (Shai) | One LLM-written SQL tool / task tools plus SQL fallback (stretch goal) | Keeps every number deterministic and tested, and the answer can't lose its sources or caveats. See ARCHITECTURE.md C |
| D-018 | UI: FastAPI backend with server-sent events and one static HTML chat page. Voice through the browser's Web Speech API (speech-to-text and read-aloud). Streamlit is the fallback if time runs short. | Decided (Shai) | Streamlit / Gradio | Voice with no key or cost; live "what I did" steps; the same API serves the eval and a CLI. Limit: browser voice does not work in Firefox. See ARCHITECTURE.md D |
| D-019 | Stack: Python 3.12, uv, anthropic SDK, pandas, Parquet snapshot tables, pydantic, FastAPI, pytest. | Decided (Shai) | DuckDB (only needed for a SQL tool) | Small, common, easy for a reviewer to install. See ARCHITECTURE.md E |
| D-020 | Conversation state: full history (messages, tool calls, results) in server memory per browser session; follow-ups re-call tools with new arguments. No database. | Decided (Shai) | Database-backed sessions / stateless single questions | Enough for a screening-tool demo; history lost on restart is acceptable. See ARCHITECTURE.md F |
| D-021 | Hosted demo is an optional last step: deploy the same app behind a link once it runs locally and passes the eval. Running locally stays the requirement. | Decided (Shai); host to be chosen at that step | Local only / hosted as a requirement | The examiners said local is enough but hosted is easier to test. Doing it last keeps it from delaying the core work. A public link spends our API key, so it needs a usage limit. See SPEC.md 7 |
