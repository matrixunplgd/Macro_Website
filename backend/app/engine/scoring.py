"""Deterministic scoring. Pure functions: same inputs, same outputs.

Every parameter below is a starting assumption to be validated, not a proven
calibration. Bump MODEL_VERSION whenever one of them changes.
"""
from datetime import date, timedelta
from statistics import mean, pstdev

from ..catalog import CURRENCIES, INDICATORS

MODEL_VERSION = "1.0.0"
WEIGHTS = {"macro": 0.4, "monetary": 0.4, "sentiment": 0.2}
MIN_COVERAGE = 0.70
MIN_HISTORY = {"monthly": 12, "quarterly": 8}
STALE_AFTER_DAYS = {"monthly": 75, "quarterly": 170}
STANCE = {"Hawkish": 1.0, "Neutral": 0.0, "Dovish": -1.0}

Points = list[tuple[date, float]]  # sorted by date


def clamp(x: float, low: float, high: float) -> float:
    return max(low, min(high, x))


def to_score(z: float) -> float:
    return round(50 + 25 * clamp(z, -2, 2), 1)


def zscore(history: list[float], x: float) -> float:
    spread = pstdev(history)
    return 0.0 if spread < 1e-9 else (x - mean(history)) / spread


def value_at(points: Points, day: date, max_age: int = 10) -> float | None:
    """Last value on or before `day`, ignored if older than max_age days."""
    for d, v in reversed(points):
        if d <= day:
            return v if (day - d).days <= max_age else None
    return None


def change(points: Points, day: date, days: int, max_age: int = 10) -> float | None:
    now, before = value_at(points, day, max_age), value_at(points, day - timedelta(days=days), max_age)
    return None if now is None or before is None else now - before


def macro_component(currency: str, indicators: dict[str, Points], day: date):
    """indicators: code -> [(published date, value)]. Returns (score, coverage, factors)."""
    scores, factors = [], []
    codes = [c for c in INDICATORS if c != "gdp_qoq"]  # QoQ is display only
    for code in codes:
        label, unit, frequency, sign = INDICATORS[code]
        points = [p for p in indicators.get(code, []) if day - timedelta(days=5 * 366) <= p[0] <= day]
        if len(points) < MIN_HISTORY[frequency] or (day - points[-1][0]).days > STALE_AFTER_DAYS[frequency]:
            continue
        values = [v for _, v in points]
        if code == "cpi_yoy":
            # Higher inflation supports the currency until it overshoots target by 2 points.
            sign = 1 if values[-1] <= CURRENCIES[currency]["inflation_target"] + 2 else -1
        score = to_score(sign * zscore(values, values[-1]))
        scores.append(score)
        factors.append({"code": code, "label": label, "value": values[-1], "unit": unit,
                        "score": score, "published": points[-1][0].isoformat()})
    if not scores:
        return None, 0.0, factors
    return round(mean(scores), 1), len(scores) / len(codes), factors


def monetary_component(currency: str, policy: dict[str, Points], yields_2y: dict[str, Points],
                       stances: dict[str, str], day: date, expected: dict[str, Points] | None = None):
    zs, factors = [], []
    levels = {c: v for c in CURRENCIES if (v := value_at(policy.get(c, []), day, 120)) is not None}
    if currency in levels and len(levels) >= 4:
        z = zscore(list(levels.values()), levels[currency])
        zs.append(z)
        factors.append({"label": "Policy rate vs peers", "value": levels[currency], "unit": "%", "score": to_score(z)})
    delta = change(policy.get(currency, []), day, 182, 120)
    if delta is not None:
        zs.append(delta / 0.5)
        factors.append({"label": "Policy rate change (6m)", "value": round(delta, 2), "unit": "pp", "score": to_score(delta / 0.5)})
    delta = change(yields_2y.get(currency, []), day, 30)
    if delta is not None:
        zs.append(delta / 0.25)
        factors.append({"label": "2Y yield change (1m)", "value": round(delta, 2), "unit": "pp", "score": to_score(delta / 0.25)})
    if currency in stances:
        z = STANCE[stances[currency]]
        zs.append(z)
        factors.append({"label": "Central bank stance", "value": stances[currency], "unit": "", "score": to_score(z)})
    ahead, now = value_at((expected or {}).get(currency, []), day, 30), levels.get(currency)
    if ahead is not None and now is not None:
        delta = ahead - now
        zs.append(delta / 0.25)
        factors.append({"label": "Expected rate change (3m)", "value": round(delta, 2), "unit": "pp", "score": to_score(delta / 0.25)})
    if not zs:
        return None, 0.0, factors
    return to_score(mean(clamp(z, -2, 2) for z in zs)), min(1.0, len(zs) / 4), factors


