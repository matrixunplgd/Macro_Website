"""Read-only Polymarket macro-rate pricing collector.

Prediction-market prices are crowd probabilities, not OIS forwards or forecasts.
They are stored separately from policy_rate/expected_rate and never enter scoring.
"""
import json
import logging
from datetime import date, datetime, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Series, utcnow

log = logging.getLogger("fxmi.collect.polymarket")
URL = "https://gamma-api.polymarket.com/events"
BANKS = {
    "USD": ("fed", "federal reserve", "fomc"),
    "EUR": ("ecb", "european central bank"),
    "GBP": ("boe", "bank of england"),
    "JPY": ("boj", "bank of japan"),
    "CHF": ("snb", "swiss national bank"),
    "CAD": ("boc", "bank of canada"),
    "AUD": ("rba", "reserve bank of australia"),
    "NZD": ("rbnz", "reserve bank of new zealand"),
}


def _array(value):
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, list) else []
        except (ValueError, TypeError):
            return []
    return []


def _currency(text: str):
    value = text.lower()
    hits = [currency for currency, names in BANKS.items() if any(name in value for name in names)]
    return hits[0] if len(hits) == 1 else None


def _bucket(label: str):
    text = label.lower().replace("basis points", "bps").replace("basis point", "bps")
    if any(word in text for word in ("hike", "increase", "raise", "higher", "tighten")) or "+" in text:
        return "hike"
    if any(word in text for word in ("cut", "decrease", "lower", "reduce", "ease")) or "-" in text:
        return "cut"
    if any(word in text for word in ("hold", "unchanged", "no change", "maintain", "same")):
        return "hold"
    return None


def _probability(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if 0 <= number <= 1 else None


def parse_events(events: list[dict], today: date | None = None) -> dict[str, dict]:
    """Return nearest active decision event per currency, without inventing probabilities."""
    today = today or utcnow().date()
    candidates = {}
    for event in events:
        title = str(event.get("title") or event.get("question") or "")
        currency = _currency(title)
        if not currency or not any(k in title.lower() for k in ("rate", "decision", "fed", "ecb", "bank")):
            continue
        end = event.get("endDate") or event.get("end_date")
        try:
            end_day = datetime.fromisoformat(end.replace("Z", "+00:00")).date() if end else None
        except (ValueError, AttributeError):
            end_day = None
        if end_day and end_day < today:
            continue
        best = {}
        liquidity = 0.0
        for market in event.get("markets") or []:
            question = str(market.get("question") or market.get("groupItemTitle") or "")
            outcomes, prices = _array(market.get("outcomes")), _array(market.get("outcomePrices"))
            if not outcomes or len(outcomes) != len(prices):
                continue
            try:
                market_liquidity = float(market.get("liquidityNum") or market.get("liquidity") or 0)
            except (TypeError, ValueError):
                market_liquidity = 0.0
            liquidity += market_liquidity
            market_probs = {}
            for label, raw_price in zip(outcomes, prices):
                price = _probability(raw_price)
                bucket = _bucket(str(label))
                if bucket is None and str(label).lower() in ("yes", "no"):
                    bucket = _bucket(question)
                    if str(label).lower() == "no" and bucket:
                        continue
                if bucket and price is not None:
                    market_probs[bucket] = price
            # Binary threshold markets are not mutually exclusive. Never sum
            # their probabilities: retain the most liquid contract per bucket.
            for bucket, probability in market_probs.items():
                if bucket not in best or market_liquidity > best[bucket][0]:
                    best[bucket] = (market_liquidity, probability)
        if not best:
            continue
        result = {f"{k}_prob": best[k][1] if k in best else None for k in ("hike", "cut", "hold")}
        result["meeting"] = end_day
        result["liquidity"] = liquidity
        result["title"] = title
        if currency not in candidates or (end_day or date.max) < (candidates[currency]["meeting"] or date.max):
            candidates[currency] = result
    return candidates


def fetch(db: Session) -> int:
    response = httpx.get(URL, params={"active": "true", "closed": "false", "limit": 500, "offset": 0},
                         timeout=30, follow_redirects=True,
                         headers={"User-Agent": "FXMacroIntelligence/1.0"})
    response.raise_for_status()
    parsed = parse_events(response.json())
    today = utcnow().date()
    added = 0
    kinds = ("hike_prob", "cut_prob", "hold_prob", "liquidity")
    for currency, values in parsed.items():
        for kind in kinds:
            value = values["liquidity"] if kind == "liquidity" else values[f"{kind.removesuffix('_prob')}_prob"]
            if value is None:
                continue
            row = db.scalar(select(Series).where(Series.kind == f"pm_{kind}", Series.key == currency,
                                                Series.day == today, Series.source == "polymarket"))
            if row is None:
                db.add(Series(kind=f"pm_{kind}", key=currency, day=today, value=float(value), source="polymarket"))
                added += 1
            else:
                row.value = float(value)
    return added
