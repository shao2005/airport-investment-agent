"""The expansion score and ranking (SCORING.md section 3)."""

import pandas as pd

from airport_agent.scoring.kpis import (
    KPIS,
    MIN_PASSENGERS,
    ScoringError,
    national_percentiles,
    require_scored,
)

# D-012. Congestion's 20 points are split equally over its three KPIs.
DEFAULT_WEIGHTS = {
    "load_factor": 20.0,
    "growth_gap": 20.0,
    "taxi_out": 20 / 3,
    "flights_per_runway": 20 / 3,
    "delays": 20 / 3,
    "size": 25.0,
    "passenger_growth": 15.0,
}
PILLARS = {
    "demand_pressure": ["load_factor", "growth_gap", "taxi_out", "flights_per_runway", "delays"],
    "size_growth": ["size", "passenger_growth"],
}
MAX_MISSING_POINTS = 25  # D-013
SMALL_HUB_PASSENGERS = 500_000  # D-009
STABILITY_SPLITS = (50, 70)  # demand pressure's share in the two re-runs, D-014
STABILITY_PLACES = 3  # a bigger move than this is flagged...
STABILITY_LIST_SHARE = 0.05  # ...or than 5% of the list, if that is more places (D-025)


def resolve_weights(changes: dict[str, float] | None = None) -> dict[str, float]:
    """The default weights with the analyst's changes, re-scaled to sum to 100."""
    changes = changes or {}
    if unknown := sorted(set(changes) - set(KPIS)):
        raise ScoringError(f"Unknown weights {unknown}. Choose from {list(KPIS)}")
    weights = DEFAULT_WEIGHTS | changes
    total = sum(weights.values())
    if not all(0 <= w < float("inf") for w in weights.values()) or total == 0:
        raise ScoringError("Weights must be zero or more, and at least one must be above zero")
    return {k: weights[k] * 100 / total for k in KPIS}


def kpi_points(percentiles: pd.DataFrame, weights: dict[str, float]) -> pd.DataFrame:
    """Points each KPI adds to the score. A missing KPI's weight moves to the rest of its pillar.

    If a whole pillar is missing there is nowhere to move the weight, so all points are missing.
    """
    w = pd.Series(weights)
    points = {}
    unscorable = pd.Series(False, index=percentiles.index)
    for kpis in PILLARS.values():
        pillar_weight = w[kpis].sum()
        if pillar_weight == 0:
            points |= {k: percentiles[k] * 0.0 for k in kpis}
            continue
        present = percentiles[kpis].notna() * w[kpis]
        unscorable |= present.sum(axis=1) == 0
        effective = present.mul(pillar_weight / present.sum(axis=1), axis=0)
        points |= {k: effective[k] * percentiles[k] / 100 for k in kpis}
    return pd.DataFrame(points)[list(KPIS)].mask(unscorable)


def _score(points: pd.DataFrame) -> pd.Series:
    return points.sum(axis=1, min_count=1).round(1)


def _ranks(scores: pd.Series, passengers: pd.Series) -> pd.Series:
    """1 = best. Ties go to the larger airport, then alphabetical by code."""
    order = pd.DataFrame({"score": scores, "passengers": passengers, "code": scores.index})
    order = order.rename_axis(None).dropna(subset="score").sort_values(
        ["score", "passengers", "code"], ascending=[False, False, True]
    )
    return pd.Series(range(1, len(order) + 1), index=order.index, dtype="Int64")


def _with_split(weights: dict[str, float], demand_share: float) -> dict[str, float] | None:
    """Same weights inside each pillar, but another split between the pillars."""
    totals = {pillar: sum(weights[k] for k in kpis) for pillar, kpis in PILLARS.items()}
    if min(totals.values()) == 0:
        return None  # only one pillar in use, so there is no split to test
    shares = {"demand_pressure": demand_share, "size_growth": 100 - demand_share}
    return {k: weights[k] * shares[p] / totals[p] for p, kpis in PILLARS.items() for k in kpis}


def _confidence(missing: int, passengers: int) -> str:
    """D-024: a small airport is medium at best, and low once any data is missing."""
    small = passengers < SMALL_HUB_PASSENGERS
    if missing > 1 or (small and missing):
        return "low"
    if missing or small:
        return "medium"
    return "high"


def rank_airports(
    kpis: pd.DataFrame, codes: list[str] | None = None, weights: dict[str, float] | None = None
) -> pd.DataFrame:
    """Score and rank airports, best first. `codes` limits the list, never the percentiles.

    Airports with too little data come last, with no score and no rank. Columns:
    rank, national_rank, score, confidence, missing (KPI names), missing_points,
    rank_50_50 and rank_70_30, weight_sensitive, growth_from_small_base, and per KPI `<kpi>_pct` and `<kpi>_points`.
    """
    used = resolve_weights(weights)
    codes = list(dict.fromkeys(codes)) if codes is not None else list(kpis.index)
    require_scored(kpis, codes)

    pct = national_percentiles(kpis)
    points = kpi_points(pct, used)
    # A KPI the analyst switched off can't be missing.
    is_missing = pct.isna() & (pd.Series(used) > 0)
    missing_points = (is_missing * pd.Series(used)).sum(axis=1)
    scores = _score(points).where(missing_points <= MAX_MISSING_POINTS)

    out = kpis[["name", "city", "state", "passengers"]].copy()
    # Growth from under 10,000 passengers is mostly one new route: scored as is, but worth saying.
    out["growth_from_small_base"] = kpis["passengers_before"] < MIN_PASSENGERS
    out["score"] = scores
    out["national_rank"] = _ranks(scores, kpis["passengers"])
    out["missing"] = [[k for k in KPIS if row[k]] for _, row in is_missing.iterrows()]
    out["missing_points"] = missing_points.round(1)
    out["confidence"] = [
        _confidence(len(m), p) for m, p in zip(out["missing"], out["passengers"], strict=True)
    ]
    out = out.join(pct.add_suffix("_pct")).join(points.add_suffix("_points")).loc[codes]
    out["rank"] = _ranks(out["score"], out["passengers"])

    out["weight_sensitive"] = False
    allowed_move = max(STABILITY_PLACES, round(STABILITY_LIST_SHARE * out["rank"].count()))
    for split in STABILITY_SPLITS:
        column = f"rank_{split}_{100 - split}"
        out[column] = pd.Series(pd.NA, index=out.index, dtype="Int64")
        if other := _with_split(used, split):
            # Same airports as the main ranking, so only the weights differ.
            rescored = _score(kpi_points(pct, other)).loc[codes].where(out["score"].notna())
            out[column] = _ranks(rescored, out["passengers"])
            moved = (out[column] - out["rank"]).abs() > allowed_move
            out["weight_sensitive"] |= moved.fillna(False).astype(bool)
    return out.sort_values(["rank", "passengers"], ascending=[True, False], na_position="last")
