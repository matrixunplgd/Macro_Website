"""Macro brief: scores the eight central banks and ranks the widest divergences.

score (-5..+5) = guidance (-2..+2) + market pricing (-2..+2) + data (-1..+1)
  guidance: analyst reading of the latest statement
  pricing : basis points priced by end-2027 / 25, capped at +/-2
  data    : average of the inflation and labour signals (heating +1, cooling -1)
"""
from datetime import date

from ..catalog import PAIRS

WORD = {1: "heating up", -1: "cooling down", 0: "steady / mixed"}
STALE_DAYS = 14


def sign(x: float) -> int:
    return (x > 0) - (x < 0)


def inflation_signal(i: dict) -> int:
    if i.get("signal_override"):
        return 1 if i["signal_override"] == "heating" else -1
    moves = [i[k] - i[k + "_previous"] for k in ("headline", "core")
             if i.get(k) is not None and i.get(k + "_previous") is not None]
    return sign(sum(sign(m) for m in moves))


def labour_signal(l: dict) -> int:
    total = sign(l["jobs_added"]) if l.get("jobs_added") is not None else 0
    if l.get("unemployment_previous") is not None:
        total -= sign(round(l["unemployment"] - l["unemployment_previous"], 2))
    # The Swiss unadjusted rate rose for seasonal reasons; follow the adjusted one.
    if "adjusted rate unchanged" in (l.get("note") or ""):
        return 0
    return sign(total)


def score_bank(b: dict) -> dict:
    inflation, labour = inflation_signal(b["inflation"]), labour_signal(b["labour"])
    parts = {
        "guidance": b["guidance_score"],
        "pricing": round(max(-2, min(2, b["pricing_bps_2027"] / 25)), 1),
        "data": (inflation + labour) / 2,
    }
    return {**b, "inflation_state": WORD[inflation], "labour_state": WORD[labour], "parts": parts,
            "score": round(max(-5, min(5, sum(parts.values()))), 1)}


def build(raw: dict, today: date) -> dict:
    banks = [score_bank(b) for b in raw["banks"]]
    by_code = {b["currency"]: b for b in banks}

    ideas = []
    for pair in PAIRS:
        base, quote = by_code[pair[:3]], by_code[pair[3:]]
        gap = round(base["score"] - quote["score"], 1)
        high, low = (base, quote) if gap >= 0 else (quote, base)
        move = high["trend"] - low["trend"]
        upcoming = sorted((b["event"] for b in (high, low)
                           if b["event"] and b["event"]["date"] >= today.isoformat()), key=lambda e: e["date"])
        ideas.append({
            "pair": pair, "gap": abs(gap),
            "bias": "Bullish" if gap > 0 else "Bearish" if gap < 0 else "Neutral",
            "gap_trend": "Widening" if move > 0 else "Narrowing" if move < 0 else "Stable",
            "reason": (f"{high['bank']} ({high['score']:+.1f}: {high['guidance'].rstrip('.')}) is more hawkish than "
                       f"{low['bank']} ({low['score']:+.1f}: {low['guidance'].rstrip('.')})."),
            "event": upcoming[0] if upcoming else None,
        })
    ideas.sort(key=lambda i: (-i["gap"], i["pair"]))

    mood = dict(raw["mood"])
    if mood["regime"] == "Risk-Off":
        mood["message"] = (f"Safe havens in demand: {', '.join(mood['havens'])}. "
                           "Rate differentials matter much less right now.")
    else:
        mood["message"] = "No safe-haven demand assumed: rate expectations remain a relevant driver."

    age = (today - date.fromisoformat(raw["as_of"])).days
    return {"as_of": raw["as_of"], "stale": age > STALE_DAYS, "age_days": age,
            "pricing_source": raw["pricing_source"], "banks": banks, "mood": mood, "top_pairs": ideas[:3]}
