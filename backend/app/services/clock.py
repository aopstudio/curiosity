"""Time helpers. Daily recommendations follow the app timezone (Asia/Shanghai)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from ..config import settings


def _tz() -> ZoneInfo:
    try:
        return ZoneInfo(settings.app_timezone)
    except Exception:  # pragma: no cover
        return ZoneInfo("UTC")


def app_now() -> datetime:
    return datetime.now(_tz())


def app_today() -> date:
    return app_now().date()


def utc_now_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def days_ago(dt: datetime, now: datetime | None = None) -> float:
    now = now or utc_now_naive()
    return max(0.0, (now - dt).total_seconds() / 86400)


def parse_iso_date(value: str) -> date | None:
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError):
        return None


def week_start_of(day: date) -> date:
    return day - timedelta(days=day.weekday())
