"""validate -> score -> adjust for events -> manage setups -> raise alerts."""
from collections import defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..catalog import CURRENCIES, PAIRS, classify
from ..config import get_settings
from ..engine import scanner, scoring
from ..models import (Alert, BankUpdate, CurrencyScore, Event, PairScore, Setup, SetupEvent, utcnow)
from . import data
from .alerts import raise_alert


def stances_at(db: Session, day: date) -> dict[str, str]:
    out = {}
    query = select(BankUpdate).where(BankUpdate.day <= day, BankUpdate.source.in_(data.allowed_sources(db)))
    for row in db.scalars(query.order_by(BankUpdate.day)):
        out[row.currency] = row.stance
    return out


class Inputs:
    """Everything the engine needs, loaded once per run."""

    def __init__(self, db: Session):
        self.observations = defaultdict(list)
        for o in data.observations(db):
            self.observations[(o.currency, o.indicator)].append((o.published, o.value))
        for points in self.observations.values():
            points.sort()
        self.policy = data.series(db, "policy_rate")
        self.yields = data.series(db, "yield_2y")
        self.cot = data.series(db, "cot_net")
        self.expected = data.series(db, "expected_rate")
        self.equity = data.series(db, "equity").get("GLOBAL", [])
        self.vix = data.series(db, "vix").get("GLOBAL", [])
        self.gold = data.series(db, "gold").get("GLOBAL", [])


def score_currencies(db: Session, inputs: Inputs, day: date) -> dict[str, dict]:
    regime, strength, regime_factors = scoring.risk_regime(inputs.equity, inputs.vix, inputs.gold, day)
    stances = stances_at(db, day)
    out = {}
    for currency in CURRENCIES:
        indicators = {code: pts for (c, code), pts in inputs.observations.items() if c == currency}
        macro, mc, mf = scoring.macro_component(currency, indicators, day)
        money, pc, pf = scoring.monetary_component(currency, inputs.policy, inputs.yields, stances, day, inputs.expected)
        mood, sc, sf = scoring.sentiment_component(currency, regime, strength, inputs.cot.get(currency, []), day)
        total, coverage = scoring.combine({"macro": (macro, mc), "monetary": (money, pc), "sentiment": (mood, sc)})
        out[currency] = {
            "total": total, "macro": macro, "monetary": money, "sentiment": mood, "coverage": coverage,
            "cycle": scoring.economic_cycle(indicators.get("gdp_yoy", []), day),
            "details": {"macro": mf, "monetary": pf, "sentiment": sf,
                        "regime": regime, "regime_factors": regime_factors,
                        "explanation": explain_currency(currency, total, macro, money, mood, coverage)},
        }
    return out


def explain_currency(code, total, macro, monetary, sentiment, coverage) -> str:
    name = CURRENCIES[code]["name"]
    if total is None:
        return f"{name} has only {coverage:.0%} of the required inputs, so no total score is published."
    parts = [(n, v) for n, v in (("macro data", macro), ("monetary policy", monetary), ("market sentiment", sentiment)) if v is not None]
    best, worst = max(parts, key=lambda p: p[1]), min(parts, key=lambda p: p[1])
    return (f"{name} is classified {classify(total)} with a score of {total:.0f}/100. "
            f"Its main support is {best[0]} ({best[1]:.0f}); its weakest area is {worst[0]} ({worst[1]:.0f}).")


def save_currency_scores(db: Session, day: date, scores: dict[str, dict]) -> None:
    for currency, s in scores.items():
        before = db.scalar(select(CurrencyScore).where(
            CurrencyScore.currency == currency, CurrencyScore.day <= day - timedelta(days=30),
        ).order_by(CurrencyScore.day.desc()).limit(1))
        previous = db.scalar(select(CurrencyScore).where(CurrencyScore.currency == currency, CurrencyScore.day < day)
                             .order_by(CurrencyScore.day.desc()).limit(1))
        row = db.scalar(select(CurrencyScore).where(CurrencyScore.day == day, CurrencyScore.currency == currency))
        is_new = row is None
        if is_new:
            row = CurrencyScore(day=day, currency=currency)
        for key, value in s.items():
            setattr(row, key, value)
        row.momentum = scoring.momentum(s["total"], before.total if before else None)
        row.model_version = scoring.MODEL_VERSION
        if is_new:
            db.add(row)
        if previous and previous.total is not None and s["total"] is not None and abs(s["total"] - previous.total) >= 8:
            raise_alert(db, f"score:{currency}:{day}", "score_change", f"{currency} score moved to {s['total']:.0f}",
                        f"Previous score: {previous.total:.0f}.")


