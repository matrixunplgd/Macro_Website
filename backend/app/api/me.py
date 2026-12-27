"""Personal data (always filtered by the signed-in user) and admin actions."""
import secrets
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..catalog import PAIRS
from ..collectors import paste_import
from ..collectors.csv_import import COLUMNS, import_csv
from ..db import get_db
from ..engine import scanner
from ..models import Alert, Delivery, SavedAnalysis, Setup, Source, Token, User, WatchItem, utcnow
from ..security import admin_user, check_password, current_user, hasher, issue_token
from ..services import pipeline
from ..services.alerts import CHANNELS, KINDS
from .market import latest_pairs, pair_detail

router = APIRouter()


def check_pair(pair: str) -> str:
    if pair not in PAIRS:
        raise HTTPException(404, "Unknown pair")
    return pair


@router.get("/me/watchlist")
def watchlist(db: Session = Depends(get_db), user: User = Depends(current_user)):
    mine = set(db.scalars(select(WatchItem.pair).where(WatchItem.user_id == user.id)))
    active = set(db.scalars(select(Setup.pair).where(Setup.status == "Active")))

    def item(r):
        d = r.details
        if r.pair in active:
            reason = "Active setup"
        elif r.adjusted is None:
            reason = "Insufficient data"
        elif r.direction == "Neutral":
            reason = f"Score gap below {scanner.DIRECTION_GAP} points"
        elif r.adjusted < scanner.ENTRY_SCORE:
            parts = [f"score {r.adjusted:.0f} is below {scanner.ENTRY_SCORE}"]
            if d.get("event_penalty"):
                parts.append(f"event risk penalty -{d['event_penalty']}")
            if d.get("coherence_penalty"):
                parts.append("monetary policy disagrees")
            reason = ", ".join(parts).capitalize()
        else:
            reason = "Waiting for London or New York session, or for re-entry confirmation"
        return {"pair": r.pair, "direction": r.direction, "score": r.adjusted,
                "distance": None if r.adjusted is None else round(max(0, scanner.ENTRY_SCORE - r.adjusted), 1),
                "updated": r.day, "events": d.get("risks", []), "reason": reason, "mine": r.pair in mine}

    items = [item(r) for r in latest_pairs(db)]
    below = sorted((i for i in items if i["pair"] not in active and (i["score"] or 0) < scanner.ENTRY_SCORE),
                   key=lambda i: -(i["score"] or 0))
    return {"mine": [i for i in items if i["mine"]], "below": below, "pairs": PAIRS}


