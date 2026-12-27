from datetime import date

import pytest

from app.collectors.bis_policy import parse_bis_policy_csv


def test_bis_policy_parser_maps_all_eight_fx_currencies():
    payload = """FREQ,REF_AREA,TIME_PERIOD,OBS_VALUE
D,US,2026-12-21,3.75
D,XM,2026-12-21,2.00
D,JP,2026-12-21,0.75
D,GB,2026-12-21,4.00
D,CH,2026-12-21,0.00
D,CA,2026-12-21,2.25
D,AU,2026-12-21,3.60
D,NZ,2026-12-21,2.50
D,BR,2026-12-21,15.00
"""
    rows = parse_bis_policy_csv(payload)
    assert len(rows) == 8
    assert {row[1] for row in rows} == {"USD", "EUR", "JPY", "GBP", "CHF", "CAD", "AUD", "NZD"}
    assert all(row[0] == "policy_rate" and row[2] == date(2026, 12, 21) for row in rows)
    assert ("policy_rate", "USD", date(2026, 12, 21), 3.75) in rows


def test_bis_policy_parser_skips_missing_values_and_rejects_bad_schema():
    with pytest.raises(ValueError, match="missing columns"):
        parse_bis_policy_csv("COUNTRY,DATE,RATE\nUS,2026-12-21,3.75\n")
    with pytest.raises(ValueError, match="no usable"):
        parse_bis_policy_csv("REF_AREA,TIME_PERIOD,OBS_VALUE\nUS,2026-12-21,NA\n")


def test_bis_policy_collector_is_scheduled_and_attributed():
    from app.catalog import SOURCES
    from app.collectors import COLLECTORS

    assert "bis_policy" in COLLECTORS
    assert SOURCES["bis_policy"][1] == "https://data.bis.org/help/legal"
    assert SOURCES["bis_policy"][2] is True



def test_bis_policy_collector_persists_idempotently(monkeypatch):
    from sqlalchemy import select

    from app import collectors
    from app.db import SessionLocal
    from app.models import Series

    payload = """FREQ,REF_AREA,TIME_PERIOD,OBS_VALUE
D,US,2026-12-21,3.75
D,XM,2026-12-21,2.00
D,JP,2026-12-21,0.75
D,GB,2026-12-21,4.00
D,CH,2026-12-21,0.00
D,CA,2026-12-21,2.25
D,AU,2026-12-21,3.60
D,NZ,2026-12-21,2.50
"""

    class Response:
        text = payload

    def fake_get(url, **kwargs):
        assert url == "https://stats.bis.org/api/v1/data/WS_CBPOL/D.US+XM+JP+GB+CH+CA+AU+NZ"
        assert kwargs["params"] == {"startPeriod": "2020-01-01", "format": "csvfile"}
        return Response()

    monkeypatch.setattr(collectors, "get", fake_get)
    with SessionLocal() as db:
        assert collectors.fetch_bis_policy(db) == 8
        db.commit()
        assert collectors.fetch_bis_policy(db) == 0
        db.commit()
        rows = list(db.scalars(select(Series).where(Series.source == "bis_policy")))
        assert len(rows) == 8
