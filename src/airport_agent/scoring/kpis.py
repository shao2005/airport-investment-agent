"""One row per scored airport: the raw KPIs, and each KPI's national percentile."""

import pandas as pd

MIN_PASSENGERS = 10_000  # scored universe, D-009
MIN_ONTIME_DEPARTURES = 365  # about one flight a day, D-013
SCHEDULED_PASSENGER = "F"

# The seven KPIs that carry a weight in the score. Higher always means more reason to expand.
KPIS = (
    "load_factor",
    "growth_gap",
    "taxi_out",
    "flights_per_runway",
    "delays",
    "size",
    "passenger_growth",
)
CONGESTION_KPIS = ["taxi_out", "flights_per_runway", "delays"]


class ScoringError(ValueError):
    """The question can't be scored as asked: unknown airport, bad weights."""


def _ratio(top: pd.Series, bottom: pd.Series) -> pd.Series:
    """Division where a zero or missing denominator gives a missing value, not infinity."""
    bottom = bottom.astype("float64")
    return top.astype("float64") / bottom.where(bottom > 0)


def airport_kpis(
    airports: pd.DataFrame, routes: pd.DataFrame, ontime: pd.DataFrame, year: int
) -> pd.DataFrame:
    """Raw KPIs for every airport in the scored universe, indexed by airport code."""
    now = routes[routes["year"] == year]
    before = routes[routes["year"] == year - 1]

    def scheduled(df: pd.DataFrame) -> pd.DataFrame:
        df = df[(df["service_class"] == SCHEDULED_PASSENGER) & (df["origin_country"] == "US")]
        return df.groupby("origin")[["passengers", "seats"]].sum()

    k = scheduled(now)
    k = k[k["passengers"] >= MIN_PASSENGERS].rename_axis("code")
    previous = scheduled(before).reindex(k.index).fillna(0)
    k["passengers_before"] = previous["passengers"]
    k = k.join(airports.set_index("code")[["name", "city", "state", "open_runways"]])

    k["load_factor"] = _ratio(k["passengers"], k["seats"])
    k["passenger_growth"] = _ratio(k["passengers"], previous["passengers"]) - 1
    k["seat_growth"] = _ratio(k["seats"], previous["seats"]) - 1
    k["growth_gap"] = k["passenger_growth"] - k["seat_growth"]

    # Every service class uses the runways, so cargo and charter flights count here.
    departures = now.groupby("origin")["departures"].sum()
    arrivals = now.groupby("dest")["departures"].sum()
    k["flights"] = departures.add(arrivals, fill_value=0).reindex(k.index)
    k["flights_per_runway"] = _ratio(k["flights"], k["open_runways"])

    o = ontime[(ontime["year"] == year) & (ontime["departed"] >= MIN_ONTIME_DEPARTURES)]
    o = o.set_index("origin").reindex(k.index)
    k["taxi_out_min"] = _ratio(o["taxi_out_min"], o["taxi_out_flights"])
    k["delayed_share"] = _ratio(o["delayed_15"], o["departed"])
    k["avg_delay_min"] = _ratio(o["delay_late_min"], o["departed"])  # early counts as 0, D-022
    return k


def percentile_rank(values: pd.Series) -> pd.Series:
    """Share of the other airports that rank lower: 0 = lowest, 100 = highest. Ties share a rank."""
    others = values.count() - 1
    if others < 1:
        return values * float("nan")
    return (values.rank(method="average") - 1) / others * 100


def national_percentiles(kpis: pd.DataFrame) -> pd.DataFrame:
    """Percentile of each KPI among all scored airports that have it (D-010)."""
    delays = [percentile_rank(kpis["delayed_share"]), percentile_rank(kpis["avg_delay_min"])]
    return pd.DataFrame(
        {
            "load_factor": percentile_rank(kpis["load_factor"]),
            "growth_gap": percentile_rank(kpis["growth_gap"]),
            "taxi_out": percentile_rank(kpis["taxi_out_min"]),
            "flights_per_runway": percentile_rank(kpis["flights_per_runway"]),
            "delays": (delays[0] + delays[1]) / 2,
            "size": percentile_rank(kpis["passengers"]),
            "passenger_growth": percentile_rank(kpis["passenger_growth"]),
        }
    )


def require_scored(kpis: pd.DataFrame, codes: list[str]) -> None:
    if unknown := [c for c in codes if c not in kpis.index]:
        raise ScoringError(
            f"Not in the scored airports (US, {MIN_PASSENGERS:,}+ scheduled passengers a year): {unknown}"
        )
