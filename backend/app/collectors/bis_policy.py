"""BIS central-bank policy rates for the eight FX currencies.

BIS WS_CBPOL daily series: USD, EUR area, JPY, GBP, CHF, CAD, AUD, NZD.
The observation date is the effective/reference date, not an announcement timestamp.
BIS attribution is required; see https://data.bis.org/help/legal.
"""
import csv
import io
from datetime import date

BIS_AREAS = {
    "US": "USD",
    "XM": "EUR",
    "JP": "JPY",
    "GB": "GBP",
    "CH": "CHF",
    "CA": "CAD",
    "AU": "AUD",
    "NZ": "NZD",
}


def parse_bis_policy_csv(payload: str) -> list[tuple[str, str, date, float]]:
    reader = csv.DictReader(io.StringIO(payload.lstrip("\ufeff")))
    if not reader.fieldnames:
        raise ValueError("BIS response has no CSV header")
    fields = {name.upper(): name for name in reader.fieldnames}
    required = {"REF_AREA", "TIME_PERIOD", "OBS_VALUE"}
    if not required.issubset(fields):
        raise ValueError(f"BIS policy CSV missing columns: {sorted(required - set(fields))}")
    rows = []
    for item in reader:
        area = (item.get(fields["REF_AREA"]) or "").upper()
        currency = BIS_AREAS.get(area)
        raw_value = item.get(fields["OBS_VALUE"])
        raw_day = item.get(fields["TIME_PERIOD"])
        if not currency or not raw_value or raw_value in {".", "NA", "nan"} or not raw_day:
            continue
        try:
            day = date.fromisoformat(raw_day[:10])
            value = float(raw_value)
        except (ValueError, TypeError):
            continue
        rows.append(("policy_rate", currency, day, value))
    if not rows:
        raise ValueError("BIS policy CSV contained no usable observations for the eight currencies")
    return rows
