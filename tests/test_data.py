"""Loader tests on tiny hand-made files. The numbers are invented; only the logic is tested."""

import zipfile

import pandas as pd
import pytest

from airport_agent.data import fetch, snapshot, sources, transform
from airport_agent.data.checks import check_snapshot

T100_HEADER = (
    "DEPARTURES_PERFORMED,SEATS,PASSENGERS,FREIGHT,DISTANCE,ORIGIN,ORIGIN_COUNTRY,"
    "DEST,DEST_CITY_NAME,DEST_COUNTRY,YEAR,MONTH,CLASS"
)
ONTIME_HEADER = "Year,Month,Origin,DepDelay,DepDelayMinutes,DepDel15,TaxiOut,Cancelled"


def make_zip(path, header, rows):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("data.csv", "\n".join([header, *rows]) + "\n")
    return path


def t100_rows(year=2025, months=range(1, 13)):
    return [f'10,1000,800,5,2500,BOS,US,LAX,"Los Angeles, CA",US,{year},{m},F' for m in months]


def test_routes_sum_months_and_airlines_but_split_service_class(tmp_path):
    rows = t100_rows() + [
        '1,100,50,0,2500,BOS,US,LAX,"Los Angeles, CA",US,2025,1,F',  # second airline
        '3,0,0,900,2500,BOS,US,LAX,"Los Angeles, CA",US,2025,1,G',  # cargo
    ]
    routes = transform.build_routes(make_zip(tmp_path / "t.zip", T100_HEADER, rows), 2025)
    by_class = routes.set_index("service_class")
    assert list(by_class.index) == ["F", "G"]
    assert by_class.loc["F", ["departures", "seats", "passengers"]].tolist() == [121, 12100, 9650]
    assert by_class.loc["G", ["departures", "freight_lb"]].tolist() == [3, 900]


def test_routes_keep_flights_into_the_us_and_namibia(tmp_path):
    rows = t100_rows() + ['2,0,0,1,7000,WDH,NA,JFK,"New York, NY",US,2025,3,P']
    routes = transform.build_routes(make_zip(tmp_path / "t.zip", T100_HEADER, rows), 2025)
    assert routes.set_index("origin").loc["WDH", "origin_country"] == "NA"


@pytest.mark.parametrize("rows", [t100_rows(months=range(1, 12)), t100_rows(year=2024)])
def test_routes_reject_an_incomplete_or_wrong_year(tmp_path, rows):
    with pytest.raises(sources.SourceError, match="expected 2025"):
        transform.build_routes(make_zip(tmp_path / "t.zip", T100_HEADER, rows), 2025)


def test_ontime_leaves_cancelled_flights_out_of_delay_counts(tmp_path):
    jan = make_zip(
        tmp_path / "1.zip",
        ONTIME_HEADER,
        ["2025,1,SNA,20,20,1,12,0", "2025,1,SNA,-5,0,0,10,0", "2025,1,SNA,,,,,1"],
    )
    feb = make_zip(tmp_path / "2.zip", ONTIME_HEADER, ["2025,2,SNA,0,0,0,14,0"])
    months = [transform.build_ontime_month(jan, 2025, 1), transform.build_ontime_month(feb, 2025, 2)]
    row = transform.build_ontime(months).iloc[0]
    assert (row.scheduled, row.cancelled, row.departed, row.delayed_15) == (4, 1, 3, 1)
    assert (row.delay_signed_min, row.delay_late_min) == (15, 20)
    assert (row.taxi_out_flights, row.taxi_out_min) == (3, 36)


@pytest.fixture
def ourairports(tmp_path):
    airports, runways = tmp_path / "a.csv", tmp_path / "r.csv"
    airports.write_text(
        "ident,type,name,latitude_deg,longitude_deg,iso_country,iso_region,municipality,iata_code,local_code\n"
        "KBOS,large_airport,Logan,42.3,-71.0,US,US-MA,Boston,BOS,BOS\n"
        "XBOS,small_airport,Clash,40,-90,US,US-IL,Nowhere,,BOS\n"
        "TJSJ,large_airport,San Juan,18.4,-66,PR,PR-U-A,San Juan,SJU,SJU\n"
        "KNOR,small_airport,No Runway Rows,40,-90,US,US-IL,Nowhere,,NRR\n"
        "KOLD,closed,Old,40,-90,US,US-IL,Nowhere,OLD,OLD\n"
        "KPBI,large_airport,Renamed,26.7,-80.1,US,US-FL,West Palm Beach,DJT,DJT\n"
        "EGLL,large_airport,Heathrow,51,0,GB,GB-ENG,London,LHR,\n"
    )
    runways.write_text(
        "airport_ident,length_ft,surface,closed\n"
        "KBOS,10000,ASPH-G,0\nKBOS,7000,Concrete,0\n"
        "KBOS,2500,ASP,0\nKBOS,9000,ASP,1\nKBOS,9000,TURF,0\nKBOS,9000,,0\n"
        "TJSJ,3000,ASP,0\nKPBI,10000,PER,0\n"
    )
    return transform.build_airports(airports, runways).set_index("code")


