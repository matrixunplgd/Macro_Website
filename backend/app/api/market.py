"""Read endpoints. Visitors get previews; signed-in users get everything."""
from collections import Counter
from datetime import date, timedelta

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..catalog import CURRENCIES, INDICATORS, MACRO_SCORE_INDICATORS, PAIRS, classify, entry_method
from ..collectors import cftc_cot
from ..db import get_db
from ..engine import scanner
from ..models import (BankUpdate, CurrencyScore, Event, Observation, PairScore, Series, Setup, SetupEvent, Source, User, utcnow)
from ..security import current_user, optional_user
from ..services import data, explain, pipeline

router = APIRouter(tags=["market"])


def latest_scores(db: Session) -> list[CurrencyScore]:
    day = db.scalar(select(CurrencyScore.day).order_by(CurrencyScore.day.desc()).limit(1))
    rows = list(db.scalars(select(CurrencyScore).where(CurrencyScore.day == day))) if day else []
    return sorted(rows, key=lambda r: -1 if r.total is None else r.total, reverse=True)


def latest_pairs(db: Session) -> list[PairScore]:
    day = db.scalar(select(PairScore.day).order_by(PairScore.day.desc()).limit(1))
    rows = list(db.scalars(select(PairScore).where(PairScore.day == day))) if day else []
    return sorted(rows, key=lambda r: PAIRS.index(r.pair))


def score_json(r: CurrencyScore, full: bool) -> dict:
    out = {"currency": r.currency, "name": CURRENCIES[r.currency]["name"], "total": r.total,
           "classification": classify(r.total), "day": r.day}
    if full:
        fundamental = None if r.macro is None or r.monetary is None else (r.macro + r.monetary) / 2
        out |= {"macro": r.macro, "monetary": r.monetary, "sentiment": r.sentiment, "coverage": r.coverage,
                "momentum": r.momentum, "cycle": r.cycle, "details": r.details,
                "fundamental_classification": classify(fundamental), "model_version": r.model_version}
    return out


def pair_json(r: PairScore, full: bool) -> dict:
    out = {"pair": r.pair, "direction": r.direction, "differential": r.differential, "day": r.day}
    if full:
        out |= {"fundamental": r.fundamental, "adjusted": r.adjusted, **r.details}
    return out


def setup_json(s: Setup, full: bool = True) -> dict:
    out = {"id": s.id, "pair": s.pair, "direction": s.direction, "adjusted": s.adjusted, "status": s.status,
           "created_at": s.created_at, "demo": s.demo}
    if full:
        out |= {"fundamental": s.fundamental, "session": s.session, "expires_at": s.expires_at,
                "closed_at": s.closed_at, "snapshot": s.snapshot, "entry_price": s.entry_price,
                "exit_price": s.exit_price, "result": s.result}
    return out


def event_json(e: Event, names: dict) -> dict:
    return {"id": e.id, "at": e.at, "currency": e.currency, "title": e.title, "importance": e.importance,
            "actual": e.actual, "forecast": e.forecast, "previous": e.previous, "source": names.get(e.source),
            "pairs": [p for p in PAIRS if e.currency in (p[:3], p[3:])]}


def source_names(db: Session) -> dict:
    return {s.key: f"{s.name} · {entry_method(s.key)}" for s in db.scalars(select(Source))}


