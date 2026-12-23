"""Scoring tests. Most use tiny invented tables; the last few run on the committed snapshot."""

import pandas as pd
import pytest

from airport_agent.data import snapshot
from airport_agent.scoring.expansion import (
    DEFAULT_WEIGHTS,
    PILLARS,
    kpi_points,
    rank_airports,
    resolve_weights,
)
from airport_agent.scoring.kpis import (
    KPIS,
    ScoringError,
    airport_kpis,
    national_percentiles,
    percentile_rank,
)
from airport_agent.scoring.metrics import compare_congestion, demand_pressure, long_haul_share


def route(origin, dest, year=2025, cls="F", departures=100, seats=20_000, passengers=15_000, miles=500):
    return dict(
        year=year, origin=origin, dest=dest, service_class=cls, origin_country="US", dest_country="US",
        dest_city=f"{dest} city", distance_mi=miles, departures=departures, seats=seats, passengers=passengers,
    )


def airports_table(**runways):
    return pd.DataFrame(
        {"code": list(runways), "name": list(runways), "city": "X", "state": "MA",
         "open_runways": pd.array(list(runways.values()), dtype="Int16")}
    )


def ontime_table(**departed):
    return pd.DataFrame(
        [
            dict(year=2025, origin=code, departed=n, delayed_15=n // 5, delay_signed_min=-n,
                 delay_late_min=n * 10, taxi_out_flights=n, taxi_out_min=n * 15)
            for code, n in departed.items()
        ]
    )


@pytest.fixture
def kpis():
    routes = pd.DataFrame(
        [
            route("AAA", "BBB", year=2024, seats=16_000, passengers=12_000),
            route("AAA", "BBB"),
            route("AAA", "BBB", cls="G", departures=40, seats=0, passengers=0),
            route("BBB", "AAA", departures=60),
            route("CCC", "AAA", year=2024),
            route("CCC", "AAA", passengers=9_999),
        ]
    )
    return airport_kpis(
        airports_table(AAA=2, BBB=0, CCC=1), routes, ontime_table(AAA=400, BBB=364), 2025
    )


def test_universe_is_airports_with_10k_scheduled_passengers(kpis):
    assert list(kpis.index) == ["AAA", "BBB"]


def test_raw_kpis(kpis):
    a = kpis.loc["AAA"]
    assert a.load_factor == pytest.approx(0.75)
    assert a.passenger_growth == pytest.approx(0.25)
    assert a.seat_growth == pytest.approx(0.25)
    assert a.growth_gap == pytest.approx(0)
    assert a.flights == 300  # 100 passenger + 40 cargo out, 60 + 100 in
    assert a.flights_per_runway == 150
    assert (a.taxi_out_min, a.delayed_share) == (15, 0.2)


def test_early_departures_count_as_zero_in_the_average_delay(kpis):
    assert kpis.loc["AAA", "avg_delay_min"] == 10  # the signed version would be -1


def test_missing_data_stays_missing(kpis):
    b = kpis.loc["BBB"]
    assert pd.isna(b.passenger_growth) and pd.isna(b.growth_gap)  # no 2024 flights
    assert pd.isna(b.flights_per_runway)  # 0 open runways
    assert pd.isna(b.taxi_out_min) and pd.isna(b.avg_delay_min)  # 364 departures, needs 365


def test_percentile_rank_runs_from_0_to_100_shares_ties_and_skips_missing():
    ranks = percentile_rank(pd.Series([10, 20, 20, 1000, None]))
    assert ranks[:4].tolist() == pytest.approx([0, 50, 50, 100])
    assert pd.isna(ranks[4])


def pct_row(**values):
    return pd.DataFrame([dict.fromkeys(KPIS, 50.0) | values], index=["X"])


def test_the_worked_example_in_scoring_md():
    row = pct_row(load_factor=90, growth_gap=60, taxi_out=80, flights_per_runway=80, delays=80,
                  size=70, passenger_growth=40)
    assert kpi_points(row, resolve_weights()).loc["X"].sum() == pytest.approx(69.5)


def test_a_missing_kpi_moves_its_weight_inside_its_pillar_only():
    row = pct_row(load_factor=100, growth_gap=None, taxi_out=0, flights_per_runway=0, delays=0,
                  size=0, passenger_growth=100)
    points = kpi_points(row, resolve_weights()).loc["X"]
    assert points["load_factor"] == pytest.approx(30)  # 20 of the 40 points left, scaled to 60
    assert points["passenger_growth"] == pytest.approx(15)  # the other pillar is untouched


def test_weights_rescale_to_100_and_reject_nonsense():
    assert sum(DEFAULT_WEIGHTS.values()) == pytest.approx(100)
    no_delays = resolve_weights({"delays": 0})
    assert no_delays["delays"] == 0
    assert sum(no_delays.values()) == pytest.approx(100)
    assert no_delays["size"] / no_delays["load_factor"] == pytest.approx(25 / 20)
    for bad in ({"noise": 1}, {"size": -1}, {"size": float("nan")}, dict.fromkeys(KPIS, 0)):
        with pytest.raises(ScoringError):
            resolve_weights(bad)


