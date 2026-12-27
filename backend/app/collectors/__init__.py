"""Connectors for official sources.

Each `parse_*` function is pure (testable offline); each `fetch_*` downloads and
parses. A connector runs only if it is listed in COLLECTORS. Its data is stored
but stays hidden until the source's licence is approved.
"""
import csv
import io
import logging
import xml.etree.ElementTree as ET
from datetime import date, datetime

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..catalog import CURRENCIES, PAIRS
from ..models import Observation, Series, Source, utcnow
from . import cftc_cot
from .bis_policy import parse_bis_policy_csv

log = logging.getLogger("fxmi.collect")


def save_series(db: Session, rows: list[tuple[str, str, date, float]], source: str) -> int:
    """rows: (kind, key, day, value). Idempotent."""
    if not rows:
        return 0
    days = [r[2] for r in rows]
    existing = {(s.kind, s.key, s.day): s for s in db.scalars(select(Series).where(
        Series.source == source, Series.day >= min(days), Series.day <= max(days)))}
    added = 0
    for kind, key, day, value in rows:
        found = existing.get((kind, key, day))
        if found is None:
            existing[(kind, key, day)] = found = Series(kind=kind, key=key, day=day, value=value, source=source)
            db.add(found)
            added += 1
        else:
            found.value = value
    return added


def save_observation(db: Session, currency: str, indicator: str, period: date, published: date,
                     value: float, source: str, consensus: float | None = None) -> bool:
    """A changed value for a known period becomes a new revision."""
    last = db.scalar(select(Observation).where(
        Observation.currency == currency, Observation.indicator == indicator,
        Observation.period == period, Observation.source == source,
    ).order_by(Observation.revision.desc()).limit(1))
    if last and abs(last.value - value) < 1e-9:
        return False
    db.add(Observation(currency=currency, indicator=indicator, period=period, published=published, value=value,
                       consensus=consensus, source=source, revision=last.revision + 1 if last else 0))
    db.flush()
    return True


def get(url: str, **kwargs) -> httpx.Response:
    headers = {"User-Agent": "FXMacroIntelligence/1.0"}
    headers.update(kwargs.pop("headers", {}))
    response = httpx.get(url, timeout=30, follow_redirects=True, headers=headers, **kwargs)
    response.raise_for_status()
    return response


# --- BIS central-bank policy rates: all eight FX currencies -------------------
def fetch_bis_policy(db: Session) -> int:
    # Request the eight daily country/euro-area series explicitly. A wildcard
    # key (".") was normalised away by HTTP clients and returned HTTP 503.
    # Explicit SDMX keys also avoid downloading unrelated economies.
    url = "https://stats.bis.org/api/v1/data/WS_CBPOL/D.US+XM+JP+GB+CH+CA+AU+NZ"
    response = get(url, params={"startPeriod": "2020-01-01", "format": "csvfile"})
    return save_series(db, parse_bis_policy_csv(response.text), "bis_policy")


# --- ECB euro reference rates -> all 28 crosses (derived values) ---------------
def parse_ecb(xml: str) -> list[tuple]:
    rows = []
    for cube in ET.fromstring(xml).iter():
        if "time" not in cube.attrib:
            continue
        day = date.fromisoformat(cube.attrib["time"])
        per_eur = {c.attrib["currency"]: float(c.attrib["rate"]) for c in cube if c.attrib.get("currency") in CURRENCIES}
        per_eur["EUR"] = 1.0
        for pair in PAIRS:
            if pair[:3] in per_eur and pair[3:] in per_eur:
                rows.append(("fx", pair, day, round(per_eur[pair[3:]] / per_eur[pair[:3]], 6)))
    return rows


def fetch_ecb(db: Session) -> int:
    url = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist-90d.xml"
    return save_series(db, parse_ecb(get(url).text), "ecb")


# --- Bank of Canada benchmark yields --------------------------------------------
def parse_boc(payload: dict) -> list[tuple]:
    names = {"BD.CDN.2YR.DQ.YLD": "yield_2y", "BD.CDN.10YR.DQ.YLD": "yield_10y"}
    return [(kind, "CAD", date.fromisoformat(o["d"]), float(o[name]["v"]))
            for o in payload["observations"] for name, kind in names.items() if o.get(name, {}).get("v")]


