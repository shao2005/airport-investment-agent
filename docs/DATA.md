# Data sources

Status: **draft, waiting for Shai's decision** (see D-007 and D-008 in [DECISIONS.md](DECISIONS.md)).

This page maps every metric in the spec to the public data that can feed it, says what each source gives for free, and compares a live API with a cached snapshot. Sources were checked on 2026-12-19 (release pages, catalog entries, API docs). Items still marked **to verify** are checked when the loaders are built.

## 1. What each metric needs

| Metric (spec) | Needs | Best source | Backup |
|---|---|---|---|
| Congestion: share delayed, avg departure delay, avg taxi-out (D-003) | Per-flight delay and taxi-out minutes, by origin airport | BTS On-Time Reporting Carrier | FAA ASPM (needs account) |
| Congestion: traffic per runway (D-003) | Yearly departures + arrivals, and runway count | T-100 Segment (flights) + OurAirports runways | FAA OPSNET operations counts; FAA NASR runway data |
| Long haul share, pax vs cargo (D-004) | Every departing segment with destination, distance, departures and service class, **including foreign carriers** | BTS T-100 Segment (All Carriers) | OpenSky departures + great-circle distance |
| Unmet demand: load factor (D-005) | Passengers and seats by origin airport (and route, for the "why") | BTS T-100 Segment | BTS AFF summaries on data.bts.gov (airport level only) |
| Unmet demand: growth gap (D-005) | Passengers, seats and flights for two years | BTS T-100 Segment (2024 vs 2025) | FAA CY enplanements |
| Size + growth (D-006) | Passengers per airport, two years | BTS T-100 Segment | FAA CY2024 / CY2025 enplanements (official ranking) |
| Airport list, names, state, coordinates | Code to name / state / lat-lon, to filter "New England" and compute distances | OurAirports airports.csv | FAA NASR |

One dataset, **T-100 Segment**, feeds four of the five metrics. That keeps the numbers consistent with each other.

## 2. The candidate sources

| Source | What it gives (free) | Access | Freshness (checked 2026-12-19) | Auth |
|---|---|---|---|---|
| **BTS T-100 Segment** (TranStats) | Monthly, per carrier, per origin-destination segment: departures scheduled and performed, seats, passengers, freight, mail, distance, aircraft type, service class (F/G passenger-or-cargo scheduled, L/P non-scheduled). "All Carriers" tables include foreign airlines on flights touching the US. | File download (web form, CSV in a zip). No REST API. | Domestic through 9/2026 (released 12/10/2026). International lags 3 months. | None |
| **BTS On-Time Reporting Carrier** (TranStats) | Every domestic flight of the large US carriers: scheduled and actual times, departure delay, taxi-out, cancellations, delay causes. | Monthly zip files at a fixed URL (PREZIP), so a script can fetch them with a plain GET. No REST API. About 7M flights a year. | Through 10/2026 (released 12/15/2026). | None |
| **BTS AFF summaries** on data.bts.gov (Socrata) | Pre-aggregated T-100: passengers, seats, freight, mail by origin airport, by carrier, by month. | **Real REST API** (Socrata SODA, JSON/CSV, SQL-like filters). | Updated 11/18/2026. Exact columns and years **to verify**. | None (optional app token for higher limits) |
| **OurAirports** | All airports (codes, name, state, lat/lon, type) and all runways (length, surface, closed flag). | CSV files on GitHub Pages, plain GET. | Updated nightly. | None. Public domain. |
| **FAA CY enplanements** | Official yearly boardings per US airport, used for FAA airport rankings. CY2025 final is published. | PDF and Excel files. | CY2025 out. | None |
| **FAA ASPM / OPSNET** | Official taxi times, delays, airport operations counts, airport capacity rates. | Web reports. ASPM detail needs an approved account; OPSNET counts are web forms. | Near real time | ASPM: account |
| **FAA NAS Status** | What is happening right now: ground stops, delay programs, closures. | Real REST API (JSON/XML). | Live only, no history. | None |
| **OpenSky Network** | ADS-B flights by departure or arrival airport, with destination guess. | Real REST API. | Previous day and older. | OAuth2 account; anonymous 400 credits a day. |
| **Aviationstack, AeroDataBox, FlightAware** | Commercial flight APIs. | REST API | Live | Key. Free tiers are tiny (Aviationstack: 100 calls a month, no history). |