def test_airports_are_open_us_airports_and_iata_wins_a_code_clash(ourairports):
    assert set(ourairports.index) == {"BOS", "SJU", "NRR", "PBI"}
    assert ourairports.loc["BOS", "name"] == "Logan"
    assert ourairports["state"].to_dict() == {"BOS": "MA", "SJU": "PR", "NRR": "IL", "PBI": "FL"}


def test_open_runways_are_paved_long_and_not_closed(ourairports):
    assert ourairports.loc["BOS", "open_runways"] == 2
    assert ourairports.loc["SJU", "open_runways"] == 0
    assert ourairports.loc["PBI", "open_runways"] == 1  # "PER" means a permanent surface
    assert pd.isna(ourairports.loc["NRR", "open_runways"])


def test_a_renamed_airport_keeps_the_code_bts_uses(ourairports):
    assert ourairports.loc["PBI", "name"] == "Renamed"
    assert "DJT" not in ourairports.index


def test_t100_form_ticks_only_our_fields_and_keeps_hidden_state():
    boxes = [aliases[0] for aliases in sources.T100_FIELDS.values()] + ["MAIL"]
    html = '<input type="hidden" name="__VIEWSTATE" value="abc">' + "".join(
        f'<input type="checkbox" name="{b}">' for b in boxes
    )
    data = sources.t100_form_data(html, 2025)
    assert data["__VIEWSTATE"] == "abc" and data["cboYear"] == "2025"
    assert data["DEPARTURESPERFORMED"] == "on" and "MAIL" not in data


def test_a_renamed_bts_field_fails_loudly():
    with pytest.raises(sources.SourceError, match="seats"):
        sources.match_t100_fields(["YEAR", "MONTH"])


def small_snapshot():
    codes = ["LAX", "SNA", "ANC", "SFO", "BOS"]
    airports = pd.DataFrame({"code": codes, "name": codes, "open_runways": 2})
    routes = pd.DataFrame(
        [
            dict(year=y, origin=c, dest="JFK", service_class="F", origin_country="US",
                 passengers=20_000, seats=25_000)
            for y in (2024, 2025)
            for c in codes
        ]
    )
    ontime = pd.DataFrame({"origin": codes, "departed": 1000, "delay_signed_min": -10})
    return dict(airports=airports, routes=routes, ontime=ontime)


def test_checks_pass_on_good_data_and_allow_early_departures():
    assert check_snapshot(**small_snapshot(), years=[2024, 2025]) == ([], [])


def test_checks_report_missing_airports_and_runways():
    tables = small_snapshot()
    tables["ontime"] = tables["ontime"][lambda d: d["origin"] != "SNA"]
    tables["airports"].loc[0, "open_runways"] = 0
    errors, warnings = check_snapshot(**tables, years=[2024, 2025])
    assert errors == ["on-time: missing ['SNA']"]
    assert warnings == ["airports without an open paved runway of 4,000+ ft: ['LAX']"]


def test_saved_snapshot_reads_back_and_callers_cannot_change_it(tmp_path, monkeypatch):
    fetch.save(small_snapshot(), 2025, [], tmp_path)
    monkeypatch.setattr(snapshot, "DATA_DIR", tmp_path)
    snapshot._table.cache_clear()
    mine = snapshot.load_airports()
    mine["code"] = "changed"
    assert "LAX" in set(snapshot.load_airports()["code"])
    assert snapshot.load_manifest()["rows"]["routes"] == 10
    snapshot._table.cache_clear()


def test_missing_snapshot_says_how_to_build_it(tmp_path, monkeypatch):
    monkeypatch.setattr(snapshot, "DATA_DIR", tmp_path)
    with pytest.raises(snapshot.SnapshotMissing, match="airport-fetch-data"):
        snapshot.load_manifest()
