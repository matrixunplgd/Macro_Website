from datetime import date

import pytest

from app.collectors.eurostat import DATASETS, _period, parse_jsonstat


def _payload(time_codes, values, *, status=None):
    return {
        "class": "dataset",
        "id": ["geo", "time"],
        "size": [1, len(time_codes)],
        "dimension": {
            "geo": {"category": {"index": {"EA20": 0}}},
            "time": {"category": {"index": {code: i for i, code in enumerate(time_codes)}}},
        },
        "value": values,
        "status": status or {},
        "updated": "2026-12-26T23:00:00+01:00",
    }


def test_parse_jsonstat_monthly_and_preserve_flags():
    parsed = parse_jsonstat(_payload(["2026-01", "2026-02"], [2.1, 2.2], status={"1": "e"}),
                            "prc_hicp_minr")
    assert parsed.dataset == "prc_hicp_minr"
    assert parsed.updated == "2026-12-26T23:00:00+01:00"
    assert [(row.period, row.value, row.flag) for row in parsed.observations] == [
        (date(2026, 1, 1), 2.1, None),
        (date(2026, 2, 1), 2.2, "e"),
    ]


def test_parse_jsonstat_quarterly_and_sparse_values():
    parsed = parse_jsonstat(_payload(["2025-Q4", "2026-Q1"], {"1": "0.4"}), "namq_10_gdp")
    assert [(row.period, row.value) for row in parsed.observations] == [(date(2026, 1, 1), 0.4)]


def test_period_rejects_unknown_labels():
    with pytest.raises(ValueError):
        _period("not-a-period")


def test_jsonstat_rejects_bad_dimension_metadata():
    payload = _payload(["2026-01"], [2.0])
    payload["size"] = [1, 2]
    with pytest.raises(ValueError, match="Dimension size mismatch"):
        parse_jsonstat(payload, "prc_hicp_minr")


def test_dataset_specs_are_explicit_and_not_auto_approved():
    assert set(DATASETS) == {"hicp_yoy", "unemployment", "gdp_qoq"}
    from app.catalog import SOURCES
    assert SOURCES["eurostat"][2] is False
