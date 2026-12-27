import pytest

from app.collectors import COLLECTORS, fetch_bls


def test_bls_is_not_scheduled_without_exact_release_dates():
    assert "bls" not in COLLECTORS


def test_bls_ingestion_fails_closed_instead_of_guessing_release_dates():
    with pytest.raises(RuntimeError, match="exact release timestamps"):
        fetch_bls(None)


def test_polymarket_is_collected_separately_and_not_auto_approved():
    from app.catalog import SOURCES
    assert "polymarket" in COLLECTORS
    assert SOURCES["polymarket"][2] is False
