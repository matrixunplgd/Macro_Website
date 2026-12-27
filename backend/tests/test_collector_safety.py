import pytest

from app.collectors import COLLECTORS, fetch_bls


def test_bls_is_not_scheduled_without_exact_release_dates():
    assert "bls" not in COLLECTORS


def test_bls_ingestion_fails_closed_instead_of_guessing_release_dates():
    with pytest.raises(RuntimeError, match="exact release timestamps"):
        fetch_bls(None)


def test_polymarket_is_disabled_pending_written_data_permission():
    from app.catalog import SOURCES
    from app.collectors.polymarket import fetch
    assert "polymarket" not in COLLECTORS
    assert SOURCES["polymarket"][2] is False
    with pytest.raises(RuntimeError, match="written data-use permission"):
        fetch(None)
