"""Bank of Canada policy-rate history via the official Valet API.

The series is collected under the existing BoC source key. It remains hidden
from scoring/public display until the source's terms have been reviewed.
"""
from datetime import date

SERIES_ID = "V39079"  # Target for the overnight rate; official BoC policy target.


def parse_policy_rate(payload: dict) -> list[tuple[str, str, date, float]]:
    observations = payload.get("observations")
    if not isinstance(observations, list):
        raise ValueError("Bank of Canada response has no observations list")
    rows = []
    for item in observations:
        raw = item.get(SERIES_ID, {}).get("v")
        if raw in (None, "", "NA"):
            continue
        rows.append(("policy_rate", "CAD", date.fromisoformat(item["d"]), float(raw)))
    if not rows:
        raise ValueError("Bank of Canada policy-rate response contained no usable observations")
    return rows