### Why not the others
- **OpenSky:** no passengers, seats or delays, coverage gaps, and pulling a year for one airport burns the daily credit limit many times over. Only useful as a backup for long haul.
- **Commercial APIs:** free tiers can't support a year of data, and paid keys make the repo hard for a reviewer to run.
- **FAA ASPM:** best data for congestion, but the account requirement means a reviewer can't reproduce it. On-Time already has taxi-out.
- **DB1B (ticket survey):** latest is Q2 2025, and we don't need fares.

## 3. Known limits we will state in answers
- **On-Time covers only domestic flights of the large US carriers.** Enough for LAX vs SNA; it says nothing about international or cargo delays.
- **Load factor is high almost everywhere after 2023** (about 80 to 85%). We will rank it relative to other airports, not against a fixed bar. This goes into the scoring step.
- **Runway count is a crude capacity measure.** SFO has 4 runways but in fog acts like it has fewer. Labelled as a proxy.
- **Anchorage:** most long haul is foreign cargo carriers (classes G/P), which is why we need the "All Carriers" table, not only US carriers.
- **Data lag:** the last complete year in every source is **2025**. 2026 is partial and international data runs 3 months behind.

## 4. Live API vs cached snapshot

| | A. Snapshot | B. Live APIs only | C. Hybrid |
|---|---|---|---|
| How | A script downloads the official files once, aggregates them into small tables (per airport, per route, per year), and commits those to `data/`. The agent reads local tables. | Each question calls APIs at run time. | A as the core, plus a few tools that call a real API (data.bts.gov Socrata for latest monthly totals, FAA NAS Status for "right now"). |
| Data quality | Best: the full T-100 and On-Time data. | Weak: no API gives route distance + seats + delays together. | Best for analysis, plus live context. |
| Deterministic | Yes, same answer every run. | No, numbers move. | Core yes; live parts are labelled as live. |
| Reviewer can run it | Yes, offline, under 10 minutes. | Depends on uptime and limits. | Yes; live tools fail gracefully. |
| Meets "use public APIs" | Only if downloads count (open question 1 to the examiners). | Yes, literally. | Yes, and the core doesn't depend on it. |
| Effort | Medium (one fetch script). | High, and still missing metrics. | Medium plus a little. |

**Recommendation: C, Hybrid.** Core analysis on a committed snapshot of T-100 Segment (All Carriers), On-Time, OurAirports, built by a script anyone can re-run; plus a live Socrata (data.bts.gov) tool so the agent really calls a public API. If the examiners answer that downloads are fine, nothing changes. If they say live only, the Socrata tool already covers airport-level size, seats and load factor.

**Analysis period: calendar year 2025**, with 2024 for growth. It's the last year that is complete in every source.

## 5. Sources (checked 2026-12-19)
- BTS release schedule: https://www.transtats.bts.gov/releaseinfo.asp
- BTS T-100 tables: https://www.transtats.bts.gov/Tables.asp?QO_VQ=EED and database info https://transtats.bts.gov/DatabaseInfo.asp?QO_VQ=EEE
- BTS On-Time release (Oct 2026 data): https://www.bts.gov/newsroom/airline-service-quality-performance-data-october-2026
- AFF T-100 summary by origin airport (Socrata): https://catalog.data.gov/dataset/aff-t100-segment-summary-by-origin-airport
- OurAirports downloads: https://ourairports.com/data/
- FAA enplanements: https://www.faa.gov/airports/planning_capacity/passenger_allcargo_stats/passenger
- FAA ASPM (account note): https://www.aspm.faa.gov/
- OpenSky REST API: https://openskynetwork.github.io/opensky-api/rest.html
- Aviationstack pricing: https://aviationstack.com/pricing
