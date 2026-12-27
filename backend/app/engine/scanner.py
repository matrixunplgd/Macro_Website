"""Pair comparison, sessions, expiry, setup rules and text built from facts."""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from ..catalog import CURRENCIES

DIRECTION_GAP = 15
ENTRY_SCORE = 70
EXIT_SCORE = 60
MAX_DAYS = 5
RESULT_THRESHOLD = 0.0025
HIGH_RISK = {"rate", "cpi", "jobs"}
LONDON, NEW_YORK = ZoneInfo("Europe/London"), ZoneInfo("America/New_York")


def current_session(now: datetime) -> str | None:
    open_sessions = []
    for name, zone in (("London", LONDON), ("New York", NEW_YORK)):
        local = now.astimezone(zone)
        if local.weekday() < 5 and time(8) <= local.time() < time(17):
            open_sessions.append(name)
    return " / ".join(open_sessions) or None


def expiry(created: datetime) -> datetime:
    """New York close, at most 5 calendar days later, never on a weekend."""
    day = created.astimezone(NEW_YORK).date() + timedelta(days=MAX_DAYS)
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    return datetime.combine(day, time(17), NEW_YORK).astimezone(timezone.utc)


def event_penalty(events: list[dict], now: datetime, until: datetime) -> tuple[int, str]:
    """events: {currency, at, title, category} already limited to the pair."""
    risky = sorted((e for e in events if e["category"] in HIGH_RISK and now <= e["at"] <= until), key=lambda e: e["at"])
    if not risky:
        return 0, "Low"
    return (15, "High") if risky[0]["at"] - now <= timedelta(hours=48) else (8, "Medium")


def analyse_pair(pair: str, scores: dict[str, dict], events: list[dict], now: datetime) -> dict:
    """scores: currency -> {total, macro, monetary, factors}."""
    base, quote = pair[:3], pair[3:]
    b, q = scores.get(base, {}), scores.get(quote, {})
    pair_events = [e for e in events if e["currency"] in (base, quote)]
    penalty, risk = event_penalty(pair_events, now, expiry(now))
    if b.get("total") is None or q.get("total") is None:
        return {"pair": pair, "differential": None, "direction": "Insufficient data",
                "fundamental": None, "adjusted": None, "event_risk": risk}
    diff = round(b["total"] - q["total"], 1)
    direction = "Bullish" if diff >= DIRECTION_GAP else "Bearish" if diff <= -DIRECTION_GAP else "Neutral"
    fundamental = min(100.0, 50 + abs(diff))
    sign = 1 if diff >= 0 else -1
    coherence = 0
    if direction != "Neutral" and b.get("monetary") is not None and q.get("monetary") is not None:
        if (b["monetary"] - q["monetary"]) * sign < 0:
            coherence = 10

    positive, negative = [], []
    for key, label in (("macro", "Macro strength"), ("monetary", "Monetary policy"), ("sentiment", "Market sentiment")):
        if b.get(key) is None or q.get(key) is None:
            continue
        gap = round((b[key] - q[key]) * sign, 1)
        leader = base if b[key] >= q[key] else quote
        text = f"{label}: {leader} leads ({base} {b[key]:.0f} vs {quote} {q[key]:.0f})"
        (positive if gap > 0 else negative).append(text) if gap else None
    risks = [f"{e['currency']} {e['title']} on {e['at']:%d %b %H:%M} UTC" for e in
             sorted(pair_events, key=lambda e: e["at"]) if e["category"] in HIGH_RISK and now <= e["at"] <= expiry(now)]
    return {
        "pair": pair, "differential": diff, "direction": direction,
        "fundamental": round(fundamental, 1), "adjusted": round(fundamental - penalty - coherence, 1),
        "event_penalty": penalty, "coherence_penalty": coherence, "event_risk": risk,
        "positive": positive, "negative": negative, "risks": risks,
        "invalidation": [
            f"The score gap between {base} and {quote} no longer supports a {direction.lower()} view (below {DIRECTION_GAP} points)",
            f"Adjusted score falls below {EXIT_SCORE}",
        ],
        "scenarios": scenarios(base, quote),
    }


def scenarios(base: str, quote: str) -> list[dict]:
    b, q = CURRENCIES[base]["bank"], CURRENCIES[quote]["bank"]
    horizon = "2-5 days"
    return [
        {"name": "Bullish", "horizon": horizon,
         "trigger": f"{base} inflation, jobs or growth releases beat their trend, or the {b} turns more hawkish relative to the {q}.",
         "invalidation": f"{base} data weakens sharply or the {q} signals a tighter policy path."},
        {"name": "Bearish", "horizon": horizon,
         "trigger": f"{quote} releases surprise to the upside, or the {b} turns more dovish relative to the {q}.",
         "invalidation": f"{base} data re-accelerates or the {q} signals cuts."},
        {"name": "Neutral", "horizon": horizon,
         "trigger": f"Releases for {base} and {quote} move the two scores in the same direction.",
         "invalidation": f"The score gap widens beyond {DIRECTION_GAP} points either way."},
    ]


def qualifies(analysis: dict) -> bool:
    return analysis["direction"] in ("Bullish", "Bearish") and analysis["adjusted"] >= ENTRY_SCORE


def invalidation_reason(direction: str, analysis: dict) -> str | None:
    if analysis["direction"] != direction:
        return f"Direction changed to {analysis['direction']}"
    if analysis["adjusted"] < EXIT_SCORE:
        return f"Adjusted score fell to {analysis['adjusted']:.0f}"
    return None


def evaluate(direction: str, entry: float, exit_: float) -> str:
    move = (exit_ / entry - 1) * (1 if direction == "Bullish" else -1)
    return "Successful" if move > RESULT_THRESHOLD else "Failed" if move < -RESULT_THRESHOLD else "Flat"


def first_after(points: list[tuple[date, float]], day: date) -> tuple[date, float] | None:
    return next(((d, v) for d, v in points if d > day), None)