@router.put("/me/watchlist/{pair}")
def watch(pair: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    check_pair(pair)
    if not db.scalar(select(WatchItem.id).where(WatchItem.user_id == user.id, WatchItem.pair == pair)):
        db.add(WatchItem(user_id=user.id, pair=pair))
        db.commit()
    return {"ok": True}


@router.delete("/me/watchlist/{pair}")
def unwatch(pair: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    db.execute(delete(WatchItem).where(WatchItem.user_id == user.id, WatchItem.pair == check_pair(pair)))
    db.commit()
    return {"ok": True}


@router.get("/me/saved")
def saved(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(SavedAnalysis).where(SavedAnalysis.user_id == user.id).order_by(SavedAnalysis.saved_at.desc()))
    return [{"id": r.id, "pair": r.pair, "saved_at": r.saved_at, "direction": r.snapshot.get("direction"),
             "differential": r.snapshot.get("differential")} for r in rows]


@router.post("/me/saved/{pair}")
def save_analysis(pair: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    d = pair_detail(db, check_pair(pair))
    db.add(SavedAnalysis(user_id=user.id, pair=pair,
                         snapshot={k: d.get(k) for k in ("direction", "differential", "adjusted", "positive", "negative")}))
    db.commit()
    return {"ok": True}


@router.delete("/me/saved/{item_id}")
def delete_saved(item_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    db.execute(delete(SavedAnalysis).where(SavedAnalysis.id == item_id, SavedAnalysis.user_id == user.id))
    db.commit()
    return {"ok": True}


@router.get("/me/alerts")
def alerts(db: Session = Depends(get_db), user: User = Depends(current_user)):
    query = (select(Delivery, Alert).join(Alert, Alert.id == Delivery.alert_id)
             .where(Delivery.user_id == user.id, Delivery.channel == "site")
             .order_by(Alert.created_at.desc()).limit(100))
    return [{"id": d.id, "kind": a.kind, "title": a.title, "body": a.body, "pair": a.pair,
             "at": a.created_at, "read": d.read_at is not None} for d, a in db.execute(query).all()]


@router.post("/me/alerts/read")
def mark_read(db: Session = Depends(get_db), user: User = Depends(current_user)):
    for d in db.scalars(select(Delivery).where(Delivery.user_id == user.id, Delivery.read_at.is_(None))):
        d.read_at = utcnow()
    db.commit()
    return {"ok": True}


AlertKind = Literal["new_setup", "setup_invalidated", "setup_expired", "score_change", "economic_release", "policy_change", "bias_change"]
Channel = Literal["site", "email", "telegram"]


class SetupPrefs(BaseModel):
    min_score: int = Field(0, ge=0, le=100)
    watchlist_only: bool = False


class DashboardPrefs(BaseModel):
    hidden: list[Literal["setups", "events", "policy", "yields", "bias"]] = []


class Preferences(BaseModel):
    alerts: dict[AlertKind, list[Channel]] = {}
    setups: SetupPrefs = SetupPrefs()
    dashboard: DashboardPrefs = DashboardPrefs()


class Profile(BaseModel):
    name: str = Field(max_length=80)


class PasswordChange(BaseModel):
    current: str = Field(max_length=128)
    new: str = Field(min_length=10, max_length=128)


@router.get("/me/settings")
def settings(user: User = Depends(current_user)):
    prefs = Preferences(**(user.preferences or {}))
    prefs.alerts = {k: prefs.alerts.get(k, ["site"]) for k in KINDS}
    return {"name": user.name, "email": user.email, "preferences": prefs.model_dump(),
            "telegram_linked": bool(user.telegram_chat_id), "kinds": KINDS, "channels": CHANNELS}


@router.put("/me/settings")
def update_settings(body: Preferences, db: Session = Depends(get_db), user: User = Depends(current_user)):
    db.get(User, user.id).preferences = body.model_dump()
    db.commit()
    return {"ok": True}


@router.put("/me/profile")
def update_profile(body: Profile, db: Session = Depends(get_db), user: User = Depends(current_user)):
    db.get(User, user.id).name = body.name
    db.commit()
    return {"ok": True}


@router.put("/me/password")
def change_password(body: PasswordChange, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if not check_password(user.password_hash, body.current):
        raise HTTPException(400, "Current password is wrong")
    db.get(User, user.id).password_hash = hasher.hash(body.new)
    db.commit()
    return {"ok": True}


@router.post("/me/telegram")
def telegram_code(db: Session = Depends(get_db), user: User = Depends(current_user)):
    db.execute(delete(Token).where(Token.user_id == user.id, Token.purpose == "telegram"))
    code = issue_token(db, user, "telegram", timedelta(minutes=15))
    db.commit()
    return {"command": f"/start {code}"}


@router.delete("/me/account")
def delete_account(db: Session = Depends(get_db), user: User = Depends(current_user)):
    for model in (Token, WatchItem, SavedAnalysis, Delivery):
        db.execute(delete(model).where(model.user_id == user.id))
    db.execute(delete(User).where(User.id == user.id))
    db.commit()
    return {"ok": True}


# --- Administration ---------------------------------------------------------------
@router.post("/admin/setups/{setup_id}/{action}")
def review_setup(setup_id: int, action: Literal["approve", "reject", "allow-reentry"],
                 db: Session = Depends(get_db), _: User = Depends(admin_user)):
    setup = db.get(Setup, setup_id)
    if setup is None:
        raise HTTPException(404, "Setup not found")
    if action == "allow-reentry":
        if setup.status in ("Active", "Pending review"):
            raise HTTPException(409, "Setup is still open")
        setup.reentry_allowed = True
    elif setup.status != "Pending review":
        raise HTTPException(409, "Setup is not waiting for review")
    elif action == "approve":
        pipeline.set_status(db, setup, "Active", "Approved manually", utcnow())
        setup.created_at = utcnow()  # price tracking starts at publication
        setup.expires_at = scanner.expiry(utcnow())
        pipeline.announce(db, setup)
    else:
        pipeline.set_status(db, setup, "Rejected", "Rejected at review", utcnow())
    db.commit()
    return {"ok": True}


@router.post("/admin/import/{table}")
async def upload(table: str, file: UploadFile = File(...), db: Session = Depends(get_db), _: User = Depends(admin_user)):
    if table not in COLUMNS:
        raise HTTPException(404, "Unknown table")
    raw = await file.read(5_000_001)
    if len(raw) > 5_000_000:
        raise HTTPException(413, "File is larger than 5 MB")
    try:
        count = import_csv(db, table, raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        db.rollback()
        raise HTTPException(422, str(exc))
    return {"imported": count, "approved": db.get(Source, "manual").redistribution_allowed}


class Paste(BaseModel):
    currency: str = Field(max_length=3)
    text: str = Field(max_length=200_000)
    save: bool = False


@router.post("/admin/paste")
def paste(body: Paste, db: Session = Depends(get_db), _: User = Depends(admin_user)):
    """Preview a hand-copied indicator table, then store it when `save` is true."""
    try:
        rows = paste_import.parse(body.currency, body.text)
        saved = paste_import.save(db, body.currency, rows, utcnow().date()) if body.save else 0
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc))
    source = db.get(Source, paste_import.SOURCE)
    return {"rows": rows, "saved": saved, "demo": paste_import.has_demo(db),
            "approved": bool(source and source.redistribution_allowed)}


@router.post("/admin/recalculate")
def recalculate(db: Session = Depends(get_db), _: User = Depends(admin_user)):
    pipeline.run(db)
    return {"ok": True}


class SourceApproval(BaseModel):
    approved: bool


@router.post("/admin/sources/{key}/approval")
def set_source_approval(key: str, body: SourceApproval, db: Session = Depends(get_db),
                        _: User = Depends(admin_user)):
    """Change publication eligibility after an administrator has reviewed source terms."""
    source = db.get(Source, key)
    if source is None:
        raise HTTPException(404, "Unknown data source")
    if key == "te_private" and body.approved:
        raise HTTPException(403, "Trading Economics pasted data is private-use only and cannot be published to visitors.")
    source.redistribution_allowed = body.approved
    source.checked_on = utcnow().date()
    db.commit()
    pipeline.run(db)
    return {"key": source.key, "approved": source.redistribution_allowed, "checked_on": source.checked_on}
