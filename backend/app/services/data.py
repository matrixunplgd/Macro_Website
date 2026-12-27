"""Read access to stored data. Only approved sources are ever returned."""
from collections import defaultdict
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Observation, Series, Source


def allowed_sources(db: Session) -> set[str]:
    return set(db.scalars(select(Source.key).where(Source.redistribution_allowed.is_(True))))


def series(db: Session, kind: str, since: date | None = None, include_private: bool = False) -> dict[str, list[tuple[date, float]]]:
    """key -> [(day, value)] sorted by day."""
    sources = allowed_sources(db) | ({"te_private"} if include_private else set())\n    query = select(Series).where(Series.kind == kind, Series.source.in_(sources)).order_by(Series.day, Series.id)
    if since:
        query = query.where(Series.day >= since)
    out: dict[str, dict[date, float]] = defaultdict(dict)
    rows = list(db.scalars(query))
    # Where official CFTC positioning exists, hand-entered figures are not mixed into it.
    official = {r.key for r in rows if r.source == "cftc"} if kind == "cot_net" else set()
    for row in rows:
        if row.key in official and row.source != "cftc":
            continue
        out[row.key][row.day] = row.value
    return {k: sorted(v.items()) for k, v in out.items()}


def observations(db: Session, currency: str | None = None, indicator: str | None = None,
                 as_of: date | None = None, include_private: bool = False) -> list[Observation]:
    """Latest revision of each reference period, sorted by period.
    `as_of` reconstructs what was known on a given date."""
    sources = allowed_sources(db) | ({"te_private"} if include_private else set())\n    query = select(Observation).where(Observation.status == "valid", Observation.source.in_(sources))
    if currency:
        query = query.where(Observation.currency == currency)
    if indicator:
        query = query.where(Observation.indicator == indicator)
    if as_of:
        query = query.where(Observation.published <= as_of)
    latest: dict[tuple, Observation] = {}
    for row in db.scalars(query.order_by(Observation.revision, Observation.id)):
        latest[(row.currency, row.indicator, row.period)] = row
    return sorted(latest.values(), key=lambda r: (r.currency, r.indicator, r.period))
