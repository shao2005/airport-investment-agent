"""The three single metrics: congestion, long haul share, demand pressure (SCORING.md section 4)."""

import pandas as pd

from airport_agent.scoring.expansion import DEFAULT_WEIGHTS, PILLARS
from airport_agent.scoring.kpis import (
    CONGESTION_KPIS,
    SCHEDULED_PASSENGER,
    ScoringError,
    national_percentiles,
    percentile_rank,
    require_scored,
)

LONG_HAUL_MILES = 3000  # D-004, confirmed in D-023
LONG_HAUL_CHECK_MILES = 200  # the share is also computed this far below and above the line
LONG_HAUL_SENSITIVE_POINTS = 5  # a bigger change than this gets a "sensitive" flag
FLIGHT_GROUPS = {"passenger": ["F", "L"], "cargo": ["G", "P"]}

CONGESTION_RAW = ["taxi_out_min", "flights_per_runway", "delayed_share", "avg_delay_min"]


def compare_congestion(kpis: pd.DataFrame, codes: list[str]) -> dict:
    """Raw congestion KPIs side by side, their national percentiles, and who is worse on each."""
    codes = list(dict.fromkeys(codes))
    require_scored(kpis, codes)
    pct = national_percentiles(kpis)[CONGESTION_KPIS]
    raw = kpis[CONGESTION_RAW]

    table = kpis.loc[codes, ["name", "open_runways", "flights", *CONGESTION_RAW]].copy()
    for column in CONGESTION_RAW:
        table[f"{column}_pct"] = percentile_rank(raw[column])
    table["congestion_score"] = pct.mean(axis=1).round(1)  # the mean skips missing KPIs
    table["missing"] = [[k for k in CONGESTION_KPIS if pd.isna(pct.at[c, k])] for c in codes]

    # No verdict on a KPI that some of the airports don't have.
    most_congested = {}
    for column in [*CONGESTION_RAW, "congestion_score"]:
        values = table[column]
        complete = len(codes) > 1 and values.notna().all()
        most_congested[column] = list(values.index[values == values.max()]) if complete else []
    return {"airports": table, "most_congested": most_congested}


def _share(flights: pd.DataFrame, miles: float) -> float | None:
    total = flights["departures"].sum()
    return float(flights.loc[flights["distance_mi"] > miles, "departures"].sum() / total) if total else None


def long_haul_share(
    routes: pd.DataFrame, code: str, year: int, threshold_miles: float = LONG_HAUL_MILES, top_n: int = 5
) -> dict:
    """Share of departing flights longer than the threshold: all flights, then passenger and cargo."""
    flights = routes[(routes["year"] == year) & (routes["origin"] == code) & (routes["departures"] > 0)]
    if flights.empty:
        raise ScoringError(f"No departures from {code} in {year}")
    group_of = {c: group for group, classes in FLIGHT_GROUPS.items() for c in classes}
    flights = flights.assign(group=flights["service_class"].map(group_of))
    is_long = flights["distance_mi"] > threshold_miles

    def summary(df: pd.DataFrame) -> dict:
        return {
            "departures": int(df["departures"].sum()),
            "long_haul": int(df.loc[df["distance_mi"] > threshold_miles, "departures"].sum()),
            "share": _share(df, threshold_miles),
        }

    headline = summary(flights)
    nearby = {
        miles: _share(flights, miles)
        for miles in (threshold_miles - LONG_HAUL_CHECK_MILES, threshold_miles + LONG_HAUL_CHECK_MILES)
    }
    swing = max(abs(share - headline["share"]) for share in nearby.values()) * 100

    destinations = (
        flights[is_long]
        .pivot_table(
            index=["dest", "dest_city", "dest_country"],
            columns="group",
            values="departures",
            aggfunc="sum",
            fill_value=0,
        )
        .reindex(columns=list(FLIGHT_GROUPS), fill_value=0)
        .assign(departures=lambda d: d.sum(axis=1))
        .join(flights.groupby(["dest", "dest_city", "dest_country"])["distance_mi"].max())
        .reset_index()
        .sort_values(["departures", "dest"], ascending=[False, True])
        .head(top_n)
        .reset_index(drop=True)
    )
    return {
        "code": code,
        "threshold_miles": threshold_miles,
        "all": headline,
        **{group: summary(flights[flights["group"] == group]) for group in FLIGHT_GROUPS},
        "share_at_other_thresholds": nearby,
        "threshold_sensitive": bool(swing > LONG_HAUL_SENSITIVE_POINTS),
        "top_destinations": destinations,
    }


def demand_pressure(
    kpis: pd.DataFrame, routes: pd.DataFrame, code: str, year: int, busiest: int = 10
) -> dict:
    """Demand pressure (0 to 100) and the numbers behind it. An indicator, not a passenger count."""
    require_scored(kpis, [code])
    names = PILLARS["demand_pressure"]
    pct = national_percentiles(kpis).loc[code, names]
    weights = pd.Series(DEFAULT_WEIGHTS)[names].where(pct.notna(), 0)
    row = kpis.loc[code]

    # The airport's busiest scheduled passenger routes, fullest first.
    r = routes[
        (routes["year"] == year)
        & (routes["origin"] == code)
        & (routes["service_class"] == SCHEDULED_PASSENGER)
        & (routes["seats"] > 0)
    ]
    r = r.sort_values(["passengers", "dest"], ascending=[False, True]).head(busiest)
    r = r[["dest", "dest_city", "passengers", "seats"]].assign(load_factor=r["passengers"] / r["seats"])

    gap = row["growth_gap"]
    return {
        "code": code,
        "score": round(float((pct * weights).sum() / weights.sum()), 1),
        "missing": [k for k in names if pd.isna(pct[k])],
        "percentiles": pct,
        "load_factor": row["load_factor"],
        "passenger_growth": row["passenger_growth"],
        "seat_growth": row["seat_growth"],
        "growth_gap": gap,
        # False means airlines added seats faster than passengers came: no sign of unmet demand here.
        "demand_outgrew_seats": None if pd.isna(gap) else bool(gap > 0),
        **{c: row[c] for c in CONGESTION_RAW},
        "busiest_routes": r.sort_values(["load_factor", "dest"], ascending=[False, True]).reset_index(drop=True),
    }