def save_pair_scores(db: Session, day: date, analyses: dict[str, dict]) -> None:
    for pair, a in analyses.items():
        row = db.scalar(select(PairScore).where(PairScore.day == day, PairScore.pair == pair))
        previous = db.scalar(select(PairScore).where(PairScore.pair == pair, PairScore.day < day)
                             .order_by(PairScore.day.desc()).limit(1))
        is_new = row is None
        if is_new:
            row = PairScore(day=day, pair=pair)
        row.differential, row.direction = a["differential"], a["direction"]
        row.fundamental, row.adjusted = a["fundamental"], a["adjusted"]
        row.details = {k: v for k, v in a.items() if k not in ("pair", "differential", "direction", "fundamental", "adjusted")}
        row.model_version = scoring.MODEL_VERSION
        if is_new:
            db.add(row)
        if previous and previous.direction != row.direction:
            raise_alert(db, f"bias:{pair}:{day}:{row.direction}", "bias_change",
                        f"{pair} bias: {previous.direction} to {row.direction}", pair=pair)


def set_status(db: Session, setup: Setup, status: str, note: str, now: datetime) -> None:
    setup.status = status
    if status != "Active":
        setup.closed_at = setup.closed_at or now
    db.add(SetupEvent(setup_id=setup.id, at=now, status=status, note=note))


def manage_setups(db: Session, analyses: dict[str, dict], now: datetime, demo: bool = False) -> None:
    fx = data.series(db, "fx")
    for setup in list(db.scalars(select(Setup).where(Setup.status.in_(["Active", "Pending review"])))):
        if now >= setup.expires_at:
            was_pending = setup.status == "Pending review"
            set_status(db, setup, "Expired", "Reached expiry", now)
            if was_pending:
                setup.reentry_allowed = True
            raise_alert(db, f"expired:{setup.id}", "setup_expired", f"{setup.pair} setup expired", pair=setup.pair)
            continue
        reason = scanner.invalidation_reason(setup.direction, analyses[setup.pair]) if analyses[setup.pair]["adjusted"] is not None else "Data became insufficient"
        if reason:
            set_status(db, setup, "Invalidated", reason, now)
            raise_alert(db, f"invalidated:{setup.id}", "setup_invalidated", f"{setup.pair} setup invalidated", reason, setup.pair)
    db.flush()

    resolve_results(db, fx, now)

    session = scanner.current_session(now)
    if not session:
        return
    for pair, analysis in analyses.items():
        if not scanner.qualifies(analysis):
            continue
        last = db.scalar(select(Setup).where(Setup.pair == pair).order_by(Setup.created_at.desc()).limit(1))
        if last and (last.status in ("Active", "Pending review") or (not last.reentry_allowed and was_invalidated(db, last))):
            continue  # no duplicate, and no automatic re-entry after an invalidation
        status = "Pending review" if get_settings().manual_validation else "Active"
        setup = Setup(pair=pair, direction=analysis["direction"], status=status, adjusted=analysis["adjusted"],
                      fundamental=analysis["fundamental"], session=session, created_at=now,
                      expires_at=scanner.expiry(now), snapshot={**analysis, "model_version": scoring.MODEL_VERSION,
                                                                "horizon": "2-5 days"}, demo=demo)
        db.add(setup)
        db.flush()
        db.add(SetupEvent(setup_id=setup.id, at=now, status=status, note="Detected by scanner"))
        if status == "Active":
            announce(db, setup)


