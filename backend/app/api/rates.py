"""Supplementary market-implied policy pricing, separate from the scoring model."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..services import data
from ..models import utcnow

router = APIRouter(tags=["rates"])


@router.get("/rate-pricing")
def rate_pricing(db: Session = Depends(get_db)):
    """Crowd odds from Polymarket; not OIS-derived probabilities."""
    kinds = ("pm_hike_prob", "pm_cut_prob", "pm_hold_prob", "pm_liquidity")
    series = {kind: data.series(db, kind) for kind in kinds}
    rows = []
    for currency in ("USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "NZD"):
        def latest(kind):
            points = series[kind].get(currency, [])
            return {"value": points[-1][1], "day": points[-1][0]} if points else None
        rows.append({"currency": currency, "hike_probability": latest("pm_hike_prob"),
                     "cut_probability": latest("pm_cut_prob"), "hold_probability": latest("pm_hold_prob"),
                     "liquidity": latest("pm_liquidity")})
    return {"as_of": utcnow(), "method": "Polymarket outcome prices; crowd prediction market, not OIS",
            "rows": rows, "coverage": sum(bool(r["hike_probability"] or r["cut_probability"] or r["hold_probability"]) for r in rows),
            "source": "https://polymarket.com/economy", "note": "Missing values mean no suitable active market was found; they are not zero."}