def kpi_table(n=10, **columns):
    """n airports A0, A1, ... where every KPI rises with the number, unless overridden."""
    base = [float(i) for i in range(n)]
    names = ["load_factor", "growth_gap", "taxi_out_min", "flights_per_runway", "delayed_share",
             "avg_delay_min", "passenger_growth"]
    table = pd.DataFrame(dict.fromkeys(names, base), index=[f"A{i}" for i in range(n)])
    table["passengers"] = [1_000_000 + i for i in range(n)]
    table["passengers_before"] = 1_000_000
    table[["name", "city", "state"]] = "x"
    return table.assign(**columns)


def test_ranking_is_best_first_and_national_scores_do_not_depend_on_the_question():
    k = kpi_table()
    everyone, some = rank_airports(k), rank_airports(k, ["A2", "A7", "A2"])
    assert list(everyone.index[:2]) == ["A9", "A8"]
    assert everyone.loc["A9", "score"] == 100
    assert list(some.index) == ["A7", "A2"] and some["rank"].tolist() == [1, 2]
    assert some.loc["A7", "score"] == everyone.loc["A7", "score"]
    assert some.loc["A7", "national_rank"] == 3


def test_ties_go_to_the_larger_airport_then_the_code():
    flat = dict.fromkeys(
        ["load_factor", "growth_gap", "taxi_out_min", "flights_per_runway", "delayed_share",
         "avg_delay_min", "passenger_growth"], 1.0)
    only_load = {k: 0 for k in KPIS if k != "load_factor"}
    k = kpi_table(3, **flat, passengers=[600_000, 900_000, 600_000])
    assert list(rank_airports(k, weights=only_load).index) == ["A1", "A0", "A2"]


def test_too_much_missing_data_means_no_rank():
    k = kpi_table()
    k.loc["A9", ["growth_gap", "passenger_growth"]] = None  # 20 + 15 points
    k.loc["A8", ["taxi_out_min", "delayed_share", "avg_delay_min", "flights_per_runway"]] = None  # 20
    r = rank_airports(k)
    assert r.index[-1] == "A9" and pd.isna(r.loc["A9", "rank"]) and pd.isna(r.loc["A9", "score"])
    assert r.loc["A9", "missing"] == ["growth_gap", "passenger_growth"]
    assert r.loc["A8", "rank"] == 1 and r.loc["A8", "missing_points"] == 20


def test_confidence_labels():
    k = kpi_table()
    k.loc["A1", "flights_per_runway"] = None
    k.loc["A2", "passengers"] = 499_999
    k.loc["A3", ["taxi_out_min", "delayed_share", "avg_delay_min"]] = None
    c = rank_airports(k)["confidence"]
    assert (c["A0"], c["A1"], c["A2"], c["A3"]) == ("high", "medium", "medium", "low")
    k.loc["A1", "passengers"] = 499_999  # small, and one KPI missing
    assert rank_airports(k).loc["A1", "confidence"] == "low"
    k.loc["A1", "passengers"] = 500_000
    # A KPI the analyst switched off is not missing.
    assert rank_airports(k, weights={"flights_per_runway": 0}).loc["A1", "confidence"] == "high"


def test_an_airport_whose_rank_depends_on_the_split_is_flagged():
    # A0 is best on demand and worst on size + growth; everyone else is level-headed.
    k = kpi_table(40)
    for column in ("load_factor", "growth_gap", "taxi_out_min", "flights_per_runway",
                   "delayed_share", "avg_delay_min"):
        k.loc["A0", column] = 100.0
    r = rank_airports(k)
    assert r.loc["A0", "weight_sensitive"]
    assert abs(r.loc["A0", "rank_70_30"] - r.loc["A0", "rank_50_50"]) > 3
    assert not r.loc["A39", "weight_sensitive"]


def test_a_long_list_allows_moves_of_up_to_5_percent():
    k = kpi_table(200)
    for column in ("passengers", "passenger_growth"):  # size + growth now disagrees with demand
        k[column] = k[column].sample(frac=1, random_state=1).to_list()
    r = rank_airports(k)
    moves = pd.concat([(r[c] - r["rank"]).abs() for c in ("rank_50_50", "rank_70_30")], axis=1).max(axis=1)
    assert ((moves > 3) & (moves <= 10)).any() and (moves > 10).any()
    assert (r["weight_sensitive"] == (moves > 10)).all()


def test_no_split_check_when_one_pillar_is_switched_off():
    r = rank_airports(kpi_table(), weights=dict.fromkeys(PILLARS["size_growth"], 0))
    assert r["rank"].notna().all() and r["rank_50_50"].isna().all() and not r["weight_sensitive"].any()