@router.get("/status")
def status(db: Session = Depends(get_db)):
    allowed = data.allowed_sources(db)
    now = utcnow()
    source_rows = list(db.scalars(select(Source).order_by(Source.name)))
    sources = [{"key": s.key, "name": s.name, "approved": s.key in allowed, "last_success": s.last_success,
                "failing": bool(s.last_error), "error_type": s.last_error.split(":", 1)[0] if s.last_error else None,
                "terms_url": s.terms_url,
                "stale": s.last_success is None or (now - s.last_success).total_seconds() > 26 * 3600}
               for s in source_rows]
    demo = db.scalar(select(Setup.id).where(Setup.demo).limit(1)) is not None or any(
        o.source == "demo" for o in data.observations(db, "USD", "cpi_yoy")[-1:])
    scores = latest_scores(db)
    scores_day = scores[0].day if scores else None
    score_age = (now.date() - scores_day).days if scores_day else None
    approved = [s for s in sources if s["approved"]]
    fresh = [s for s in approved if not s["stale"] and not s["failing"]]
    scored = sum(1 for row in scores if row.total is not None)
    health = "waiting" if not scores_day and not any(s["last_success"] for s in sources) else (
        "healthy" if approved and len(fresh) == len(approved) and scored == len(CURRENCIES)
        and score_age is not None and score_age <= 3 else "attention")
    return {"demo": demo, "scores_day": scores_day, "scores_age_days": score_age,
            "data_health": {"status": health, "sources_ok": len(fresh), "sources_total": len(approved),
                            "approved_sources": len(approved), "failed_sources": sum(s["failing"] for s in sources),
                            "currencies_scored": scored, "currencies_total": len(CURRENCIES)},
            "sources": sources}


@router.get("/coverage")
def coverage(db: Session = Depends(get_db)):
    """Explain score readiness from approved, point-in-time observations without changing weights."""
    today = utcnow().date()
    inputs = pipeline.Inputs(db)
    scores = pipeline.score_currencies(db, inputs, today)

    def latest(points):
        eligible = [(day, value) for day, value in points if day <= today]
        return {"day": eligible[-1][0], "value": eligible[-1][1]} if eligible else None

    currencies = []
    for currency in CURRENCIES:
        indicators = []
        for code in MACRO_SCORE_INDICATORS:
            label, unit, frequency, _direction = INDICATORS[code]
            rows = data.observations(db, currency, code, as_of=today)
            history = [row for row in rows if row.published >= today - timedelta(days=5 * 366)]
            last = history[-1] if history else None
            age = (today - last.published).days if last else None
            minimum = pipeline.scoring.MIN_HISTORY[frequency]
            stale_after = pipeline.scoring.STALE_AFTER_DAYS[frequency]
            indicators.append({
                "code": code, "label": label, "unit": unit, "frequency": frequency,
                "history_count": len(history), "minimum_history": minimum,
                "latest_period": last.period if last else None,
                "latest_published": last.published if last else None,
                "age_days": age,
                "fresh": age is not None and age <= stale_after,
                "eligible": len(history) >= minimum and age is not None and age <= stale_after,
            })

        score = scores[currency]
        policy = latest(inputs.policy.get(currency, []))
        yield_2y = latest(inputs.yields.get(currency, []))
        expected = latest(inputs.expected.get(currency, []))
        cot = latest(inputs.cot.get(currency, []))
        currencies.append({
            "currency": currency,
            "score": score["total"],
            "score_eligible": score["total"] is not None,
            "score_coverage": score["coverage"],
            "macro_score": score["macro"],
            "monetary_score": score["monetary"],
            "sentiment_score": score["sentiment"],
            "macro_indicators": indicators,
            "policy_rate": policy,
            "yield_2y": yield_2y,
            "expected_rate": expected,
            "cot_net": cot,
        })

    return {
        "as_of": today,
        "model_version": pipeline.scoring.MODEL_VERSION,
        "weights_unchanged": dict(pipeline.scoring.WEIGHTS),
        "minimum_total_coverage": pipeline.scoring.MIN_COVERAGE,
        "currencies": currencies,
        "scoreable_currencies": sum(1 for row in currencies if row["score_eligible"]),
        "currency_count": len(currencies),
        "note": "Missing or stale inputs are shown as missing; they are never replaced with neutral values. Macro indicators use their actual publication dates.",
    }


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), user: User | None = Depends(optional_user)):
    now, full = utcnow(), user is not None
    scores = latest_scores(db)
    names = source_names(db)
    setups = list(db.scalars(select(Setup).where(Setup.status == "Active").order_by(Setup.adjusted.desc())))
    events = list(db.scalars(select(Event).where(
        Event.at >= now, Event.at <= now + timedelta(days=7), Event.importance == "high",
        Event.source.in_(data.allowed_sources(db))).order_by(Event.at)))
    ranked = [r for r in scores if r.total is not None]
    macros = [r.macro for r in ranked if r.macro is not None]
    avg = sum(macros) / len(macros) if macros else None
    moves = []
    for kind in ("yield_2y", "yield_10y"):
        for currency, points in data.series(db, kind, now.date() - timedelta(days=30)).items():
            if len(points) > 5 and abs(points[-1][1] - points[-6][1]) >= 0.10:
                moves.append({"currency": currency, "tenor": kind[-3:].lstrip("_").upper(),
                              "value": points[-1][1], "change_bp": round((points[-1][1] - points[-6][1]) * 100)})
    rate_changes = []
    for currency, points in data.series(db, "policy_rate", now.date() - timedelta(days=200)).items():
        rate_changes += [{"currency": currency, "day": d, "from": a, "to": b}
                         for (_, a), (d, b) in zip(points, points[1:]) if a != b]
    return {
        "limited": not full,
        "ranking": [score_json(r, full) for r in scores],
        "strongest": score_json(ranked[0], False) if ranked else None,
        "weakest": score_json(ranked[-1], False) if ranked else None,
        "sentiment": scores[0].details.get("regime") if scores else None,
        "outlook": None if avg is None else "Positive" if avg >= 58 else "Weak" if avg <= 42 else "Mixed",
        "active_setups": len(setups),
        "high_impact_events": len(events),
        "setups": [setup_json(s, full) for s in setups[: 5 if full else 1]],
        "events": [event_json(e, names) for e in events[: 8 if full else 3]],
        "yield_moves": moves if full else [],
        "rate_changes": sorted(rate_changes, key=lambda x: x["day"], reverse=True)[:6] if full else [],
        "bias_changes": bias_changes(db) if full else [],
    }


