from datetime import date

import pytest

from app.collectors.boc_policy import parse_policy_rate


def test_parse_bank_of_canada_policy_rate_history():
    payload = {"observations": [
        {"d": "2026-01-28", "V122530": {"v": "2.25"}},
        {"d": "2026-02-25", "V122530": {"v": "2.50"}},
        {"d": "2026-03-25", "V122530": {"v": "NA"}},
    ]}
    assert parse_policy_rate(payload) == [
        ("policy_rate", "CAD", date(2026, 1, 28), 2.25),
        ("policy_rate", "CAD", date(2026, 2, 25), 2.50),
    ]


def test_parse_bank_of_canada_policy_rate_rejects_empty_or_malformed():
    with pytest.raises(ValueError, match="no usable"):
        parse_policy_rate({"observations": [{"d": "2026-01-01", "V122530": {"v": "NA"}}]})
    with pytest.raises(ValueError, match="no observations"):
        parse_policy_rate({})
