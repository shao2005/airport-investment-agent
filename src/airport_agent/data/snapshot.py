"""Read the committed snapshot. This is the only data module the scoring and tools import."""

import json
from functools import lru_cache
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parents[3] / "data"
TABLES = ("airports", "routes", "ontime")


class SnapshotMissing(RuntimeError):
    pass


def _path(filename: str) -> Path:
    path = DATA_DIR / filename
    if not path.exists():
        raise SnapshotMissing(f"{path} not found. Build it with: uv run airport-fetch-data")
    return path


@lru_cache
def _table(name: str) -> pd.DataFrame:
    return pd.read_parquet(_path(f"{name}.parquet"))


# Each call returns a copy, so a caller can't change the cached table for everyone else.
def load_airports() -> pd.DataFrame:
    return _table("airports").copy()


def load_routes() -> pd.DataFrame:
    return _table("routes").copy()


def load_ontime() -> pd.DataFrame:
    return _table("ontime").copy()


def load_manifest() -> dict:
    """Where the snapshot came from: sources, years, build date, row counts, warnings."""
    return json.loads(_path("manifest.json").read_text())