def fetch_boc(db: Session) -> int:
    from .boc_policy import parse_policy_rate

    url = "https://www.bankofcanada.ca/valet/observations/group/bond_yields_benchmark/json"
    added = save_series(db, parse_boc(get(url, params={"recent": 260}).json()), "boc")
    policy_url = "https://www.bankofcanada.ca/valet/observations/V39079/json"
    policy = get(policy_url, params={"recent": 5000}).json()
    return added + save_series(db, parse_policy_rate(policy), "boc")


# --- US Treasury par yield curve ------------------------------------------------
def parse_treasury(text: str) -> list[tuple]:
    rows = []
    for line in csv.DictReader(io.StringIO(text)):
        day = datetime.strptime(line["Date"], "%m/%d/%Y").date()
        rows += [(kind, "USD", day, float(line[col])) for col, kind in (("2 Yr", "yield_2y"), ("10 Yr", "yield_10y")) if line.get(col)]
    return rows


def fetch_treasury(db: Session) -> int:
    added = 0
    for year in (utcnow().year - 1, utcnow().year):
        url = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
               f"daily-treasury-rates.csv/{year}/all?type=daily_treasury_yield_curve&field_tdr_date_value={year}&_format=csv")
        added += save_series(db, parse_treasury(get(url).text), "ustreasury")
    return added


# --- Ministry of Finance Japan --------------------------------------------------
def parse_mof(text: str) -> list[tuple]:
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("Date,"))
    rows = []
    for line in csv.DictReader(lines[start:]):
        try:
            day = datetime.strptime(line["Date"], "%Y/%m/%d").date()
        except (ValueError, TypeError):
            continue
        for col, kind in (("2Y", "yield_2y"), ("10Y", "yield_10y")):
            if line.get(col) not in (None, "", "-"):
                rows.append((kind, "JPY", day, float(line[col])))
    return rows


def fetch_mof(db: Session) -> int:
    url = "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/jgbcme.csv"
    return save_series(db, parse_mof(get(url).text), "mof_japan")


# --- BLS: US CPI, unemployment, payrolls ----------------------------------------
BLS_SERIES = {"CUUR0000SA0": "cpi", "LNS14000000": "unemployment", "CES0000000001": "payrolls"}


def parse_bls(payload: dict) -> dict[str, dict[date, float]]:
    out: dict[str, dict[date, float]] = {}
    for series in payload["Results"]["series"]:
        values = {}
        for item in series["data"]:
            if item["period"].startswith("M") and item["period"] != "M13":
                try:
                    values[date(int(item["year"]), int(item["period"][1:]), 1)] = float(item["value"])
                except ValueError:
                    pass
        out[BLS_SERIES[series["seriesID"]]] = values
    return out


def fetch_bls(db: Session) -> int:
    """Disabled: BLS series API data do not contain observation-level release dates.

    The former implementation assigned estimated dates (around the 10th of the
    following month), which can precede the actual release and create look-ahead
    bias in a 2–5 day trading model. Keep the parser for offline use; do not
    persist these observations until exact official release timestamps are joined.
    """
    raise RuntimeError("BLS ingestion is disabled until exact release timestamps are available")


def approx_release(month: date, today: date) -> date:
    """Legacy estimate only; never use this date for production ingestion/backtests."""
    following = date(month.year + month.month // 12, month.month % 12 + 1, 10)
    return min(following, today)


# --- CFTC Commitments of Traders -------------------------------------------------
def fetch_cftc(db: Session) -> int:
    today = utcnow().date()
    return cftc_cot.save(db, cftc_cot.parse(get(cftc_cot.URL, params=cftc_cot.params(today)).json()), today)


# BLS is intentionally excluded: its public series response does not provide
# exact per-observation release timestamps. Re-enable only after a validated
# release-calendar join is implemented and covered by point-in-time tests.
COLLECTORS = {"bis_policy": fetch_bis_policy, "cftc": fetch_cftc, "ecb": fetch_ecb, "boc": fetch_boc, "ustreasury": fetch_treasury, "mof_japan": fetch_mof}


def collect_all(db: Session) -> None:
    """One failing source never stops the others; its last good data stays."""
    if db.scalar(select(Series.id).where(Series.source == "demo").limit(1)):
        log.warning("Demo database: collection skipped so real and fictional data never mix.")
        return
    for key, fetch in COLLECTORS.items():
        source = db.get(Source, key)
        try:
            count = fetch(db)
            source.last_success, source.last_error = utcnow(), None
            db.commit()
            log.info("%s: %s new rows", key, count)
        except Exception as exc:
            db.rollback()
            source = db.get(Source, key)
            source.last_error = f"{type(exc).__name__}: {exc}"[:500]
            db.commit()
            log.warning("%s failed: %s", key, exc)
