"""Shrink the raw files into three small tables. Pure functions: files in, DataFrames out.

The tables hold sums and counts, never averages or percentages. Averages can't be combined
later, and choosing the formula is the scoring module's job.
"""

import zipfile
from pathlib import Path

import pandas as pd

from airport_agent.data.sources import SourceError, match_t100_fields

# OurAirports lists US territories as their own countries.
US_COUNTRIES = ("US", "PR", "VI", "GU", "AS", "MP")
MIN_RUNWAY_FT = 4000
# "PER" is OurAirports' code for a permanent surface (Cedar Rapids uses it for its jet runways).
PAVED_PREFIXES = ("ASP", "CON", "BIT", "PEM", "PER", "PAVED")
# Airports BTS still files under a code OurAirports has dropped: OurAirports ident -> BTS code.
BTS_CODES = {
    "KPBI": "PBI",  # West Palm Beach, now DJT
    "TJRV": "JRV",  # Ceiba, Puerto Rico, now NRR
}
AIRPORT_SIZE_ORDER = ["large_airport", "medium_airport", "small_airport", "seaplane_base", "heliport"]

ROUTE_KEYS = ["year", "origin", "dest", "service_class"]
ROUTE_SUMS = ["departures", "seats", "passengers", "freight_lb"]
ONTIME_COLUMNS = ["Year", "Month", "Origin", "DepDelay", "DepDelayMinutes", "DepDel15", "TaxiOut", "Cancelled"]


def _read_csv(source, **kwargs) -> pd.DataFrame:
    # Only empty cells are missing: by default pandas would also drop Namibia's code, "NA".
    return pd.read_csv(source, keep_default_na=False, na_values=[""], low_memory=False, **kwargs)


def _read_zipped_csv(path: Path, **kwargs) -> pd.DataFrame:
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".csv")]
        if len(names) != 1:
            raise SourceError(f"{path.name}: expected one CSV, found {names}")
        with z.open(names[0]) as f:
            return _read_csv(f, encoding="latin-1", **kwargs)


def _require_months(df: pd.DataFrame, year: int, months: set[int], label: str) -> None:
    years, found = set(df["year"]), set(df["month"])
    if years != {year} or found != months:
        raise SourceError(
            f"{label}: expected {year} months {sorted(months)}, got {sorted(years)} months {sorted(found)}"
        )


def build_routes(t100_zip: Path, year: int) -> pd.DataFrame:
    """One row per year, origin, destination and service class, summed over months and airlines.

    Keeps flights into the US as well as out of it: flights per runway needs arrivals.
    """
    raw = _read_zipped_csv(t100_zip)
    fields = match_t100_fields([c for c in raw.columns if not c.startswith("Unnamed")])
    df = raw.rename(columns={bts: ours for ours, bts in fields.items()})[list(fields)]
    _require_months(df, year, set(range(1, 13)), t100_zip.name)
    routes = df.groupby(ROUTE_KEYS, as_index=False).agg(
        {
            "origin_country": "first",
            "dest_country": "first",
            "dest_city": "first",
            "distance_mi": "max",  # constant per route
            **{c: "sum" for c in ROUTE_SUMS},
        }
    )
    return routes.astype({"year": "int16", "distance_mi": "int32"} | {c: "int64" for c in ROUTE_SUMS})


def build_ontime_month(ontime_zip: Path, year: int, month: int) -> pd.DataFrame:
    """Sums and counts per origin airport for one month (about 600k flights in)."""
    df = _read_zipped_csv(ontime_zip, usecols=ONTIME_COLUMNS)
    df = df.rename(columns={"Year": "year", "Month": "month", "Origin": "origin"})
    _require_months(df, year, {month}, ontime_zip.name)
    return df.groupby(["year", "origin"], as_index=False).agg(
        scheduled=("origin", "size"),
        cancelled=("Cancelled", "sum"),
        departed=("DepDelay", "count"),  # flights with a known departure delay
        delayed_15=("DepDel15", "sum"),
        # Two versions: signed lets early flights offset late ones, late_min counts early as 0.
        delay_signed_min=("DepDelay", "sum"),
        delay_late_min=("DepDelayMinutes", "sum"),
        taxi_out_flights=("TaxiOut", "count"),
        taxi_out_min=("TaxiOut", "sum"),
    )


def build_ontime(months: list[pd.DataFrame]) -> pd.DataFrame:
    """One row per year and origin airport."""
    total = pd.concat(months).groupby(["year", "origin"], as_index=False).sum()
    return total.astype({c: "int64" for c in total.columns if c != "origin"} | {"year": "int16"})


def build_airports(airports_csv: Path, runways_csv: Path) -> pd.DataFrame:
    """US airports with state, location and number of open runways (rule in SCORING.md section 1)."""
    a = _read_csv(airports_csv)
    a = a[a["iso_country"].isin(US_COUNTRIES) & a["type"].isin(AIRPORT_SIZE_ORDER)].copy()

    r = _read_csv(runways_csv)
    is_open = (
        (r["closed"] == 0)
        & (r["length_ft"] >= MIN_RUNWAY_FT)
        & r["surface"].fillna("").str.strip().str.upper().str.startswith(PAVED_PREFIXES)
    )
    # Airports with no runway rows at all stay missing; airports with only short strips get 0.
    runways = is_open.groupby(r["airport_ident"]).sum()
    a["open_runways"] = a["ident"].map(runways).astype("Int16")

    # BTS uses the IATA code, or the FAA code where there is none. IATA wins a clash.
    a["code"] = a["ident"].map(BTS_CODES).fillna(a["iata_code"]).fillna(a["local_code"])
    a["_no_iata"] = a["iata_code"].isna()
    a["_size"] = a["type"].map(AIRPORT_SIZE_ORDER.index)
    a = a.dropna(subset=["code"]).sort_values(["code", "_no_iata", "_size"]).drop_duplicates("code")

    # "US-MA" -> "MA"; territories have regions like "PR-U-A", so use the country code there.
    a["state"] = a["iso_region"].str.split("-").str[1].where(a["iso_country"] == "US", a["iso_country"])
    a = a.rename(columns={"municipality": "city", "latitude_deg": "lat", "longitude_deg": "lon"})
    return a[["code", "name", "city", "state", "lat", "lon", "type", "open_runways"]].reset_index(drop=True)
