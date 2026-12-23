"""Rebuild the snapshot in data/ from the public sources: uv run airport-fetch-data"""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from airport_agent.data import sources, transform
from airport_agent.data.checks import check_snapshot
from airport_agent.data.snapshot import DATA_DIR


def build(year: int, raw_dir: Path) -> dict[str, pd.DataFrame]:
    raw_dir.mkdir(parents=True, exist_ok=True)

    print("OurAirports: airports and runways")
    airports = transform.build_airports(
        sources.fetch_ourairports("airports", raw_dir), sources.fetch_ourairports("runways", raw_dir)
    )

    routes = []
    for y in (year - 1, year):  # the year before is only needed for growth
        print(f"T-100 Segment {y}")
        routes.append(transform.build_routes(sources.fetch_t100(y, raw_dir), y))

    months = []
    for month in range(1, 13):
        print(f"On-Time {year}-{month:02d}")
        months.append(transform.build_ontime_month(sources.fetch_ontime(year, month, raw_dir), year, month))

    return {
        "airports": airports,
        "routes": pd.concat(routes, ignore_index=True),
        "ontime": transform.build_ontime(months),
    }


def save(tables: dict[str, pd.DataFrame], year: int, warnings: list[str], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_parquet(out_dir / f"{name}.parquet", index=False)
    manifest = {
        "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "analysis_year": year,
        "growth_base_year": year - 1,
        "sources": {
            "airports": "OurAirports airports.csv and runways.csv",
            "routes": "BTS T-100 Segment (All Carriers)",
            "ontime": "BTS On-Time Performance, Reporting Carrier (domestic flights of large US airlines)",
        },
        "rows": {name: len(table) for name, table in tables.items()},
        "warnings": warnings,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", type=int, default=2025, help="analysis year (default: 2025)")
    parser.add_argument("--raw-dir", type=Path, default=DATA_DIR / "raw", help="where raw downloads are kept")
    args = parser.parse_args()

    tables = build(args.year, args.raw_dir)
    errors, warnings = check_snapshot(**tables, years=[args.year - 1, args.year])
    for warning in warnings:
        print(f"warning: {warning}")
    if errors:
        raise SystemExit("Snapshot not saved:\n- " + "\n- ".join(errors))
    save(tables, args.year, warnings, DATA_DIR)
    print(f"Saved to {DATA_DIR}")


if __name__ == "__main__":
    main()