def test_unknown_airports_are_an_error():
    with pytest.raises(ScoringError, match="ZZZ"):
        rank_airports(kpi_table(), ["A1", "ZZZ"])


def test_congestion_names_the_worse_airport_per_kpi_only_when_all_have_it():
    k = kpi_table(open_runways=1, flights=1)
    k.loc["A1", "taxi_out_min"] = 50
    k.loc["A2", "flights_per_runway"] = None
    result = compare_congestion(k, ["A1", "A2"])
    worst = result["most_congested"]
    assert worst["taxi_out_min"] == ["A1"] and worst["delayed_share"] == ["A2"]
    assert worst["flights_per_runway"] == []
    assert result["airports"].loc["A2", "missing"] == ["flights_per_runway"]


def test_long_haul_is_strictly_over_the_line_and_split_by_passenger_and_cargo():
    routes = pd.DataFrame(
        [
            route("ANC", "AT", departures=50, miles=3000),
            route("ANC", "FAR", departures=10, miles=3001),
            route("ANC", "FAR", cls="L", departures=5, miles=3001),
            route("ANC", "HKG", cls="G", departures=20, miles=5000),
            route("ANC", "HKG", cls="P", departures=15, miles=5000),
            route("ANC", "HKG", year=2024, departures=999, miles=5000),
            route("HKG", "ANC", departures=999, miles=5000),
        ]
    )
    r = long_haul_share(routes, "ANC", 2025)
    assert r["all"] == {"departures": 100, "long_haul": 50, "share": 0.5}
    assert r["passenger"] == {"departures": 65, "long_haul": 15, "share": pytest.approx(15 / 65)}
    assert r["cargo"]["share"] == 1.0
    assert r["share_at_other_thresholds"] == {2800: 1.0, 3200: 0.35}
    assert r["threshold_sensitive"] is True
    top = r["top_destinations"]
    assert top["dest"].tolist() == ["HKG", "FAR"] and top["departures"].tolist() == [35, 15]


def test_long_haul_with_no_flights_in_a_group_or_at_all():
    routes = pd.DataFrame([route("AAA", "BBB")])
    r = long_haul_share(routes, "AAA", 2025)
    assert r["all"]["share"] == 0 and r["cargo"]["share"] is None
    assert r["top_destinations"].empty and r["threshold_sensitive"] is False
    with pytest.raises(ScoringError, match="ZZZ"):
        long_haul_share(routes, "ZZZ", 2025)


# --- The committed snapshot: the assignment's questions, with the numbers in docs/DATA.md ---


@pytest.fixture(scope="module")
def real():
    routes = snapshot.load_routes()
    return airport_kpis(snapshot.load_airports(), routes, snapshot.load_ontime(), 2025), routes


def test_real_new_england_ranking(real):
    kpis, _ = real
    assert len(kpis) == 396
    codes = list(kpis.index[kpis["state"].isin(["CT", "MA", "ME", "NH", "RI", "VT"])])
    r = rank_airports(kpis, codes)
    assert set(r.index[:2]) == {"BOS", "BTV"}
    ranked = r[r["score"].notna()]
    assert ranked["score"].between(0, 100).all()
    totals = ranked[[f"{k}_points" for k in KPIS]].sum(axis=1)
    assert (totals - ranked["score"]).abs().max() <= 0.051  # the parts add up to the score
    pd.testing.assert_frame_equal(r, rank_airports(kpis, codes))


def test_real_data_traps(real):
    kpis, _ = real
    for code in ("BID", "CPX", "FRD", "LKE"):  # no open paved runway of 4,000+ ft
        assert pd.isna(kpis.loc[code, "flights_per_runway"])
    assert pd.isna(rank_airports(kpis).loc["GUF", "rank"])  # no scheduled passengers in 2024
    assert national_percentiles(kpis).stack().dropna().between(0, 100).all()


def test_real_anchorage_long_haul(real):
    r = long_haul_share(real[1], "ANC", 2025)
    assert round(r["all"]["share"], 2) == 0.31
    assert {m: round(s, 2) for m, s in r["share_at_other_thresholds"].items()} == {2800: 0.41, 3200: 0.23}
    assert r["threshold_sensitive"]
    assert r["cargo"]["share"] > 0.5 > 0.05 > r["passenger"]["share"]


def test_real_sfo_and_la(real):
    kpis, routes = real
    sfo = demand_pressure(kpis, routes, "SFO", 2025)
    assert sfo["demand_outgrew_seats"] is False  # seats grew faster than passengers
    assert sfo["missing"] == [] and 0 < sfo["score"] < 100
    assert len(sfo["busiest_routes"]) == 10
    worst = compare_congestion(kpis, ["LAX", "SNA"])["most_congested"]
    assert worst["taxi_out_min"] == ["LAX"] and worst["delayed_share"] == ["SNA"]
