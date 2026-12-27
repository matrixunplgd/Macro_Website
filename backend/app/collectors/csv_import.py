"""CSV import for data without an automated connector.

All rows are validated first; a single invalid row rejects the whole file.
"""
import csv
import io
import math
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..catalog import CURRENCIES, INDICATORS, PAIRS
from ..models import BankUpdate, Event
from . import save_observation, save_series
from .paste_import import has_demo

COLUMNS = {
    "observations": ["currency", "indicator", "period", "published", "value", "consensus"],
    "series": ["kind", "key", "day", "value"],
    "events": ["currency", "at_utc", "title", "importance", "category", "actual", "forecast", "previous"],
    "bank_updates": ["currency", "day", "stance", "statement", "statement_url", "outlook", "next_meeting"],
}
KINDS = {"yield_2y", "yield_10y", "policy_rate", "expected_rate", "equity", "vix", "gold", "cot_net", "fx"}


def number(text: str | None, required=True) -> float | None:
    if not text:
        if required:
            raise ValueError("missing number")
        return None
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("number must be finite")
    return value


def one_of(value: str, allowed) -> str:
    if value not in allowed:
        raise ValueError(f"'{value}' is not one of {sorted(allowed)}")
    return value


def parse_row(table: str, r: dict) -> dict:
    if table == "observations":
        out = {"currency": one_of(r["currency"], CURRENCIES), "indicator": one_of(r["indicator"], INDICATORS),
               "period": date.fromisoformat(r["period"]), "published": date.fromisoformat(r["published"]),
               "value": number(r["value"]), "consensus": number(r.get("consensus"), False)}
        if out["published"] < out["period"]:
            raise ValueError("published date is before the reference period")
        return out
    if table == "series":
        kind = one_of(r["kind"], KINDS)
        keys = PAIRS if kind == "fx" else {"GLOBAL"} if kind in ("equity", "vix", "gold") else CURRENCIES
        return {"kind": kind, "key": one_of(r["key"], keys), "day": date.fromisoformat(r["day"]), "value": number(r["value"])}
    if table == "events":
        at = datetime.fromisoformat(r["at_utc"].replace("Z", "+00:00"))
        return {"currency": one_of(r["currency"], CURRENCIES),
                "at": at.replace(tzinfo=timezone.utc) if at.tzinfo is None else at,
                "title": r["title"][:160], "importance": one_of(r["importance"], {"high", "medium", "low"}),
                "category": one_of(r.get("category") or "other", {"rate", "cpi", "jobs", "gdp", "other"}),
                "actual": number(r.get("actual"), False), "forecast": number(r.get("forecast"), False),
                "previous": number(r.get("previous"), False)}
    url = r.get("statement_url") or ""
    if url and not url.startswith(("https://", "http://")):
        raise ValueError("statement_url must be a web address")
    return {"currency": one_of(r["currency"], CURRENCIES), "day": date.fromisoformat(r["day"]),
            "stance": one_of(r["stance"], {"Hawkish", "Neutral", "Dovish"}), "statement": r.get("statement") or "",
            "statement_url": url[:400], "outlook": r.get("outlook") or "",
            "next_meeting": date.fromisoformat(r["next_meeting"]) if r.get("next_meeting") else None}


def import_csv(db: Session, table: str, text: str, source: str = "manual") -> int:
    one_of(table, COLUMNS)
    if source != "demo" and has_demo(db):
        raise ValueError("This database holds fictional demo data. Start from an empty database before importing real figures.")
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    parsed, errors = [], []
    for line, raw in enumerate(reader, start=2):
        try:
            parsed.append(parse_row(table, {k: (v or "").strip() for k, v in raw.items() if k}))
        except (ValueError, KeyError) as exc:
            errors.append(f"line {line}: {exc}")
    if errors:
        raise ValueError("; ".join(errors[:10]))
    if table == "observations":
        for row in sorted(parsed, key=lambda x: x["published"]):
            save_observation(db, source=source, **row)
    elif table == "series":
        save_series(db, [(r["kind"], r["key"], r["day"], r["value"]) for r in parsed], source)
    else:
        model, keys = (Event, ("currency", "at", "title")) if table == "events" else (BankUpdate, ("currency", "day"))
        for row in parsed:
            found = db.scalar(select(model).filter_by(**{k: row[k] for k in keys}))
            if found is None:
                db.add(model(**row, source=source))
            else:
                for key, value in row.items():
                    setattr(found, key, value)
                found.source = source
            db.flush()
    db.commit()
    return len(parsed)