def bias_changes(db: Session) -> list[dict]:
    days = list(db.scalars(select(PairScore.day).distinct().order_by(PairScore.day.desc()).limit(2)))
    if len(days) < 2:
        return []
    old = {r.pair: r.direction for r in db.scalars(select(PairScore).where(PairScore.day == days[1]))}
    return [{"pair": r.pair, "from": old[r.pair], "to": r.direction}
            for r in db.scalars(select(PairScore).where(PairScore.day == days[0]))
            if r.pair in old and old[r.pair] != r.direction]


@router.get("/currencies")
def currencies(db: Session = Depends(get_db), user: User | None = Depends(optional_user)):
    history = []
    if user:
        since = utcnow().date() - timedelta(days=365)
        history = [{"currency": r.currency, "day": r.day, "total": r.total} for r in db.scalars(
            select(CurrencyScore).where(CurrencyScore.day >= since, CurrencyScore.total.is_not(None)).order_by(CurrencyScore.day))]
    return {"limited": user is None, "scores": [score_json(r, user is not None) for r in latest_scores(db)], "history": history}


@router.get("/indicators")
def indicators(currency: str = "USD", indicator: str = "cpi_yoy", db: Session = Depends(get_db),
                user: User | None = Depends(optional_user)):
    if currency not in CURRENCIES or indicator not in INDICATORS:
        raise HTTPException(404, "Unknown currency or indicator")
    label, unit, frequency, _ = INDICATORS[indicator]
    private_access = user is not None and user.role == "admin"
    rows = data.observations(db, currency, indicator, include_private=private_access)
    names = source_names(db)
    all_revisions = {}
    for row in rows:
        all_revisions[row.period] = row.revision
    first_values = {}
    if any(all_revisions.values()):
        for o in db.scalars(select(Observation).where(
                Observation.currency == currency, Observation.indicator == indicator, Observation.revision == 0)):
            first_values[(o.period, o.source)] = o.value
    out, previous = [], None
    for r in rows:
        out.append({"period": r.period, "published": r.published, "actual": r.value, "consensus": r.consensus,
                    "surprise": None if r.consensus is None else round(r.value - r.consensus, 2),
                    "previous": previous.value if previous else None,
                    "revised_previous": previous.value if previous and previous.revision else None,
                    "first_release": first_values.get((r.period, r.source)) if r.revision else None,
                    "source": names.get(r.source), "updated": r.collected_at})
        previous = r
    trend = None
    if len(rows) >= 4:
        delta = rows[-1].value - rows[-4].value
        trend = "Rising" if delta > 0.05 else "Falling" if delta < -0.05 else "Flat"
    age = (utcnow().date() - rows[-1].published).days if rows else None
    return {"currency": currency, "indicator": indicator, "label": label, "unit": unit, "frequency": frequency,
            "trend": trend, "age_days": age, "rows": out,
            "options": [{"code": k, "label": v[0]} for k, v in INDICATORS.items()]}


