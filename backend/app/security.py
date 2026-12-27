import hashlib
import secrets
import time
from collections import defaultdict, deque
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error, InvalidHashError
from fastapi import Cookie, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .db import get_db
from .models import Token, User, utcnow

COOKIE = "fxmi_session"
hasher = PasswordHasher()
DUMMY_HASH = hasher.hash("timing-equaliser")


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def check_password(password_hash: str, password: str) -> bool:
    try:
        return hasher.verify(password_hash, password)
    except (Argon2Error, InvalidHashError):
        return False


def issue_token(db: Session, user: User, purpose: str, lifetime: timedelta) -> str:
    token = secrets.token_urlsafe(32)
    db.add(Token(digest=digest(token), user_id=user.id, purpose=purpose, expires_at=utcnow() + lifetime))
    return token


def consume_token(db: Session, token: str, purpose: str) -> User:
    row = db.get(Token, digest(token))
    if row is None or row.purpose != purpose or row.expires_at < utcnow():
        raise HTTPException(400, "This link is invalid or has expired")
    user = db.get(User, row.user_id)
    db.delete(row)
    return user


def optional_user(db: Session = Depends(get_db), fxmi_session: str | None = Cookie(None)) -> User | None:
    if not fxmi_session:
        return None
    row = db.get(Token, digest(fxmi_session))
    if row is None or row.purpose != "session" or row.expires_at < utcnow():
        return None
    return db.get(User, row.user_id)


def current_user(user: User | None = Depends(optional_user)) -> User:
    if user is None:
        raise HTTPException(401, "Sign in required")
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Administrator only")
    return user


_hits: dict[str, deque] = defaultdict(deque)


def throttle(key: str, limit: int, window: int) -> None:
    now, hits = time.monotonic(), _hits[key]
    while hits and now - hits[0] > window:
        hits.popleft()
    if len(hits) >= limit:
        raise HTTPException(429, "Too many attempts. Try again later.")
    hits.append(now)


def rate_limit(limit: int, window: int):
    """Per-address limiter. Behind the Next.js proxy the address is shared, so the
    ceiling is high; sensitive routes also throttle per email."""
    def dependency(request: Request):
        throttle(f"{request.url.path}:{request.client.host if request.client else '?'}", limit, window)
    return dependency
