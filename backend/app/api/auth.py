from datetime import timedelta

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import Token, User
from ..security import (COOKIE, DUMMY_HASH, check_password, consume_token, digest, hasher, issue_token,
                        optional_user, rate_limit, throttle)
from ..services.alerts import send_email

router = APIRouter(prefix="/auth", tags=["auth"])
limited = Depends(rate_limit(200, 300))


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)


class SignUp(Credentials):
    name: str = Field("", max_length=80)


class Login(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class Email(BaseModel):
    email: EmailStr


class TokenBody(BaseModel):
    token: str = Field(max_length=100)


class Reset(TokenBody):
    password: str = Field(min_length=10, max_length=128)


def public(user: User) -> dict:
    return {"email": user.email, "name": user.name, "role": user.role, "verified": user.verified}


@router.post("/signup", dependencies=[limited])
def signup(body: SignUp, db: Session = Depends(get_db)):
    settings = get_settings()
    email = body.email.lower()
    needs_verification = bool(settings.smtp_host)
    if db.scalar(select(User.id).where(User.email == email)):
        if needs_verification:  # do not reveal that the address exists
            send_email(email, "You already have an account", f"Sign in or reset your password: {settings.frontend_url}/login")
            return {"verification_required": True}
        raise HTTPException(409, "An account already exists for this email")
    user = User(email=email, name=body.name, password_hash=hasher.hash(body.password), verified=not needs_verification)
    db.add(user)
    db.flush()
    if needs_verification:
        token = issue_token(db, user, "verify", timedelta(days=1))
        send_email(email, "Confirm your account", f"{settings.frontend_url}/verify?token={token}")
    db.commit()
    return {"verification_required": needs_verification}


@router.post("/verify", dependencies=[limited])
def verify(body: TokenBody, db: Session = Depends(get_db)):
    consume_token(db, body.token, "verify").verified = True
    db.commit()
    return {"ok": True}


@router.post("/login", dependencies=[limited])
def login(body: Login, response: Response, db: Session = Depends(get_db)):
    throttle(f"login:{body.email.lower()}", 10, 300)
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not check_password(user.password_hash if user else DUMMY_HASH, body.password) or user is None:
        raise HTTPException(401, "Wrong email or password")
    if not user.verified:
        raise HTTPException(403, "Confirm your email address first")
    settings = get_settings()
    token = issue_token(db, user, "session", timedelta(days=settings.session_days))
    db.commit()
    response.set_cookie(COOKIE, token, max_age=settings.session_days * 86400, httponly=True,
                        secure=settings.cookie_secure, samesite="lax")
    return public(user)


@router.post("/logout")
def logout(response: Response, db: Session = Depends(get_db), fxmi_session: str | None = Cookie(None)):
    if fxmi_session:
        db.execute(delete(Token).where(Token.digest == digest(fxmi_session)))
        db.commit()
    response.delete_cookie(COOKIE)
    return {"ok": True}


@router.get("/me")
def me(user: User | None = Depends(optional_user)):
    return {"user": public(user) if user else None}


@router.post("/forgot", dependencies=[limited])
def forgot(body: Email, db: Session = Depends(get_db)):
    throttle(f"forgot:{body.email.lower()}", 3, 900)
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user:
        token = issue_token(db, user, "reset", timedelta(hours=1))
        db.commit()
        send_email(user.email, "Reset your password", f"{get_settings().frontend_url}/reset?token={token}")
    return {"ok": True}


@router.post("/reset", dependencies=[limited])
def reset(body: Reset, db: Session = Depends(get_db)):
    user = consume_token(db, body.token, "reset")
    user.password_hash, user.verified = hasher.hash(body.password), True
    db.execute(delete(Token).where(Token.user_id == user.id, Token.purpose.in_(["session", "reset"])))
    db.commit()
    return {"ok": True}