@router.get("/central-banks")
def central_banks(db: Session = Depends(get_db), user: User | None = Depends(optional_user)):
    private_access = user is not None and user.role == "admin"
    policy = data.series(db, "policy_rate", include_private=private_access)
    expected = data.series(db, "expected_rate", include_private=private_access)
    allowed, names = data.allowed_sources(db), source_names(db)
    out = []
    for currency, info in CURRENCIES.items():
        points = policy.get(currency, [])
        changes = [{"day": d, "from": a, "to": b} for (_, a), (d, b) in zip(points, points[1:]) if a != b]
        update = db.scalar(select(BankUpdate).where(BankUpdate.currency == currency, BankUpdate.source.in_(allowed))
                           .order_by(BankUpdate.day.desc()).limit(1))
        cycle = None
        if points:
            recent = [c for c in changes if (utcnow().date() - c["day"]).days <= 182]
            cycle = "Holding" if not recent else "Tightening" if recent[-1]["to"] > recent[-1]["from"] else "Easing"
        exp = expected.get(currency, [])
        out.append({
            "currency": currency, "bank": info["bank"], "rate": points[-1][1] if points else None,
            "rate_day": points[-1][0] if points else None,
            "previous_rate": changes[-1]["from"] if changes else None, "changes": changes[-6:][::-1], "cycle": cycle,
            "stance": update.stance if update else None, "last_decision": update.day if update else None,
            "next_meeting": update.next_meeting if update and update.next_meeting and update.next_meeting >= utcnow().date() else None,
            "statement": update.statement if update else None, "statement_url": update.statement_url if update else None,
            "outlook": update.outlook if update else None, "source": names.get(update.source) if update else None,
            "expected_3m": exp[-1][1] if exp else None, "expected_day": exp[-1][0] if exp else None,
        })
    return out


@router.get("/yields")
def yields(currency: str = "USD", db: Session = Depends(get_db)):
    two, ten = data.series(db, "yield_2y"), data.series(db, "yield_10y")

    def summary(points):
        if not points:
            return None
        diff = lambda n: round((points[-1][1] - points[-1 - n][1]) * 100, 1) if len(points) > n else None
        return {"value": points[-1][1], "day": points[-1][0], "daily_bp": diff(1), "weekly_bp": diff(5)}

    rows = []
    for c in CURRENCIES:
        a, b = summary(two.get(c, [])), summary(ten.get(c, []))
        rows.append({"currency": c, "y2": a, "y10": b,
                     "spread_bp": round((b["value"] - a["value"]) * 100) if a and b else None})
    history = lambda pts: [{"day": d, "value": v} for d, v in pts.get(currency, [])[-260:]]
    return {"rows": rows, "currency": currency, "history_2y": history(two), "history_10y": history(ten)}


