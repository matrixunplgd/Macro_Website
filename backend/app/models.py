from datetime import date, datetime, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, TypeDecorator, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UTC(TypeDecorator):
    """Always store and return timezone-aware UTC (SQLite drops the zone)."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else value.astimezone(timezone.utc)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


class Source(Base):
    __tablename__ = "sources"
    key: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    terms_url: Mapped[str] = mapped_column(String(300), default="")
    redistribution_allowed: Mapped[bool] = mapped_column(default=False)
    checked_on: Mapped[date | None]
    last_success: Mapped[datetime | None] = mapped_column(UTC)
    last_error: Mapped[str | None] = mapped_column(Text)


class Observation(Base):
    """One publication of one indicator. Revisions add rows, never overwrite."""

    __tablename__ = "observations"
    __table_args__ = (UniqueConstraint("currency", "indicator", "period", "revision", "source"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    currency: Mapped[str] = mapped_column(String(3), index=True)
    indicator: Mapped[str] = mapped_column(String(32), index=True)
    period: Mapped[date]  # reference period measured
    published: Mapped[date]  # date the value was released
    value: Mapped[float]
    consensus: Mapped[float | None]
    revision: Mapped[int] = mapped_column(default=0)
    source: Mapped[str] = mapped_column(ForeignKey("sources.key"))
    collected_at: Mapped[datetime] = mapped_column(UTC, default=utcnow)
    status: Mapped[str] = mapped_column(String(16), default="valid")


class Series(Base):
    """Daily numeric series: fx, yield_2y, yield_10y, policy_rate, expected_rate,
    equity, vix, gold, cot_net. `key` is a currency, a pair or GLOBAL."""

    __tablename__ = "series"
    __table_args__ = (UniqueConstraint("kind", "key", "day", "source"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), index=True)
    key: Mapped[str] = mapped_column(String(8), index=True)
    day: Mapped[date] = mapped_column(index=True)
    value: Mapped[float]
    source: Mapped[str] = mapped_column(ForeignKey("sources.key"))
    collected_at: Mapped[datetime] = mapped_column(UTC, default=utcnow)


class CotReport(Base):
    """One CFTC weekly report per currency. Corrections are new revisions."""

    __tablename__ = "cot_reports"
    __table_args__ = (UniqueConstraint("currency", "report_date", "revision"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    currency: Mapped[str] = mapped_column(String(3), index=True)
    report_date: Mapped[date]
    available_date: Mapped[date]
    date_estimated: Mapped[bool]
    long: Mapped[int]
    short: Mapped[int]
    open_interest: Mapped[int]
    revision: Mapped[int] = mapped_column(default=0)
    collected_at: Mapped[datetime] = mapped_column(UTC, default=utcnow)


class BankUpdate(Base):
    __tablename__ = "bank_updates"
    __table_args__ = (UniqueConstraint("currency", "day"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    currency: Mapped[str] = mapped_column(String(3), index=True)
    day: Mapped[date]
    stance: Mapped[str] = mapped_column(String(10))  # Hawkish | Neutral | Dovish
    statement: Mapped[str] = mapped_column(Text, default="")
    statement_url: Mapped[str] = mapped_column(String(400), default="")
    outlook: Mapped[str] = mapped_column(Text, default="")
    next_meeting: Mapped[date | None]
    source: Mapped[str] = mapped_column(ForeignKey("sources.key"))


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (UniqueConstraint("currency", "at", "title"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    currency: Mapped[str] = mapped_column(String(3), index=True)
    at: Mapped[datetime] = mapped_column(UTC, index=True)
    title: Mapped[str] = mapped_column(String(160))
    importance: Mapped[str] = mapped_column(String(6))  # high | medium | low
    category: Mapped[str] = mapped_column(String(16), default="other")  # rate | cpi | jobs | gdp | other
    actual: Mapped[float | None]
    forecast: Mapped[float | None]
    previous: Mapped[float | None]
    source: Mapped[str] = mapped_column(ForeignKey("sources.key"))


class CurrencyScore(Base):
    __tablename__ = "currency_scores"
    __table_args__ = (UniqueConstraint("day", "currency"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[date] = mapped_column(index=True)
    currency: Mapped[str] = mapped_column(String(3))
    total: Mapped[float | None]
    macro: Mapped[float | None]
    monetary: Mapped[float | None]
    sentiment: Mapped[float | None]
    coverage: Mapped[float]
    momentum: Mapped[str | None] = mapped_column(String(16))
    cycle: Mapped[str | None] = mapped_column(String(16))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    model_version: Mapped[str] = mapped_column(String(16))


class PairScore(Base):
    __tablename__ = "pair_scores"
    __table_args__ = (UniqueConstraint("day", "pair"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[date] = mapped_column(index=True)
    pair: Mapped[str] = mapped_column(String(6))
    differential: Mapped[float | None]
    direction: Mapped[str] = mapped_column(String(20))
    fundamental: Mapped[float | None]
    adjusted: Mapped[float | None]
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    model_version: Mapped[str] = mapped_column(String(16))


class Setup(Base):
    __tablename__ = "setups"
    id: Mapped[int] = mapped_column(primary_key=True)
    pair: Mapped[str] = mapped_column(String(6), index=True)
    direction: Mapped[str] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(16), index=True)
    adjusted: Mapped[float]
    fundamental: Mapped[float]
    session: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(UTC)
    expires_at: Mapped[datetime] = mapped_column(UTC)
    closed_at: Mapped[datetime | None] = mapped_column(UTC)
    snapshot: Mapped[dict] = mapped_column(JSON)  # frozen at creation, never edited
    entry_price: Mapped[float | None]
    exit_price: Mapped[float | None]
    result: Mapped[str | None] = mapped_column(String(12))  # Successful | Failed | Flat
    reentry_allowed: Mapped[bool] = mapped_column(default=False)
    demo: Mapped[bool] = mapped_column(default=False)


class SetupEvent(Base):
    __tablename__ = "setup_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    setup_id: Mapped[int] = mapped_column(ForeignKey("setups.id"), index=True)
    at: Mapped[datetime] = mapped_column(UTC, default=utcnow)
    status: Mapped[str] = mapped_column(String(16))
    note: Mapped[str] = mapped_column(Text, default="")


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(80), default="")
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(8), default="user")
    verified: Mapped[bool] = mapped_column(default=False)
    preferences: Mapped[dict] = mapped_column(JSON, default=dict)
    telegram_chat_id: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(UTC, default=utcnow)


class Token(Base):
    """Sessions, email verification, password reset, Telegram linking.
    Only the SHA-256 of the token is stored."""

    __tablename__ = "tokens"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(10))
    expires_at: Mapped[datetime] = mapped_column(UTC)


class WatchItem(Base):
    __tablename__ = "watch_items"
    __table_args__ = (UniqueConstraint("user_id", "pair"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    pair: Mapped[str] = mapped_column(String(6))


class SavedAnalysis(Base):
    __tablename__ = "saved_analyses"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    pair: Mapped[str] = mapped_column(String(6))
    saved_at: Mapped[datetime] = mapped_column(UTC, default=utcnow)
    snapshot: Mapped[dict] = mapped_column(JSON)


class Alert(Base):
    """A market event worth notifying. `dedupe` prevents duplicates."""

    __tablename__ = "alerts"
    id: Mapped[int] = mapped_column(primary_key=True)
    dedupe: Mapped[str] = mapped_column(String(160), unique=True)
    kind: Mapped[str] = mapped_column(String(24))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text, default="")
    pair: Mapped[str | None] = mapped_column(String(6))
    score: Mapped[float | None]
    created_at: Mapped[datetime] = mapped_column(UTC, default=utcnow, index=True)


class Delivery(Base):
    __tablename__ = "deliveries"
    __table_args__ = (UniqueConstraint("alert_id", "user_id", "channel"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    channel: Mapped[str] = mapped_column(String(10))  # site | email | telegram
    sent_at: Mapped[datetime | None] = mapped_column(UTC)
    read_at: Mapped[datetime | None] = mapped_column(UTC)
    attempts: Mapped[int] = mapped_column(default=0)