def announce(db: Session, setup: Setup) -> None:
    raise_alert(db, f"new:{setup.id}", "new_setup", f"New {setup.direction.lower()} setup: {setup.pair}",
                f"Adjusted score {setup.adjusted:.0f}/100.", setup.pair, setup.adjusted)


def was_invalidated(db: Session, setup: Setup) -> bool:
    return db.scalar(select(SetupEvent.id).where(SetupEvent.setup_id == setup.id, SetupEvent.status == "Invalidated")) is not None


def resolve_results(db: Session, fx: dict, now: datetime) -> None:
    """Fill entry/exit prices and the result. A result is written once, never changed."""
    query = select(Setup).where(Setup.result.is_(None), Setup.status.not_in(["Pending review", "Rejected"]))
    for setup in db.scalars(query):
        points = fx.get(setup.pair, [])
        if setup.entry_price is None:
            found = scanner.first_after(points, setup.created_at.date())
            if found and found[0] <= setup.expires_at.date():
                setup.entry_price = found[1]
        if setup.closed_at is None:
            continue
        if was_invalidated(db, setup):
            found = scanner.first_after(points, setup.closed_at.date())
        else:
            # wait until the expiry day's fixing exists (or a later one proves it was a holiday)
            past = [(d, v) for d, v in points if d <= setup.expires_at.date()]
            found = past[-1] if past and (past[-1][0] == setup.expires_at.date() or points[-1][0] > setup.expires_at.date()
                                          or now - setup.expires_at > timedelta(days=4)) else None
            if found and (setup.expires_at.date() - found[0]).days > 4:
                found = None
        if found and setup.entry_price is not None:
            setup.exit_price = found[1]
            setup.result = scanner.evaluate(setup.direction, setup.entry_price, setup.exit_price)
            if setup.status == "Expired":
                set_status(db, setup, "Completed", f"Result: {setup.result}", now)


def event_dicts(db: Session, now: datetime) -> list[dict]:
    query = select(Event).where(Event.at >= now, Event.at <= now + timedelta(days=10),
                                Event.source.in_(data.allowed_sources(db)))
    return [{"currency": e.currency, "at": e.at, "title": e.title, "category": e.category, "id": e.id,
             "importance": e.importance} for e in db.scalars(query)]


def event_alerts(db: Session, events: list[dict], now: datetime) -> None:
    for e in events:
        if e["importance"] == "high" and e["at"] - now <= timedelta(hours=24):
            raise_alert(db, f"event:{e['id']}", "economic_release", f"{e['currency']}: {e['title']}",
                        f"Scheduled {e['at']:%d %b %H:%M} UTC.")


def policy_alerts(db: Session, policy: dict, now: datetime) -> None:
    for currency, points in policy.items():
        for (_, old), (day, new) in zip(points, points[1:]):
            if old != new and (now.date() - day).days <= 3:
                raise_alert(db, f"rate:{currency}:{day}", "policy_change",
                            f"{currency} policy rate {old:.2f}% to {new:.2f}%")


def run(db: Session, now: datetime | None = None, demo: bool = False) -> None:
    now = now or utcnow()
    inputs = Inputs(db)
    scores = score_currencies(db, inputs, now.date())
    save_currency_scores(db, now.date(), scores)
    events = event_dicts(db, now)
    analyses = {p: scanner.analyse_pair(p, scores, events, now) for p in PAIRS}
    save_pair_scores(db, now.date(), analyses)
    manage_setups(db, analyses, now, demo)
    event_alerts(db, events, now)
    policy_alerts(db, inputs.policy, now)
    db.commit()


def backfill_scores(db: Session, days: int = 120) -> None:
    """Score history for charts, using only data published by each day."""
    inputs = Inputs(db)
    today = utcnow().date()
    for offset in range(days, 0, -1):
        day = today - timedelta(days=offset)
        if day.weekday() >= 5:
            continue
        save_currency_scores(db, day, score_currencies(db, inputs, day))
        db.flush()
    db.query(Alert).delete()  # historical moves must not notify anyone
    db.commit()
