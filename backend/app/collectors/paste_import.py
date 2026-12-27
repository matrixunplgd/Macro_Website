"""Indicator table copied by hand from a Trading Economics country page.

PRIVATE USE: their licence is personal. Do not show this data on a public site
without written permission. Nothing here fetches their website.
"""
import re
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..catalog import INDICATORS
from ..models import Series
from . import save_observation, save_series

SOURCE = "te_private"
SLUGS = {"EUR": "euro-area", "GBP": "united-kingdom", "AUD": "australia", "NZD": "new-zealand",
         "USD": "united-states", "CAD": "canada", "CHF": "switzerland", "JPY": "japan"}
NUM = r"(-?[\d,]+(?:\.\d+)?)"
# name, last, previous, highest, lowest, unit (may be empty), Mon/YY
ROW = re.compile(rf"^\s*(.+?)\s+{NUM}\s+{NUM}\s+{NUM}\s+{NUM}\s*(.*?)\s*([A-Z][a-z]{{2}})/(\d\d)\s*$")
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
OBSERVATIONS = {
    "Inflation Rate": "cpi_yoy", "Inflation Rate MoM": "cpi_mom",
    "Unemployment Rate": "unemployment", "Non Farm Payrolls": "jobs_change",
    "Employment Change": "jobs_change", "GDP Growth Rate": "gdp_qoq",
    "GDP Annual Growth Rate": "gdp_yoy", "Business Confidence": "business_confidence",
    "Manufacturing PMI": "manufacturing_pmi", "Services PMI": "services_pmi",
    "Consumer Confidence": "consumer_confidence", "Retail Sales MoM": "retail_sales_mom",
    "Balance of Trade": "trade_balance", "Current Account": "current_account",
    "Current Account to GDP": "current_account_gdp",
    "Government Debt to GDP": "government_debt_gdp", "Government Budget": "government_budget",
}
THOUSANDS = {"thousand": 1.0, "person": 0.001, "persons": 0.001, "jobs": 0.001}


def months_before(day: date, months: int) -> date:
    index = day.year * 12 + day.month - 1 - months
    return date(index // 12, index % 12 + 1, 1)


def parse(currency: str, text: str) -> list[dict]:
    """Rows the site knows how to use. Raises ValueError with a readable message."""
    if currency not in SLUGS:
        raise ValueError("Unknown currency")
    other = [c for c, slug in SLUGS.items() if c != currency and re.search(rf"\]\(https://tradingeconomics\.com/{slug}/", text)]
    if other:
        raise ValueError(f"This text comes from the {SLUGS[other[0]]} page, not {SLUGS[currency]}.")
    rows = []
    for line in text.splitlines():
        # Trading Economics tables may arrive as tabs, plain text, or Markdown pipes.
        line = line.strip().strip("|").replace("|", "\t").replace("**", "")
        line = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", line)
        match = ROW.match(line)
        if not match or match[7] not in MONTHS:
            continue
        name, unit = match[1].strip(), match[6].lower()
        value, previous = (float(match[i].replace(",", "")) for i in (2, 3))
        period = date(2000 + int(match[8]), MONTHS.index(match[7]) + 1, 1)
        if name in OBSERVATIONS:
            code = OBSERVATIONS[name]
            if code == "jobs_change":
                if unit not in THOUSANDS:
                    continue  # a percentage change is not a number of jobs
                value, previous = value * THOUSANDS[unit], previous * THOUSANDS[unit]
            # New Zealand publishes prices and labour data by quarter, not by month.
            frequency = INDICATORS[code][2]\n            step = 12 if frequency == "annual" else 3 if currency == "NZD" or frequency == "quarterly" else 1
            rows.append({"label": name, "code": code, "value": value, "previous": previous,
                         "period": period, "previous_period": months_before(period, step)})
        elif name == "Interest Rate":
            rows.append({"label": name, "code": "policy_rate", "value": value, "previous": previous,
                         "period": period, "previous_period": None})
        elif name == "Stock Market" and currency == "USD":
            rows.append({"label": name, "code": "equity", "value": value, "previous": previous,
                         "period": period, "previous_period": None})
    if not rows:
        raise ValueError("No indicator line was recognised. Copy the whole table, including the Last and Previous columns.")
    return rows


def has_demo(db: Session) -> bool:
    return db.scalar(select(Series.id).where(Series.source == "demo").limit(1)) is not None


def save(db: Session, currency: str, rows: list[dict], today: date) -> int:
    if has_demo(db):
        raise ValueError("This database holds fictional demo data. Start from an empty database before pasting real figures.")
    for r in rows:
        if r["code"] in ("policy_rate", "equity"):
            # A rate or a price is a level observed today; the date of "previous" is unknown.
            key = currency if r["code"] == "policy_rate" else "GLOBAL"
            save_series(db, [(r["code"], key, today, r["value"])], SOURCE)
            continue
        for period, value in ((r["previous_period"], r["previous"]), (r["period"], r["value"])):
            # A pasted country table gives reference periods, not exact release dates.
            # Record the capture date as publication/availability; never fabricate a release date.
            save_observation(db, currency, r["code"], period, today, value, SOURCE)
    db.commit()
    return len(rows)
