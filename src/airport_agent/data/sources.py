"""Download the raw public files. No analysis happens here.

A file that is already in the raw folder is not downloaded again. That also makes
manual downloads work: save the file under the expected name and re-run.
"""

import zipfile
from html.parser import HTMLParser
from pathlib import Path

import requests

BTS = "https://transtats.bts.gov"
# FMG is TranStats' id for "T-100 Segment (All Carriers)", which includes foreign airlines.
T100_FORM_URL = f"{BTS}/DL_SelectFields.aspx?gnoyr_VQ=FMG&QO_fu146_anzr=Nv4%20Pn44vr45"
ONTIME_URL = (
    f"{BTS}/PREZIP/On_Time_Reporting_Carrier_On_Time_Performance_1987_present_{{year}}_{{month}}.zip"
)
OURAIRPORTS_URL = "https://davidmegginson.github.io/ourairports-data/{name}.csv"

# Our column name -> the names BTS uses for it, compared without case and underscores.
T100_FIELDS = {
    "year": ("YEAR",),
    "month": ("MONTH",),
    "origin": ("ORIGIN",),
    "origin_country": ("ORIGINCOUNTRY",),
    "dest": ("DEST",),
    "dest_city": ("DESTCITYNAME",),
    "dest_country": ("DESTCOUNTRY",),
    "service_class": ("CLASS",),
    "distance_mi": ("DISTANCE",),
    "departures": ("DEPARTURESPERFORMED", "DEPPERFORMED"),
    "seats": ("SEATS",),
    "passengers": ("PASSENGERS",),
    "freight_lb": ("FREIGHT",),
}


class SourceError(RuntimeError):
    """A public source was unreachable or did not return what we expected."""


def match_t100_fields(names: list[str]) -> dict[str, str]:
    """Map each of our column names to the matching BTS name, or fail listing what is missing."""
    by_key = {name.strip().upper().replace("_", ""): name for name in names}
    found = {
        ours: by_key[alias]
        for ours, aliases in T100_FIELDS.items()
        for alias in aliases
        if alias in by_key
    }
    missing = sorted(set(T100_FIELDS) - set(found))
    if missing:
        raise SourceError(f"T-100 fields not found: {missing}. BTS offers: {sorted(names)}")
    return found


class _FormParser(HTMLParser):
    """Collect the hidden inputs and checkbox names of the TranStats download form."""

    def __init__(self) -> None:
        super().__init__()
        self.hidden: dict[str, str] = {}
        self.checkboxes: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag != "input" or not a.get("name"):
            return
        kind = (a.get("type") or "").lower()
        if kind == "hidden":
            self.hidden[a["name"]] = a.get("value") or ""
        elif kind == "checkbox":
            self.checkboxes.append(a["name"])


def t100_form_data(html: str, year: int) -> dict[str, str]:
    """Build the POST body that asks TranStats for one year of our T-100 fields."""
    form = _FormParser()
    form.feed(html)
    if "__VIEWSTATE" not in form.hidden:
        raise SourceError("The TranStats page has no download form; the site may have changed.")
    ticked = {name: "on" for name in match_t100_fields(form.checkboxes).values()}
    return form.hidden | ticked | {
        "cboGeography": "All",
        "cboYear": str(year),
        "cboPeriod": "All",
        "btnDownload": "Download",
    }


def _save(response: requests.Response, path: Path, *, expect_zip: bool) -> Path:
    """Write to a .part file first, so an interrupted download is never mistaken for a good one."""
    response.raise_for_status()
    part = path.with_name(path.name + ".part")
    with part.open("wb") as f:
        for chunk in response.iter_content(1 << 20):
            f.write(chunk)
    if expect_zip and not zipfile.is_zipfile(part):
        part.unlink()
        raise SourceError(f"{response.url} did not return a zip file.")
    return part.replace(path)


def fetch_t100(year: int, raw_dir: Path) -> Path:
    """T-100 has no fixed file URL: load the web form, then submit it like a browser would."""
    path = raw_dir / f"t100_segment_{year}.zip"
    if path.exists():
        return path
    with requests.Session() as session:
        page = session.get(T100_FORM_URL, timeout=60)
        page.raise_for_status()
        data = t100_form_data(page.text, year)
        with session.post(T100_FORM_URL, data=data, timeout=600, stream=True) as response:
            return _save(response, path, expect_zip=True)


def fetch_ontime(year: int, month: int, raw_dir: Path) -> Path:
    path = raw_dir / f"ontime_{year}_{month:02d}.zip"
    if path.exists():
        return path
    url = ONTIME_URL.format(year=year, month=month)
    with requests.get(url, timeout=600, stream=True) as response:
        return _save(response, path, expect_zip=True)


def fetch_ourairports(name: str, raw_dir: Path) -> Path:
    path = raw_dir / f"ourairports_{name}.csv"
    if path.exists():
        return path
    with requests.get(OURAIRPORTS_URL.format(name=name), timeout=120, stream=True) as response:
        return _save(response, path, expect_zip=False)