@router.get("/sentiment")
def sentiment(db: Session = Depends(get_db)):
    scores = latest_scores(db)
    series = {}
    for kind in ("equity", "vix", "gold"):
        series[kind] = [{"day": d, "value": v} for d, v in data.series(db, kind).get("GLOBAL", [])[-180:]]
    cot = {c: pts[-1][1] for c, pts in data.series(db, "cot_net").items() if pts}
    details = scores[0].details if scores else {}
    official = cftc_cot.summary(db, utcnow().date()) if "cftc" in data.allowed_sources(db) else []
    covered = {r["currency"] for r in official}
    latest_source = {}
    for row in db.scalars(select(Series).where(Series.kind == "cot_net", Series.source.in_(data.allowed_sources(db)))
                          .order_by(Series.day, Series.id)):
        latest_source[row.key] = (row.source, row.day)
    other = [{"currency": c, "net": net, "method": entry_method(latest_source[c][0]), "day": latest_source[c][1]}
             for c, net in cot.items() if c not in covered]
    return {"cot": official, "regime": details.get("regime"), "factors": details.get("regime_factors", []), "series": series,
            "positioning": other}


@router.get("/events")
def events(currency: str = "", importance: str = "", start: date | None = None, end: date | None = None,
           db: Session = Depends(get_db)):
    start = start or utcnow().date() - timedelta(days=2)
    end = end or start + timedelta(days=16)
    names = source_names(db)
    query = select(Event).where(Event.source.in_(data.allowed_sources(db)))
    if currency:
        query = query.where(Event.currency == currency)
    if importance:
        query = query.where(Event.importance == importance)
    rows = db.scalars(query.order_by(Event.at))
    return [event_json(e, names) for e in rows if start <= e.at.date() <= end]


@router.get("/heatmaps")
def heatmaps(days: int = 7, db: Session = Depends(get_db), user: User | None = Depends(optional_user)):
    if days not in (1, 7, 30, 90):
        raise HTTPException(422, "days must be 1, 7, 30 or 90")
    fx = data.series(db, "fx")
    performance = {}
    for pair, points in fx.items():
        last_day, last = points[-1]
        older = [v for d, v in points if d <= last_day - timedelta(days=days)]
        performance[pair] = round((last / older[-1] - 1) * 100, 2) if older else None
    return {"limited": user is None, "days": days, "currencies": list(CURRENCIES),
            "fundamental": [pair_json(r, False) for r in latest_pairs(db)], "performance": performance}


@router.get("/pairs")
def pairs(db: Session = Depends(get_db), user: User | None = Depends(optional_user)):
    return [pair_json(r, user is not None) for r in latest_pairs(db)]


def pair_detail(db: Session, pair: str) -> dict:
    rows = list(db.scalars(select(PairScore).where(PairScore.pair == pair).order_by(PairScore.day.desc()).limit(2)))
    if not rows:
        raise HTTPException(404, "No analysis yet for this pair")
    current = pair_json(rows[0], True)
    scores = {r.currency: score_json(r, True) for r in latest_scores(db)}
    base, quote = scores.get(pair[:3]), scores.get(pair[3:])
    comparison = []
    if base and quote:
        for key, label in (("total", "Total score"), ("macro", "Macro strength"), ("monetary", "Monetary policy"), ("sentiment", "Sentiment")):
            comparison.append({"label": label, "base": base[key], "quote": quote[key]})
    for kind, label in (("policy_rate", "Policy rate %"), ("yield_2y", "2Y yield %"), ("yield_10y", "10Y yield %")):
        s = data.series(db, kind)
        comparison.append({"label": label, "base": s.get(pair[:3], [[None, None]])[-1][1],
                           "quote": s.get(pair[3:], [[None, None]])[-1][1]})
    for code, label in (("gdp_yoy", "GDP YoY %"), ("cpi_yoy", "CPI YoY %")):
        values = [data.observations(db, c, code) for c in (pair[:3], pair[3:])]
        comparison.append({"label": label, "base": values[0][-1].value if values[0] else None,
                           "quote": values[1][-1].value if values[1] else None})
    changes = []
    if len(rows) > 1:
        old = rows[1]
        if old.direction != rows[0].direction:
            changes.append(f"Direction changed from {old.direction} to {rows[0].direction}")
        if old.differential is not None and rows[0].differential is not None and old.differential != rows[0].differential:
            changes.append(f"Score gap moved from {old.differential:+.1f} to {rows[0].differential:+.1f}")
    now = utcnow()
    upcoming = db.scalars(select(Event).where(
        Event.currency.in_([pair[:3], pair[3:]]), Event.at >= now, Event.at <= scanner.expiry(now),
        Event.source.in_(data.allowed_sources(db))).order_by(Event.at))
    names = source_names(db)
    setup = db.scalar(select(Setup).where(Setup.pair == pair, Setup.status == "Active"))
    return {**current, "comparison": comparison, "changes": changes, "events": [event_json(e, names) for e in upcoming],
            "setup": setup_json(setup) if setup else None}


