"""Sanity checks on a freshly built snapshot, run before it is saved."""

import pandas as pd

MIN_PASSENGERS = 10_000  # scored universe, D-009
MUST_HAVE = ("LAX", "SNA", "ANC", "SFO", "BOS")  # airports in the assignment's questions


def check_snapshot(
    airports: pd.DataFrame, routes: pd.DataFrame, ontime: pd.DataFrame, years: list[int]
) -> tuple[list[str], list[str]]:
    """Return (errors, warnings). Errors block saving; warnings go into the manifest."""
    errors, warnings = [], []

    for label, codes in (
        ("airports", set(airports["code"])),
        ("on-time", set(ontime["origin"])),
        *((f"T-100 {y}", set(routes.loc[routes["year"] == y, "origin"])) for y in years),
    ):
        if missing := [c for c in MUST_HAVE if c not in codes]:
            errors.append(f"{label}: missing {missing}")

    for name, table in (("routes", routes), ("on-time", ontime)):
        numbers = table.select_dtypes("number").drop(columns="delay_signed_min", errors="ignore")
        if (numbers < 0).any().any():
            errors.append(f"{name}: negative values")
        if numbers.isna().any().any():
            errors.append(f"{name}: missing numbers")

    # Passenger flights only; a few over-full rows are reporting errors at the airline.
    scheduled = routes[routes["service_class"] == "F"]
    overfull = scheduled[scheduled["passengers"] > scheduled["seats"]]
    if len(overfull):
        warnings.append(f"{len(overfull)} routes report more passengers than seats")

    latest = scheduled[(scheduled["year"] == max(years)) & (scheduled["origin_country"] == "US")]
    pax = latest.groupby("origin")["passengers"].sum()
    universe = airports.set_index("code").reindex(pax[pax >= MIN_PASSENGERS].index)
    if unmatched := sorted(universe.index[universe["name"].isna()]):
        warnings.append(f"airports in T-100 but not in OurAirports: {unmatched}")
    matched = universe[universe["name"].notna()]
    if no_runway := sorted(matched.index[matched["open_runways"].fillna(0) == 0]):
        warnings.append(f"airports without an open paved runway of 4,000+ ft: {no_runway}")
    return errors, warnings
