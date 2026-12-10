"""Fetchers for first-party data publishers.

Every fetcher returns a snapshot::

    {"values": {region_id: float}, "meta": {...provenance...}}

Region ids are 2-digit state FIPS codes for ``us-states`` and ISO 3166-1
alpha-3 codes for ``world``. Nothing here estimates, interpolates or fills
gaps: a region the publisher has no figure for is simply absent, and the map
draws it as "no data".

All endpoints are public and need no API key.
"""

from __future__ import annotations

import ast
import csv
import io
import operator
from datetime import datetime, timezone

import httpx

from .basemap import US_ABBR

USER_AGENT = "mapgen/1.0 (map puzzle data pipeline)"
STATE_FIPS_BY_ABBR = {abbr: fips for fips, abbr in US_ABBR.items()}
STATE_NAMES = {
    "Alabama": "01", "Alaska": "02", "Arizona": "04", "Arkansas": "05", "California": "06",
    "Colorado": "08", "Connecticut": "09", "Delaware": "10", "District of Columbia": "11",
    "Florida": "12", "Georgia": "13", "Hawaii": "15", "Idaho": "16", "Illinois": "17",
    "Indiana": "18", "Iowa": "19", "Kansas": "20", "Kentucky": "21", "Louisiana": "22",
    "Maine": "23", "Maryland": "24", "Massachusetts": "25", "Michigan": "26", "Minnesota": "27",
    "Mississippi": "28", "Missouri": "29", "Montana": "30", "Nebraska": "31", "Nevada": "32",
    "New Hampshire": "33", "New Jersey": "34", "New Mexico": "35", "New York": "36",
    "North Carolina": "37", "North Dakota": "38", "Ohio": "39", "Oklahoma": "40", "Oregon": "41",
    "Pennsylvania": "42", "Rhode Island": "44", "South Carolina": "45", "South Dakota": "46",
    "Tennessee": "47", "Texas": "48", "Utah": "49", "Vermont": "50", "Virginia": "51",
    "Washington": "53", "West Virginia": "54", "Wisconsin": "55", "Wyoming": "56",
}


class SourceError(RuntimeError):
    pass


def _get(url: str, **kwargs) -> httpx.Response:
    resp = httpx.get(url, headers={"User-Agent": USER_AGENT}, timeout=90.0, follow_redirects=True, **kwargs)
    resp.raise_for_status()
    return resp


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _num(raw) -> float | None:
    try:
        return float(str(raw).replace(",", ""))
    except (TypeError, ValueError):
        return None


# --------------------------------------------------------------------------- #
# Tiny arithmetic evaluator for derived columns, e.g. "DEATHS2025 / POPESTIMATE2025 * 1000"
# --------------------------------------------------------------------------- #

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