@router.get("/pairs/{pair}")
def pair_analysis(pair: str, db: Session = Depends(get_db), user: User | None = Depends(optional_user)):
    if pair not in PAIRS:
        raise HTTPException(404, "Unknown pair")
    detail = pair_detail(db, pair)
    if user is None:
        return {"limited": True, **{k: detail[k] for k in ("pair", "direction", "differential", "day")}}
    return {"limited": False, **detail}


@router.get("/pairs/{pair}/summary")
def pair_summary(pair: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if pair not in PAIRS:
        raise HTTPException(404, "Unknown pair")
    try:
        return explain.summarise(pair_detail(db, pair))
    except httpx.HTTPError:
        raise HTTPException(503, "The explanation service is unavailable")


@router.get("/setups")
def setups(status: str = "", db: Session = Depends(get_db), user: User | None = Depends(optional_user)):
    since = utcnow() - timedelta(days=90)
    query = select(Setup).where((Setup.created_at >= since) | (Setup.status == "Active")).order_by(Setup.created_at.desc())
    if user is None:
        rows = db.scalars(query.where(Setup.status == "Active").limit(2))
        return {"limited": True, "setups": [setup_json(s, False) for s in rows]}
    if status and (user.role == "admin" or status not in ("Pending review", "Rejected")):
        query = query.where(Setup.status == status)
    elif user.role != "admin":
        query = query.where(Setup.status.not_in(["Pending review", "Rejected"]))
    rows = list(db.scalars(query))
    history = {}
    for e in db.scalars(select(SetupEvent).where(SetupEvent.setup_id.in_([s.id for s in rows])).order_by(SetupEvent.at)):
        history.setdefault(e.setup_id, []).append({"at": e.at, "status": e.status, "note": e.note})
    return {"limited": False, "setups": [{**setup_json(s), "history": history.get(s.id, [])} for s in rows]}


def tally(rows: list[Setup]) -> dict:
    results = Counter(s.result for s in rows)
    decided = results["Successful"] + results["Failed"]
    return {"total": len(rows), "successful": results["Successful"], "failed": results["Failed"], "flat": results["Flat"],
            "win_rate": round(100 * results["Successful"] / decided, 1) if decided else None, "cases": decided}


@router.get("/performance")
def performance(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = list(db.scalars(select(Setup).where(Setup.status.not_in(["Pending review", "Rejected"])).order_by(Setup.created_at)))

    def grouped(keys):
        groups: dict[str, list] = {}
        for s in rows:
            for key in keys(s):
                groups.setdefault(key, []).append(s)
        return [{"key": k, **tally(v)} for k, v in sorted(groups.items())]

    return {
        "overall": tally(rows),
        "expired_unevaluated": sum(s.status == "Expired" and s.result is None for s in rows),
        "open": sum(s.status == "Active" for s in rows),
        "average_adjusted": round(sum(s.adjusted for s in rows) / len(rows), 1) if rows else None,
        "by_pair": grouped(lambda s: [s.pair]),
        "by_currency": grouped(lambda s: [s.pair[:3], s.pair[3:]]),
        "by_session": grouped(lambda s: [s.session]),
        "by_direction": grouped(lambda s: [s.direction]),
        "by_month": grouped(lambda s: [s.created_at.strftime("%Y-%m")]),
        "demo": any(s.demo for s in rows),
    }