def risk_regime(equity: Points, vix: Points, gold: Points, day: date):
    """Risk-On / Neutral / Risk-Off from documented inputs. None without data."""
    signals, factors = [], []
    now, before = value_at(equity, day), value_at(equity, day - timedelta(days=30))
    if now is not None and before:
        pct = (now / before - 1) * 100
        signals.append(1 if pct > 2 else -1 if pct < -2 else 0)
        factors.append(f"Equity index 1-month change: {pct:+.1f}%")
    level = value_at(vix, day)
    if level is not None:
        signals.append(1 if level < 16 else -1 if level > 22 else 0)
        factors.append(f"Volatility index level: {level:.1f}")
    now, before = value_at(gold, day), value_at(gold, day - timedelta(days=30))
    if now is not None and before:
        pct = (now / before - 1) * 100
        signals.append(-1 if pct > 3 else 1 if pct < -3 else 0)
        factors.append(f"Gold (safe haven) 1-month change: {pct:+.1f}%")
    if not signals:
        return None, 0.0, factors
    total = sum(signals) / len(signals)
    return ("Risk-On" if total > 0.33 else "Risk-Off" if total < -0.33 else "Neutral"), total, factors


def sentiment_component(currency: str, regime: str | None, strength: float, cot: Points, day: date):
    zs, factors = [], []
    if regime is not None:
        z = CURRENCIES[currency]["beta"] * clamp(strength, -1, 1) * 1.5
        zs.append(z)
        factors.append({"label": f"Sensitivity to {regime} environment", "value": regime, "unit": "", "score": to_score(z)})
    history = [v for d, v in cot if day - timedelta(days=3 * 366) <= d <= day]
    # CFTC's USD series is the ICE Dollar Index future, not a broad USD
    # currency-futures position. Display it as context, but do not score it as
    # directly comparable to the seven individual currency futures.
    latest = value_at(cot, day, 14) if currency != "USD" else None
    if latest is not None and len(history) >= 26:
        z = zscore(history, latest)
        zs.append(z)
        factors.append({"label": "Speculative net positioning", "value": latest, "unit": "contracts", "score": to_score(z)})
    if not zs:
        return None, 0.0, factors
    return to_score(mean(clamp(z, -2, 2) for z in zs)), len(zs) / 2, factors


def economic_cycle(gdp_yoy: Points, day: date) -> str | None:
    values = [v for d, v in gdp_yoy if d <= day][-20:]
    if len(values) < 8:
        return None
    above, rising = values[-1] >= mean(values), values[-1] >= values[-2]
    if above:
        return "Expansion" if rising else "Peak"
    return "Trough" if rising else "Contraction"


def combine(components: dict[str, tuple[float | None, float]]):
    """components: name -> (score, coverage 0..1). Missing data is removed and the
    weights are renormalised. It is never replaced by a neutral 50."""
    coverage = round(sum(WEIGHTS[n] * cov for n, (s, cov) in components.items() if s is not None), 3)
    if coverage < MIN_COVERAGE:
        return None, coverage
    used = {n: s for n, (s, _) in components.items() if s is not None}
    total = sum(WEIGHTS[n] * s for n, s in used.items()) / sum(WEIGHTS[n] for n in used)
    return round(total, 1), coverage


def momentum(now: float | None, before: float | None) -> str | None:
    if now is None or before is None:
        return None
    return "Improving" if now - before > 5 else "Deteriorating" if before - now > 5 else "Stable"
