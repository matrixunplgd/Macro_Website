"""Static reference data: currencies, pairs, indicators, central banks, sources.

No market value lives here. Inflation targets are editable parameters and must
be checked against each central bank before going live.
"""
from itertools import combinations

# Market quoting priority: the first currency of a pair is the base.
CURRENCIES = {
    "EUR": {"name": "Euro", "bank": "European Central Bank", "inflation_target": 2.0, "beta": 0.0},
    "GBP": {"name": "British Pound", "bank": "Bank of England", "inflation_target": 2.0, "beta": 0.25},
    "AUD": {"name": "Australian Dollar", "bank": "Reserve Bank of Australia", "inflation_target": 2.5, "beta": 1.0},
    "NZD": {"name": "New Zealand Dollar", "bank": "Reserve Bank of New Zealand", "inflation_target": 2.0, "beta": 1.0},
    "USD": {"name": "US Dollar", "bank": "Federal Reserve", "inflation_target": 2.0, "beta": -0.5},
    "CAD": {"name": "Canadian Dollar", "bank": "Bank of Canada", "inflation_target": 2.0, "beta": 0.5},
    "CHF": {"name": "Swiss Franc", "bank": "Swiss National Bank", "inflation_target": 1.0, "beta": -1.0},
    "JPY": {"name": "Japanese Yen", "bank": "Bank of Japan", "inflation_target": 2.0, "beta": -1.0},
}

PAIRS = [base + quote for base, quote in combinations(CURRENCIES, 2)]

# code: (label, unit, frequency, direction)  direction: +1 higher supports the currency
INDICATORS = {
    "cpi_yoy": ("CPI inflation (YoY)", "%", "monthly", 1),
    "unemployment": ("Unemployment rate", "%", "monthly", -1),
    "jobs_change": ("Jobs added / payrolls", "thousand", "monthly", 1),
    "gdp_qoq": ("GDP growth (QoQ)", "%", "quarterly", 1),
    "gdp_yoy": ("GDP growth (YoY)", "%", "quarterly", 1),
    # Display-only context from country tables; these do not enter the macro score.
    "cpi_mom": ("CPI inflation (MoM)", "%", "monthly", 1),
    "business_confidence": ("Business confidence", "points", "monthly", 1),
    "manufacturing_pmi": ("Manufacturing PMI", "points", "monthly", 1),
    "services_pmi": ("Services PMI", "points", "monthly", 1),
    "consumer_confidence": ("Consumer confidence", "points", "monthly", 1),
    "retail_sales_mom": ("Retail sales (MoM)", "%", "monthly", 1),
    "trade_balance": ("Balance of trade", "EUR million", "monthly", 1),
    "current_account": ("Current account", "EUR billion", "monthly", 1),
    "current_account_gdp": ("Current account / GDP", "% of GDP", "annual", 1),
    "government_debt_gdp": ("Government debt / GDP", "% of GDP", "annual", -1),
    "government_budget": ("Government budget balance", "% of GDP", "annual", 1),
}

# Only these four series contribute to the macro score. Additional indicators are
# displayed as context until a separate calibration is validated.
MACRO_SCORE_INDICATORS = ("cpi_yoy", "unemployment", "jobs_change", "gdp_yoy")

# key: (name, terms url, redistribution_allowed by default)
# A source stays hidden until its licence sheet is approved (see cli.py).
SOURCES = {
    "demo": ("Synthetic demo data (fictional)", "", True),
    "manual": ("Manual import (admin is responsible for rights)", "", False),
    "te_private": ("Trading Economics, pasted by hand (private use only)", "https://tradingeconomics.com/terms.aspx", False),
    "bis_policy": ("Bank for International Settlements — Central bank policy rates", "https://data.bis.org/help/legal", True),
    "cftc": ("CFTC Commitments of Traders", "https://www.cftc.gov/WebPolicy/index.htm", True),
    "ecb": ("European Central Bank", "https://www.ecb.europa.eu/stats/ecb_statistics/governance_and_quality_framework/html/usage_policy.en.html", True),
    "boc": ("Bank of Canada Valet", "https://www.bankofcanada.ca/terms/", True),
    "ustreasury": ("US Department of the Treasury — CC0 public yield data", "https://catalog.data.gov/dataset/interest-rate-statistics-daily-treasury-yield-curve-rates", True),
    "bls": ("US Bureau of Labor Statistics", "https://www.bls.gov/developers/termsOfService.htm", False),
    "mof_japan": ("Ministry of Finance Japan", "https://www.mof.go.jp/english/", False),
    "eurostat": ("Eurostat statistical database (snapshot only; not point-in-time)", "https://ec.europa.eu/eurostat/en/web/user-guides/data-browser/api-data-access/api-introduction", False),
    "polymarket": ("Polymarket public prediction-market API (market-implied crowd odds)", "https://docs.polymarket.com/market-data/overview", False),
}

# How a figure reached the site. "Automatic" means fetched by a connector, not audited.
ENTRY_METHODS = {"demo": "Fictional", "manual": "Manual entry, not verified", "te_private": "Pasted by hand, not verified"}


def entry_method(source: str) -> str:
    return ENTRY_METHODS.get(source, "Automatic collection")


STRENGTH_CLASSES = [(80, "Very Strong"), (60, "Strong"), (40, "Neutral"), (20, "Weak"), (0, "Very Weak")]


def classify(score: float | None) -> str | None:
    if score is None:
        return None
    return next(label for floor, label in STRENGTH_CLASSES if score >= floor)