def _evaluate(expr: str, row: dict) -> float | None:
    def walk(node):
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.Name):
            value = _num(row.get(node.id))
            if value is None:
                raise KeyError(node.id)
            return value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](walk(node.left), walk(node.right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -walk(node.operand)
        raise SourceError(f"Unsupported expression: {expr!r}")

    try:
        return walk(ast.parse(expr, mode="eval"))
    except (KeyError, ZeroDivisionError):
        return None


# --------------------------------------------------------------------------- #
# World Bank - World Development Indicators
# --------------------------------------------------------------------------- #

def fetch_worldbank(cfg: dict) -> dict:
    """Latest available value per country for one indicator.

    cfg: indicator (e.g. "SP.DYN.LE00.IN"), max_age (years to look back, default 6)
    """
    indicator = cfg["indicator"]
    max_age = int(cfg.get("max_age", 6))
    this_year = datetime.now(timezone.utc).year
    base = "https://api.worldbank.org/v2"

    # Aggregates ("World", "High income"...) share the endpoint with countries.
    countries = _get(f"{base}/country", params={"format": "json", "per_page": 400}).json()[1]
    real = {c["id"] for c in countries if c["region"]["id"] != "NA"}

    api_url = f"{base}/country/all/indicator/{indicator}"
    params = {"format": "json", "per_page": 20000, "date": f"{this_year - max_age}:{this_year}"}
    payload = _get(api_url, params=params).json()
    if len(payload) < 2 or not payload[1]:
        raise SourceError(f"World Bank returned no rows for {indicator}")

    values: dict[str, float] = {}
    years: dict[str, int] = {}
    for row in payload[1]:
        iso3 = row["countryiso3code"]
        if iso3 not in real or row["value"] is None:
            continue
        year = int(row["date"])
        if iso3 not in years or year > years[iso3]:
            years[iso3], values[iso3] = year, float(row["value"])

    span = sorted(set(years.values()))
    return {
        "values": values,
        "meta": {
            "publisher": "World Bank, World Development Indicators",
            "series": payload[1][0]["indicator"]["value"],
            "seriesId": indicator,
            "apiUrl": api_url,
            "period": str(span[-1]) if len(span) == 1 else f"{span[0]}-{span[-1]}",
            "periodNote": "latest available year per country",
            "lastUpdated": payload[0].get("lastupdated"),
            "retrieved": _now(),
            "regionPeriods": {k: str(v) for k, v in years.items()},
        },
    }


# --------------------------------------------------------------------------- #
# CDC - data.cdc.gov (Socrata)
# --------------------------------------------------------------------------- #

def fetch_cdc(cfg: dict) -> dict:
    """One value per state from a data.cdc.gov dataset.

    cfg: dataset (4x4 id), where (SoQL filter), value_field, state_field,
         year_field (optional - the newest year covering at least ``min_states``
         states is used; default 50, so a year with suppressed states is skipped)
    """
    api_url = f"https://data.cdc.gov/resource/{cfg['dataset']}.json"
    params = {"$limit": 50000}
    if cfg.get("where"):
        params["$where"] = cfg["where"]
    rows = _get(api_url, params=params).json()
    if not rows:
        raise SourceError(f"CDC dataset {cfg['dataset']} returned no rows")

    state_field, value_field, year_field = cfg["state_field"], cfg["value_field"], cfg.get("year_field")

    def fips(row) -> str | None:
        raw = str(row.get(state_field, "")).strip()
        return STATE_FIPS_BY_ABBR.get(raw) or STATE_NAMES.get(raw)

    by_year: dict[str, dict[str, float]] = {}
    for row in rows:
        fid, value = fips(row), _num(row.get(value_field))
        if fid is None or value is None:
            continue
        year = str(row.get(year_field, "")) if year_field else ""
        bucket = by_year.setdefault(year, {})
        if fid in bucket:
            raise SourceError(f"Filter is not specific enough: two rows for state {fid} in {year or 'dataset'}")
        bucket[fid] = value

    min_states = int(cfg.get("min_states", 50))
    usable = [y for y, vals in by_year.items() if len(vals) >= min_states]
    if not usable:
        raise SourceError(f"No year of {cfg['dataset']} covers at least {min_states} states")
    year = max(usable)
    return {
        "values": by_year[year],
        "meta": {
            "publisher": cfg.get("publisher", "Centers for Disease Control and Prevention"),
            "seriesId": cfg["dataset"],
            "apiUrl": api_url,
            "filter": cfg.get("where"),
            "period": year or cfg.get("period", ""),
            "retrieved": _now(),
        },
    }


# --------------------------------------------------------------------------- #
# U.S. Census Bureau - Population Estimates Program (flat file, no key)
# --------------------------------------------------------------------------- #

def fetch_census_popest(cfg: dict) -> dict:
    """State totals file from the Vintage population estimates.

    cfg: vintage (e.g. 2025), expr (arithmetic over the file's columns)
    """
    vintage = int(cfg["vintage"])
    api_url = (
        f"https://www2.census.gov/programs-surveys/popest/datasets/2020-{vintage}"
        f"/state/totals/NST-EST{vintage}-ALLDATA.csv"
    )
    text = _get(api_url).content.decode("latin-1")
    values = {}
    for row in csv.DictReader(io.StringIO(text)):
        if row["SUMLEV"] != "040" or row["STATE"] not in US_ABBR:
            continue
        value = _evaluate(cfg["expr"], row)
        if value is not None:
            values[row["STATE"]] = value
    return {
        "values": values,
        "meta": {
            "publisher": "U.S. Census Bureau, Population Estimates Program",
            "seriesId": f"NST-EST{vintage}-ALLDATA: {cfg['expr']}",
            "apiUrl": api_url,
            "period": str(cfg.get("period", vintage)),
            "retrieved": _now(),
        },
    }


# --------------------------------------------------------------------------- #
# NOAA NCEI - Climate at a Glance, statewide mapping
# --------------------------------------------------------------------------- #

def fetch_noaa(cfg: dict) -> dict:
    """Annual statewide climate value.

    cfg: parameter (tavg | tmax | tmin | pcp), year
    Hawaii and DC are not part of NOAA's statewide series.
    """
    year, parameter = int(cfg["year"]), cfg["parameter"]
    api_url = (
        "https://www.ncei.noaa.gov/access/monitoring/climate-at-a-glance/statewide/mapping/"
        f"110-{parameter}-{year}12-12.csv"
    )
    lines = _get(api_url).text.splitlines()
    header = [line for line in lines if line.startswith("#")]
    body = [line for line in lines if line and not line.startswith("#")]
    values = {}
    for row in csv.DictReader(body):
        fid, value = STATE_NAMES.get(row["Name"].strip()), _num(row["Value"])
        if fid and value is not None and value > -99:
            values[fid] = value
    if len(values) < 45:
        raise SourceError(f"NOAA returned only {len(values)} states for {parameter} {year}")
    return {
        "values": values,
        "meta": {
            "publisher": "NOAA National Centers for Environmental Information, Climate at a Glance",
            "seriesId": f"statewide {parameter} {year} (12-month)",
            "apiUrl": api_url,
            "period": str(year),
            "sourceHeader": header,
            "retrieved": _now(),
        },
    }


# --------------------------------------------------------------------------- #
# Bureau of Labor Statistics
# --------------------------------------------------------------------------- #

def fetch_bls_qcew(cfg: dict) -> dict:
    """Quarterly Census of Employment and Wages, annual averages, all industries.

    cfg: year, field (e.g. avg_annual_pay, annual_avg_wkly_wage)
    """
    year, field = int(cfg["year"]), cfg["field"]
    api_url = f"https://data.bls.gov/cew/data/api/{year}/a/industry/10.csv"
    values = {}
    for row in csv.DictReader(io.StringIO(_get(api_url).text)):
        # agglvl 50 = statewide total, own_code 0 = all ownerships
        if row["agglvl_code"] != "50" or row["own_code"] != "0":
            continue
        fid, value = row["area_fips"][:2], _num(row[field])
        if fid in US_ABBR and value is not None:
            values[fid] = value
    return {
        "values": values,
        "meta": {
            "publisher": "U.S. Bureau of Labor Statistics, Quarterly Census of Employment and Wages",
            "seriesId": f"QCEW {year} annual, industry 10, {field}",
            "apiUrl": api_url,
            "period": str(year),
            "retrieved": _now(),
        },
    }


def fetch_bls_laus(cfg: dict) -> dict:
    """Local Area Unemployment Statistics: latest monthly statewide figure.

    cfg: measure ("03" unemployment rate), seasonal ("S" adjusted, default)
    The keyless BLS API allows 25 series per request, so this takes three calls.
    """
    measure = cfg.get("measure", "03")
    prefix = "LAS" if cfg.get("seasonal", "S") == "S" else "LAU"
    api_url = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
    series = {f"{prefix}ST{fips}00000000000{measure}": fips for fips in US_ABBR}
    ids = sorted(series)
    this_year = datetime.now(timezone.utc).year

    latest: dict[str, tuple[str, float]] = {}
    for i in range(0, len(ids), 25):
        resp = httpx.post(
            api_url,
            json={"seriesid": ids[i : i + 25], "startyear": str(this_year - 1), "endyear": str(this_year)},
            headers={"User-Agent": USER_AGENT},
            timeout=90.0,
        )
        resp.raise_for_status()
        body = resp.json()
        if body.get("status") != "REQUEST_SUCCEEDED":
            raise SourceError(f"BLS API: {body.get('message')}")
        for item in body["Results"]["series"]:
            points = [
                (f"{p['year']}-{p['period'][1:]}", _num(p["value"]))
                for p in item["data"]
                if p["period"].startswith("M") and p["period"] != "M13"
            ]
            points = [p for p in points if p[1] is not None]
            if points:
                latest[series[item["seriesID"]]] = max(points)

    if len(latest) < 45:
        raise SourceError(f"BLS returned only {len(latest)} states")
    # Use the newest month that every state has reported.
    month = min(period for period, _ in latest.values())
    if any(period != month for period, _ in latest.values()):
        raise SourceError("States report different latest months; re-run after the BLS release settles")
    return {
        "values": {fid: value for fid, (_, value) in latest.items()},
        "meta": {
            "publisher": "U.S. Bureau of Labor Statistics, Local Area Unemployment Statistics",
            "seriesId": f"{prefix}ST<fips>00000000000{measure}",
            "apiUrl": api_url,
            "period": month,
            "retrieved": _now(),
        },
    }


FETCHERS = {
    "worldbank": fetch_worldbank,
    "cdc": fetch_cdc,
    "census_popest": fetch_census_popest,
    "noaa": fetch_noaa,
    "bls_qcew": fetch_bls_qcew,
    "bls_laus": fetch_bls_laus,
}


def fetch(source_cfg: dict) -> dict:
    kind = source_cfg["type"]
    if kind not in FETCHERS:
        raise SourceError(f"Unknown source type {kind!r}; known: {', '.join(FETCHERS)}")
    return FETCHERS[kind](source_cfg)
