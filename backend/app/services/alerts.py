"""Alert creation and delivery (site, email, Telegram)."""
import logging
import smtplib
from email.message import EmailMessage

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Alert, Delivery, Token, User, WatchItem, utcnow

log = logging.getLogger("fxmi.alerts")

KINDS = ["new_setup", "setup_invalidated", "setup_expired", "score_change", "economic_release",
         "policy_change", "bias_change"]
CHANNELS = ["site", "email", "telegram"]


def raise_alert(db: Session, dedupe: str, kind: str, title: str, body: str = "",
                pair: str | None = None, score: float | None = None) -> None:
    if db.scalar(select(Alert.id).where(Alert.dedupe == dedupe)):
        return
    alert = Alert(dedupe=dedupe, kind=kind, title=title, body=body, pair=pair, score=score)
    db.add(alert)
    db.flush()
    watched = {(w.user_id, w.pair) for w in db.scalars(select(WatchItem))} if pair else set()
    for user in db.scalars(select(User)):
        prefs = user.preferences or {}
        channels = prefs.get("alerts", {}).get(kind, ["site"])
        setup_prefs = prefs.get("setups", {})
        if score is not None and score < setup_prefs.get("min_score", 0):
            continue
        if pair and setup_prefs.get("watchlist_only") and (user.id, pair) not in watched:
            continue
        for channel in channels:
            db.add(Delivery(alert_id=alert.id, user_id=user.id, channel=channel,
                            sent_at=utcnow() if channel == "site" else None))


def send_email(to: str, subject: str, body: str) -> bool:
    s = get_settings()
    if not s.smtp_host:
        log.warning("SMTP not configured. Email to %s | %s\n%s", to, subject, body)
        return False
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = s.smtp_from, to, subject
    message.set_content(body)
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as smtp:
        smtp.starttls()
        if s.smtp_user:
            smtp.login(s.smtp_user, s.smtp_password)
        smtp.send_message(message)
    return True


def telegram(method: str, **params) -> dict:
    token = get_settings().telegram_bot_token
    response = httpx.post(f"https://api.telegram.org/bot{token}/{method}", json=params, timeout=20)
    response.raise_for_status()
    return response.json()


def deliver_pending(db: Session) -> None:
    query = (select(Delivery, Alert, User).join(Alert, Alert.id == Delivery.alert_id)
             .join(User, User.id == Delivery.user_id)
             .where(Delivery.sent_at.is_(None), Delivery.attempts < 3))
    settings = get_settings()
    for delivery, alert, user in db.execute(query).all():
        text = f"{alert.title}\n{alert.body}\n\nNot financial advice. {settings.frontend_url}/alerts"
        try:
            if delivery.channel == "email" and settings.smtp_host and user.verified:
                send_email(user.email, f"[FX Macro] {alert.title}", text)
            elif delivery.channel == "telegram" and settings.telegram_bot_token and user.telegram_chat_id:
                telegram("sendMessage", chat_id=user.telegram_chat_id, text=text)
            else:
                continue
            delivery.sent_at = utcnow()
        except Exception as exc:  # never log the exception text: it can contain the bot token
            delivery.attempts += 1
            log.warning("Delivery %s failed (%s)", delivery.id, type(exc).__name__)
        db.commit()


def poll_telegram_links(db: Session, offset: int) -> int:
    """Link accounts when a user sends '/start CODE' to the bot."""
    from ..security import digest

    if not get_settings().telegram_bot_token:
        return offset
    for update in telegram("getUpdates", offset=offset, timeout=0).get("result", []):
        offset = update["update_id"] + 1
        message = update.get("message") or {}
        parts = (message.get("text") or "").split()
        if len(parts) != 2 or parts[0] != "/start" or message.get("chat", {}).get("type") != "private":
            continue
        token = db.get(Token, digest(parts[1]))
        if token and token.purpose == "telegram" and token.expires_at > utcnow():
            db.get(User, token.user_id).telegram_chat_id = str(message["chat"]["id"])
            db.delete(token)
    db.commit()
    return offset
