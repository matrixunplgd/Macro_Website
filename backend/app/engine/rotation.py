"""Relative rotation of the currencies against an equal-weighted basket.

An open approximation of a rotation graph, computed from daily exchange rates.
It is NOT the proprietary JdK formula and it does not feed any score.
"""
from datetime import date
from math import exp, log
from statistics import mean

from ..catalog import CURRENCIES

TREND = 20   # days: average the relative strength is compared with
SPEED = 8    # days: average the ratio is compared with
STEP = 4     # days between two points of a tail
SMOOTH = 10  # days: exponential smoothing that keeps the tails readable
TAIL = 8     # points per tail


def usd_values(fx: dict[str, list[tuple[date, float]]]) -> dict[str, dict[date, float]]:
    """Value of one unit of each currency in USD, from whichever way the pair is quoted."""
    out = {}
    for code in CURRENCIES:
        if code == "USD":
            continue
        if fx.get(code + "USD"):
            out[code] = {d: v for d, v in fx[code + "USD"] if v > 0}
        elif fx.get("USD" + code):
            out[code] = {d: 1 / v for d, v in fx["USD" + code] if v > 0}
    return out


def smooth(values: list[float]) -> list[float]:
    out, k = [values[0]], 2 / (SMOOTH + 1)
    for v in values[1:]:
        out.append(out[-1] + k * (v - out[-1]))
    return out


def rotation(fx: dict) -> dict:
    values = usd_values(fx)
    needed = TREND + SPEED + STEP * (TAIL - 1)
    if len(values) < len(CURRENCIES) - 1:
        return {"series": [], "reason": "Exchange rates are missing for some currencies."}
    days = sorted(set.intersection(*(set(v) for v in values.values())))
    if len(days) < needed:
        return {"series": [], "reason": f"{needed} days of exchange rates are needed; {len(days)} available."}

    logs = {c: [log(values[c][d]) for d in days] for c in values}
    logs["USD"] = [0.0] * len(days)
    basket = [mean(column) for column in zip(*logs.values())]

    series = []
    for code in CURRENCIES:
        strength = smooth([exp(v - b) for v, b in zip(logs[code], basket)])
        ratio = [100 * strength[i] / mean(strength[i - TREND + 1:i + 1]) for i in range(TREND - 1, len(days))]
        momentum = [100 + ratio[i] - mean(ratio[i - SPEED + 1:i + 1]) for i in range(SPEED - 1, len(ratio))]
        ratio, momentum = smooth(ratio[SPEED - 1:]), smooth(momentum)
        dates = days[TREND + SPEED - 2:]
        picks = range(len(dates) - 1 - STEP * (TAIL - 1), len(dates), STEP)
        series.append({"currency": code, "points": [
            {"day": dates[i], "ratio": round(ratio[i], 3), "momentum": round(momentum[i], 3)} for i in picks]})
    return {"series": series, "reason": None}
