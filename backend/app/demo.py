"""FICTIONAL data for trying the interface. Seeded random: nothing here is real."""
import random
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select

from .catalog import CURRENCIES, PAIRS
from .collectors import save_series
from .engine.scanner import current_session
from .models import BankUpdate, Event, Observation, Series, Setup, SetupEvent, utcnow
from .services import pipeline

# Arbitrary tilt per currency so the demo shows a spread of strong and weak.
TILT = {"USD": 1.0, "GBP": 0.6, "CAD": 0.3, "EUR": 0.1, "AUD": -0.1, "CHF": -0.4, "NZD": -0.7, "JPY": -1.0}


def weekdays(end: date, count: int) -> list[date]:
    days, day = [], end
    while len(days) < count:
        if day.weekday() < 5:
            days.append(day)
        day -= timedelta(days=1)
    return days[::-1]


def last_session(now: datetime) -> datetime:
    """Latest time a market session was open, so the demo has setups on weekends too."""
    while current_session(now) is None:
        now -= timedelta(hours=1)
    return now


def months_before(day: date, n: int) -> date:
    total = day.year * 12 + day.month - 1 - n
    return date(total // 12, total % 12 + 1, 1)


def load(db) -> None:
    if db.scalar(select(Observation.id).limit(1)) or db.scalar(select(Series.id).limit(1)):
        raise SystemExit("The database already holds data. Demo data is only loaded into an empty database.")
    rng = random.Random(7)
    today = utcnow().date()

    for currency, tilt in TILT.items():
        base = {"cpi_yoy": CURRENCIES[currency]["inflation_target"] + 0.3, "unemployment": 4.5,
                "jobs_change": 40.0, "gdp_yoy": 1.8, "gdp_qoq": 0.4}
        for code, start in base.items():
            quarterly = code.startswith("gdp")
            count, step = (24, 3) if quarterly else (66, 1)
            value = start
            for i in range(count, 0, -1):
                period = months_before(today, i * step)
                published = months_before(period, -step) + timedelta(days=12 if not quarterly else 25)
                if published > today:
                    continue
                trend = tilt * (1 if i < 12 else 0) * {"cpi_yoy": .08, "unemployment": -.05, "jobs_change": 3, "gdp_yoy": .15, "gdp_qoq": .03}[code]
                noise = {"cpi_yoy": .15, "unemployment": .1, "jobs_change": 15, "gdp_yoy": .2, "gdp_qoq": .15}[code]
                value += rng.gauss(0, noise) + trend + (start - value) * 0.15
                db.add(Observation(currency=currency, indicator=code, period=period, published=published,
                                   value=round(value, 2), source="demo"))

    days = weekdays(today, 400)
    rows = []
    for currency, tilt in TILT.items():
        rate = 2.5 + rng.random()
        for i, day in enumerate(days):
            if i % 45 == 44 and len(days) - i < 250 and abs(tilt) > 0.3:
                rate += 0.25 if tilt > 0 else -0.25
            rows.append(("policy_rate", currency, day, round(rate, 2)))
        two, ten = rate, rate + 0.5
        for day in days:
            two += rng.gauss(tilt * 0.002, 0.025) + (rate - two) * 0.02
            ten += rng.gauss(tilt * 0.001, 0.02) + (rate + 0.5 - ten) * 0.02
            rows += [("yield_2y", currency, day, round(two, 3)), ("yield_10y", currency, day, round(ten, 3))]
        rows.append(("expected_rate", currency, today, round(rate + 0.2 * tilt, 2)))
        position = 0.0
        for week in range(150, -1, -1):
            position = position * 0.9 + rng.gauss(tilt * 2000, 5000)
            rows.append(("cot_net", currency, today - timedelta(weeks=week), round(position)))

    equity, vix, gold = 100.0, 17.0, 100.0
    for i, day in enumerate(days):
        equity *= 1 + rng.gauss(0.0012 if len(days) - i < 30 else 0.0002, 0.007)
        vix = max(10, vix + rng.gauss(0, 0.6) + (15 - vix) * 0.05)
        gold *= 1 + rng.gauss(0.0001, 0.006)
        rows += [("equity", "GLOBAL", day, round(equity, 2)), ("vix", "GLOBAL", day, round(vix, 2)), ("gold", "GLOBAL", day, round(gold, 2))]

    # One level per currency in EUR terms keeps all 28 demo crosses consistent.
    levels = {"EUR": 1.0, "GBP": 0.86, "AUD": 1.65, "NZD": 1.80, "USD": 1.10, "CAD": 1.50, "CHF": 0.95, "JPY": 165.0}
    for day in days:
        for c in levels:
            if c != "EUR":
                levels[c] *= 1 + rng.gauss(0, 0.0035)
        rows += [("fx", p, day, round(levels[p[3:]] / levels[p[:3]], 5)) for p in PAIRS]
    save_series(db, rows, "demo")

    for currency, tilt in TILT.items():
        stance = "Hawkish" if tilt > 0.4 else "Dovish" if tilt < -0.3 else "Neutral"
        db.add(BankUpdate(currency=currency, day=today - timedelta(days=20), stance=stance, source="demo",
                          statement=f"Fictional demo statement from the {CURRENCIES[currency]['bank']}.",
                          outlook="Demo outlook text. Replace with the official communication.",
                          next_meeting=today + timedelta(days=rng.randint(12, 45))))

    titles = [("cpi", "CPI inflation"), ("jobs", "Employment report"), ("gdp", "GDP estimate"),
              ("rate", "Rate decision"), ("other", "Business survey")]
    used = set()
    for offset in range(-2, 20):
        day = today + timedelta(days=offset)
        if day.weekday() >= 5:
            continue
        currency = list(CURRENCIES)[offset % 8]
        category, title = titles[offset % 5]
        used.add((currency, title))
        db.add(Event(currency=currency, at=datetime.combine(day, time(13, 30), timezone.utc), title=f"{title} (demo)",
                     category=category, importance="medium" if category in ("other", "gdp") else "high",
                     previous=round(rng.uniform(0, 3), 1), source="demo"))
    db.commit()

    pipeline.backfill_scores(db, 120)
    seed_history(db, rng)
    pipeline.run(db, now=last_session(utcnow()), demo=True)


def seed_history(db, rng) -> None:
    """A few closed demo setups so the Setups and Performance pages are not empty."""
    now = utcnow()
    for i, pair in enumerate(["USDJPY", "GBPNZD", "EURCHF", "AUDNZD", "USDCHF", "GBPJPY", "CADJPY", "EURNZD"]):
        created = now - timedelta(days=60 - i * 6)
        result = ["Successful", "Failed", "Successful", "Flat"][i % 4]
        setup = Setup(pair=pair, direction="Bullish", status="Completed", adjusted=70 + rng.randint(0, 15), fundamental=80,
                      session="London" if i % 2 else "New York", created_at=created, expires_at=created + timedelta(days=8),
                      closed_at=created + timedelta(days=8), result=result, demo=True, reentry_allowed=True,
                      snapshot={"positive": ["Fictional demo setup"], "negative": [], "risks": [], "invalidation": [], "horizon": "2-5 days"})
        db.add(setup)
        db.flush()
        db.add(SetupEvent(setup_id=setup.id, at=setup.closed_at, status="Completed", note=f"Demo result: {result}"))
    db.commit()
