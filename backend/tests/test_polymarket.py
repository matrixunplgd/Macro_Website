from datetime import date

from app.collectors.polymarket import parse_events, _bucket, _array


def test_parse_multiclass_rate_market():
    events = [{
        "title": "Fed Decision in January?",
        "endDate": "2027-01-28T19:00:00Z",
        "markets": [{
            "question": "Fed decision",
            "outcomes": '["25 bps increase", "No change", "25 bps decrease"]',
            "outcomePrices": '["0.10", "0.70", "0.20"]',
            "liquidityNum": 5000,
        }],
    }]
    result = parse_events(events, today=date(2026, 12, 27))
    assert result["USD"]["hike_prob"] == 0.1
    assert result["USD"]["hold_prob"] == 0.7
    assert result["USD"]["cut_prob"] == 0.2


def test_parse_yes_no_threshold_market():
    events = [{
        "title": "Bank of England rate decision",
        "endDate": "2027-02-04T12:00:00Z",
        "markets": [{
            "question": "Will the BoE raise rates by 25 bps?",
            "outcomes": '["Yes", "No"]',
            "outcomePrices": '["0.35", "0.65"]',
        }],
    }]
    result = parse_events(events, today=date(2026, 12, 27))
    assert result["GBP"]["hike_prob"] == 0.35
    assert result["GBP"]["hold_prob"] is None


def test_unknown_and_ambiguous_events_are_ignored():
    assert parse_events([{"title": "Bank earnings", "markets": []}], today=date(2026, 12, 27)) == {}


def test_bucket_does_not_guess_unknown_outcomes():
    assert _bucket("25 bps cut") == "cut"
    assert _bucket("25 bps hike") == "hike"
    assert _bucket("Something else") is None
    assert _array("not json") == []


def test_binary_threshold_probabilities_are_not_added_together():
    events = [{
        "title": "Fed Decision in March",
        "endDate": "2027-03-17T18:00:00Z",
        "markets": [
            {"question": "Will the Fed hike by 25 bps?", "outcomes": '["Yes", "No"]',
             "outcomePrices": '["0.40", "0.60"]', "liquidityNum": 100},
            {"question": "Will the Fed hike by 50 bps?", "outcomes": '["Yes", "No"]',
             "outcomePrices": '["0.20", "0.80"]', "liquidityNum": 500},
        ],
    }]
    result = parse_events(events, today=date(2026, 12, 27))
    assert result["USD"]["hike_prob"] == 0.20
