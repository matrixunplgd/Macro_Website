"""CFTC Commitments of Traders: Legacy, futures and options combined, non-commercial.

Public data, no API key. https://publicreporting.cftc.gov (dataset jun7-fc8e)

No look-ahead: a report measures Tuesday positions but is published later. A figure
is only usable from `available_date`: the day we first saw it for a recent report,
or report date + 6 days (estimated) for history loaded after the fact. Delays
longer than that (government shutdown, incident) are NOT reconstructed.
"""
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import CotReport

URL = "https://publicreporting.cftc.gov/resource/jun7-fc8e.json"
# currency: (CFTC contract market code, words the market name must contain)
CONTRACTS = {
    "EUR": ("099741", "EURO FX"), "GBP": ("096742", "BRITISH POUND"), "JPY": ("097741", "JAPANESE YEN"),
    "CHF": ("092741", "SWISS FRANC"), "CAD": ("090741", "CANADIAN DOLLAR"),
    "AUD": ("232741", "AUSTRALIAN DOLLAR"), "NZD": ("112741", "NZ DOLLAR|NEW ZEALAND DOLLAR"),
    "USD": ("098662", "USD INDEX|DOLLAR INDEX"),  # ICE index future, not a currency future
}
HISTORY_DAYS = 3 * 366 + 14
RECENT_DAYS = 10
ESTIMATED_LAG = 6


def params(today: date) -> dict:
    codes = ",".join(f"'{code}'" for code, _ in CONTRACTS.values())
    since = (today - timedelta(days=HISTORY_DAYS)).isoformat()
    return {"$where": f"cftc_contract_market_code in({codes}) AND report_date_as_yyyy_mm_dd >= '{since}T00:00:00.000'",
            "$order": "report_date_as_yyyy_mm_dd", "$limit": "5000"}


def parse(payload: list[dict]) -> list[dict]:
    """Rows sorted by date. Any doubtful row rejects the whole download."""
    by_code = {code: (currency, names) for currency, (code, names) in CONTRACTS.items()}
    rows, seen = [], set()
    for item in payload:
        code = item.get("cftc_contract_market_code")
        if code not in by_code:
            continue
        currency, names = by_code[code]
        market = item.get("market_and_exchange_names", "").upper()
        if not any(name in market for name in names.split("|")):
            raise ValueError(f"CFTC code {code} is '{market}', not the {currency} contract")
        day = date.fromisoformat(item["report_date_as_yyyy_mm_dd"][:10])
        long, short, oi = (int(float(item[k])) for k in
                           ("noncomm_positions_long_all", "noncomm_positions_short_all", "open_interest_all"))
        if oi <= 0 or not (0 <= long <= oi and 0 <= short <= oi):
            raise ValueError(f"CFTC {currency} {day}: inconsistent figures")
        if (currency, day) in seen:
            raise ValueError(f"CFTC {currency} {day}: duplicate row")
        seen.add((currency, day))
        rows.append({"currency": currency, "report_date": day, "long": long, "short": short, "open_interest": oi})
    missing = set(CONTRACTS) - {r["currency"] for r in rows}
    if missing:
        raise ValueError(f"CFTC data is missing contracts: {', '.join(sorted(missing))}")
    return sorted(rows, key=lambda r: (r["report_date"], r["currency"]))


def latest_revisions(db: Session, currency: str | None = None,
                     as_of: date | None = None) -> dict[tuple, CotReport]:
    """Latest known revision per report, optionally reconstructed as-of a date.

    A correction must not erase the previously published value from historical
    views or backtests before the correction became available.
    """
    query = select(CotReport).order_by(CotReport.revision, CotReport.available_date, CotReport.id)
    if currency:
        query = query.where(CotReport.currency == currency)
    out = {}
    for row in db.scalars(query):
        if as_of is not None and row.available_date > as_of:
            continue
        out[(row.currency, row.report_date)] = row
    return out


def save(db: Session, rows: list[dict], today: date) -> int:
    """New reports are added; a corrected figure becomes a new revision. Nothing is overwritten."""
    from . import save_series  # here to avoid a circular import

    known = latest_revisions(db)
    newest = {r["currency"]: r["report_date"] for r in rows}
    added, points = 0, []
    for r in rows:
        key = (r["currency"], r["report_date"])
        old = known.get(key)
        if old and (old.long, old.short, old.open_interest) == (r["long"], r["short"], r["open_interest"]):
            continue
        recent = (today - r["report_date"]).days <= RECENT_DAYS
        observed = old is not None or recent
        available = today if observed else r["report_date"] + timedelta(days=ESTIMATED_LAG)
        db.add(CotReport(**r, available_date=available, date_estimated=not observed,
                         revision=old.revision + 1 if old else 0))
        added += 1
        # A late correction of an old week must not look like the current position.
        if old is None or r["report_date"] == newest[r["currency"]]:
            points.append(("cot_net", r["currency"], available, r["long"] - r["short"]))
    # Two reports may become available the same day: the later report wins.
    save_series(db, points, "cftc")
    db.flush()
    return added


def summary(db: Session, today: date) -> list[dict]:
    """Latest position per currency, using only what was available by `today`."""
    history: dict[str, list[CotReport]] = {}
    for (currency, _), row in sorted(latest_revisions(db, as_of=today).items()):
        history.setdefault(currency, []).append(row)
    out = []
    for currency, reports in history.items():
        now = reports[-1]
        before = reports[-2] if len(reports) > 1 else None
        nets = [r.long - r.short for r in reports[-156:]]
        net = nets[-1]
        out.append({
            "currency": currency, "report_date": now.report_date, "available_date": now.available_date,
            "instrument": "ICE US Dollar Index futures (proxy)" if currency == "USD" else "Currency futures",
            "is_proxy": currency == "USD",
            "date_estimated": now.date_estimated, "long": now.long, "short": now.short, "net": net,
            "weekly_change": net - (before.long - before.short)
            if before and (now.report_date - before.report_date).days <= 10 else None,
            "open_interest": now.open_interest, "net_pct_oi": round(net / now.open_interest * 100, 1),
            "percentile": round(sum(n <= net for n in nets) / len(nets) * 100) if len(nets) >= 26 else None,
            "weeks": len(nets), "stale": (today - now.report_date).days > 14,
        })
    return out
