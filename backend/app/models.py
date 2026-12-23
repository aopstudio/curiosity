"""SQLAlchemy ORM models for Curiosity."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def new_id(prefix: str = "") -> str:
    return f"{prefix}{uuid.uuid4().hex}"


def utcnow() -> datetime:
    """Naive UTC timestamp (SQLite-friendly, serialized with a trailing Z by the API)."""

    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("u_"))
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True, index=True)
    display_name: Mapped[str] = mapped_column(String(80), default="好奇者")
    password_hash: Mapped[str | None] = mapped_column(String(256), nullable=True)
    is_guest: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    preference: Mapped["Preference"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )


class Preference(Base):
    __tablename__ = "preferences"

    user_id: Mapped[str] = mapped_column(
        String(40), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    daily_count: Mapped[int] = mapped_column(Integer, default=6)
    interest_ratio: Mapped[float] = mapped_column(Float, default=0.5)
    cross_domain_ratio: Mapped[float] = mapped_column(Float, default=0.3)
    random_ratio: Mapped[float] = mapped_column(Float, default=0.2)
    seed_domains: Mapped[list] = mapped_column(JSON, default=list)
    excluded_domains: Mapped[list] = mapped_column(JSON, default=list)
    manual_weights: Mapped[dict] = mapped_column(JSON, default=dict)
    theme: Mapped[str] = mapped_column(String(16), default="auto")
    daily_reminder: Mapped[bool] = mapped_column(Boolean, default=False)
    reminder_time: Mapped[str] = mapped_column(String(5), default="09:00")
    weekly_digest: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    user: Mapped["User"] = relationship(back_populates="preference")


class Article(Base):
    __tablename__ = "articles"

    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    wikidata_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(200), index=True)
    title_en: Mapped[str | None] = mapped_column(String(240), nullable=True)
    description: Mapped[str] = mapped_column(String(400), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    source_name: Mapped[str] = mapped_column(String(120), default="Curiosity 编辑部")
    source_url: Mapped[str | None] = mapped_column(String(700), nullable=True)
    language: Mapped[str] = mapped_column(String(16), default="zh")
    domain: Mapped[str] = mapped_column(String(40), index=True)
    categories: Mapped[list] = mapped_column(JSON, default=list)
    tags: Mapped[list] = mapped_column(JSON, default=list)
    entity_type: Mapped[str] = mapped_column(String(32), default="concept")
    attributes: Mapped[list] = mapped_column(JSON, default=list)
    sections: Mapped[list] = mapped_column(JSON, default=list)
    quality: Mapped[float] = mapped_column(Float, default=0.8)
    quality_status: Mapped[str] = mapped_column(String(32), default="curated")
    featured: Mapped[bool] = mapped_column(Boolean, default=False)
    license_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    last_updated: Mapped[str] = mapped_column(String(32), default="2026-12-01")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Relation(Base):
    __tablename__ = "relations"
    __table_args__ = (
        UniqueConstraint("from_id", "to_id", "type", name="uq_relation_triple"),
        Index("ix_relation_from", "from_id"),
        Index("ix_relation_to", "to_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    from_id: Mapped[str] = mapped_column(
        String(120), ForeignKey("articles.id", ondelete="CASCADE"), index=True
    )
    to_id: Mapped[str] = mapped_column(
        String(120), ForeignKey("articles.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[str] = mapped_column(String(60))
    source: Mapped[str] = mapped_column(String(24), default="curated")
    confidence: Mapped[float] = mapped_column(Float, default=1.0)
    note: Mapped[str | None] = mapped_column(String(400), nullable=True)


class Bookmark(Base):
    __tablename__ = "bookmarks"

    user_id: Mapped[str] = mapped_column(
        String(40), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    article_id: Mapped[str] = mapped_column(
        String(120), ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Reading(Base):
    __tablename__ = "readings"

    user_id: Mapped[str] = mapped_column(
        String(40), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    article_id: Mapped[str] = mapped_column(
        String(120), ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True
    )
    first_seen_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    view_count: Mapped[int] = mapped_column(Integer, default=1)
    seconds_spent: Mapped[int] = mapped_column(Integer, default=0)
    completed: Mapped[bool] = mapped_column(Boolean, default=False)


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (Index("ix_events_user_time", "user_id", "timestamp"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(
        String(40), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    item_id: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(32), index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    source: Mapped[str | None] = mapped_column(String(32), nullable=True)
    session_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    meta: Mapped[dict] = mapped_column("meta", JSON, default=dict)


class InterestScore(Base):
    __tablename__ = "interest_scores"

    user_id: Mapped[str] = mapped_column(
        String(40), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    domain: Mapped[str] = mapped_column(String(40), primary_key=True)
    weight: Mapped[float] = mapped_column(Float, default=0.0)
    share: Mapped[float] = mapped_column(Float, default=0.0)
    event_count: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class DailyRecommendation(Base):
    __tablename__ = "daily_recommendations"
    __table_args__ = (
        UniqueConstraint("user_id", "date", "rank", name="uq_daily_user_date_rank"),
        Index("ix_daily_user_date", "user_id", "date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(
        String(40), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    date: Mapped[str] = mapped_column(String(10))
    article_id: Mapped[str] = mapped_column(
        String(120), ForeignKey("articles.id", ondelete="CASCADE")
    )
    kind: Mapped[str] = mapped_column(String(24), default="interest")
    rank: Mapped[int] = mapped_column(Integer, default=0)
    reason: Mapped[str] = mapped_column(String(400), default="")
    score: Mapped[float] = mapped_column(Float, default=0.0)
    feedback: Mapped[str | None] = mapped_column(String(16), nullable=True)
    generated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    seed: Mapped[int] = mapped_column(Integer, default=0)


class DirectoryEntry(Base):
    """Only explicit, private saves. No public article or history dependency."""
    __tablename__ = "directory_entries"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    pageid: Mapped[int] = mapped_column(Integer, primary_key=True)
    snapshot: Mapped[dict] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ReaderOptions(Base):
    """No row means no consent. A separate table keeps old preferences intact."""
    __tablename__ = "reader_options"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    history_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    history_version: Mapped[int] = mapped_column(Integer, default=0)
    retain_daily: Mapped[bool] = mapped_column(Boolean, default=False)


class Activity(Base):
    """Private navigation only. Never join a live Wikipedia ID to a legacy Article."""
    __tablename__ = "directory_activity"
    __table_args__ = (Index("ix_directory_activity_user_time", "user_id", "timestamp"),)

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    pageid: Mapped[int] = mapped_column(Integer)
    qid: Mapped[str | None] = mapped_column(String(20))
    source: Mapped[str] = mapped_column(String(16))
    from_pageid: Mapped[int | None] = mapped_column(Integer)
    event_type: Mapped[str] = mapped_column(String(12))
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ActivityStep(Base):
    """Optional lineage for an existing visit. Older databases keep their activity table."""
    __tablename__ = "directory_steps"
    __table_args__ = (
        ForeignKeyConstraint(["user_id", "event_id"], ["directory_activity.user_id", "directory_activity.id"],
                             ondelete="CASCADE"),
    )

    user_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    event_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    parent_id: Mapped[str | None] = mapped_column(String(32))
    domain: Mapped[str | None] = mapped_column(String(24))


class ReaderRule(Base):
    """An explicit private preference, independent of opt-in browsing history."""
    __tablename__ = "reader_rules"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    target: Mapped[str] = mapped_column(String(64), primary_key=True)
    action: Mapped[str] = mapped_column(String(16))


class DirectoryBatch(Base):
    """Opt-in, at most one day's page IDs and reason codes per account."""
    __tablename__ = "directory_daily"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    date: Mapped[str] = mapped_column(String(10), index=True)
    version: Mapped[str] = mapped_column(String(32))
    revision: Mapped[str] = mapped_column(String(32))
    items: Mapped[list] = mapped_column(JSON)


class ModelUsage(Base):
    """One counter per service day, shared by chat and embeddings."""
    __tablename__ = "model_usage"

    day: Mapped[str] = mapped_column(String(10), primary_key=True)
    calls: Mapped[int] = mapped_column(Integer)
