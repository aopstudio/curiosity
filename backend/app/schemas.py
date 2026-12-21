"""Pydantic request schemas."""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validate_email(value: str) -> str:
    value = value.strip().lower()
    if not _EMAIL_RE.match(value):
        raise ValueError("请输入有效的邮箱地址")
    return value


class GuestIn(BaseModel):
    name: str | None = Field(default=None, max_length=40)


class RegisterIn(BaseModel):
    email: str
    password: str = Field(min_length=8, max_length=128)
    display_name: str | None = Field(default=None, max_length=40)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return validate_email(v)


class LoginIn(BaseModel):
    email: str
    password: str

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return validate_email(v)


class UserPatch(BaseModel):
    display_name: str = Field(min_length=1, max_length=40)


class EventIn(BaseModel):
    event_type: str
    item_id: str | None = None
    source: str | None = Field(default=None, max_length=32)
    session_id: str | None = Field(default=None, max_length=64)
    metadata: dict[str, Any] = Field(default_factory=dict)


class FeedbackIn(BaseModel):
    article_id: str
    feedback: Literal["like", "skip", "save", "unsave"]
    date: str | None = None


class ProfilePatch(BaseModel):
    manual_weights: dict[str, float] | None = None
    seed_domains: list[str] | None = None
    excluded_domains: list[str] | None = None


class PreferencePatch(BaseModel):
    retain_daily: bool | None = Field(default=None, strict=True)
    history_enabled: bool | None = Field(default=None, strict=True)
    daily_count: int | None = Field(default=None, ge=3, le=12)
    interest_ratio: float | None = Field(default=None, ge=0, le=1)
    cross_domain_ratio: float | None = Field(default=None, ge=0, le=1)
    random_ratio: float | None = Field(default=None, ge=0, le=1)
    theme: Literal["auto", "light", "dark"] | None = None
    daily_reminder: bool | None = None
    reminder_time: str | None = None
    weekly_digest: bool | None = None

    @field_validator("reminder_time")
    @classmethod
    def check_time(cls, v: str | None) -> str | None:
        if v is None:
            return v
        if not re.match(r"^([01]\d|2[0-3]):[0-5]\d$", v):
            raise ValueError("时间格式应为 HH:MM")
        return v


class DBpediaPlaceholder(BaseModel):  # pragma: no cover - kept for forward compatibility
    pass
