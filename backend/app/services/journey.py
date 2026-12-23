"""'My Journey': reading history, statistics, streak and personal knowledge map."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import (
    Activity, ActivityStep, DirectoryEntry,
    Article,
    Bookmark,
    Event,
    InterestScore,
    Reading,
    Relation,
    User,
)
from ..serializers import compact_article, iso_z
from .clock import app_now, app_today, utc_now_naive, week_start_of
from .activity import activity_query, public_activity, reader_settings
from .domains import CATEGORY_DOMAIN, DOMAIN_MAP, ENTITY_TYPES, domain_info

WEEKDAY_NAMES = ["一", "二", "三", "四", "五", "六", "日"]
ACTIVE_EVENTS = {"open", "read", "bookmark", "explore_related", "search", "like"}
READ_EVENT_TYPES = ("open", "read", "explore_related")


def _tz() -> ZoneInfo:
    try:
        return ZoneInfo(settings.app_timezone)
    except Exception:  # pragma: no cover
        return ZoneInfo("UTC")


def _app_date(dt: datetime) -> date:
    return dt.replace(tzinfo=timezone.utc).astimezone(_tz()).date()


def _day_start_utc(day: date) -> datetime:
    """Start of a local calendar day, expressed in naive UTC."""

    local = datetime.combine(day, time.min, tzinfo=_tz())
    return local.astimezone(timezone.utc).replace(tzinfo=None)


def _load_map(db: Session) -> dict[str, Article]:
    return {a.id: a for a in db.execute(select(Article)).scalars().all()}


def _reading_payload(article: Article, reading: Reading, *, bookmarked: bool) -> dict:
    return {
        "article": compact_article(article, bookmarked=bookmarked, read=True),
        "first_seen_at": iso_z(reading.first_seen_at),
        "last_seen_at": iso_z(reading.last_seen_at),
        "view_count": reading.view_count,
        "seconds_spent": reading.seconds_spent,
        "completed": reading.completed,
    }


def _streak(active_dates: set[date], today: date) -> int:
    if not active_dates:
        return 0
    cursor = today if today in active_dates else today - timedelta(days=1)
    streak = 0
    while cursor in active_dates:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def overview(db: Session, user: User) -> dict:
    today = app_today()
    articles = _load_map(db)
    readings = db.execute(select(Reading).where(Reading.user_id == user.id)).scalars().all()
    reading_map = {r.article_id: r for r in readings}
    bookmarks = (
        db.execute(
            select(Bookmark)
            .where(Bookmark.user_id == user.id)
            .order_by(Bookmark.created_at.desc())
        )
        .scalars()
        .all()
    )
    bookmark_ids = {b.article_id for b in bookmarks}

    last7 = [today - timedelta(days=i) for i in range(6, -1, -1)]
    last14 = [today - timedelta(days=i) for i in range(13, -1, -1)]
    window_start = _day_start_utc(today - timedelta(days=13))
    events = (
        db.execute(
            select(Event).where(Event.user_id == user.id, Event.timestamp >= window_start)
        )
        .scalars()
        .all()
    )
    opened_by_day: dict[date, set[str]] = defaultdict(set)
    active_dates: set[date] = set()
    for event in events:
        day = _app_date(event.timestamp)
        if event.event_type == "open" and event.item_id:
            opened_by_day[day].add(event.item_id)
        if event.event_type in ACTIVE_EVENTS:
            active_dates.add(day)
    for reading in readings:
        day = _app_date(reading.first_seen_at)
        active_dates.add(day)
        if day in last14 and not opened_by_day.get(day):
            opened_by_day[day].add(reading.article_id)

    week_readings = [
        r for r in readings if _app_date(r.last_seen_at) in set(last7)
    ]
    week_concepts = len(week_readings)
    week_domain_counter = Counter(
        articles[r.article_id].domain for r in week_readings if r.article_id in articles
    )
    week_domain_names = [
        DOMAIN_MAP[d]["name"] for d, _ in week_domain_counter.most_common() if d in DOMAIN_MAP
    ]
    if week_concepts == 0:
        sentence = "你的知识旅程还没有开始。从今天的一个词条出发吧。"
    else:
        names = week_domain_names[:3]
        if len(week_domain_names) > 3:
            names.append("等")
        joined = "、".join(names)
        sentence = (
            f"过去 7 天，你探索了 {week_concepts} 个知识概念，"
            f"涉及{joined} {len(week_domain_names)} 个领域。"
        )

    domain_counter = Counter(
        articles[r.article_id].domain for r in readings if r.article_id in articles
    )
    total_read = len(readings)
    domain_distribution = []
    for domain, count in domain_counter.most_common():
        info = domain_info(domain)
        domain_distribution.append(
            {
                "domain": domain,
                "name": info["name"],
                "color": info["color"],
                "count": count,
                "share": round(count / total_read, 4) if total_read else 0,
            }
        )

    week_activity = [
        {
            "date": d.isoformat(),
            "weekday": "周" + WEEKDAY_NAMES[d.weekday()],
            "short": WEEKDAY_NAMES[d.weekday()],
            "count": len(opened_by_day.get(d, set())),
            "active": d in active_dates,
            "is_today": d == today,
        }
        for d in last7
    ]
    checkin_days = [
        {
            "date": d.isoformat(),
            "weekday": WEEKDAY_NAMES[d.weekday()],
            "active": d in active_dates,
            "is_today": d == today,
        }
        for d in last14
    ]

    ordered = sorted(readings, key=lambda r: r.last_seen_at, reverse=True)
    recent = [
        _reading_payload(articles[r.article_id], r, bookmarked=r.article_id in bookmark_ids)
        for r in ordered
        if r.article_id in articles
    ][:8]
    path_readings = sorted(readings, key=lambda r: r.last_seen_at)[-14:]
    path = [
        {
            "id": r.article_id,
            "title": articles[r.article_id].title,
            "domain": articles[r.article_id].domain,
            "domain_name": domain_info(articles[r.article_id].domain)["name"],
            "domain_color": domain_info(articles[r.article_id].domain)["color"],
            "last_seen_at": iso_z(r.last_seen_at),
        }
        for r in path_readings
        if r.article_id in articles
    ]

    bookmark_payload = [
        {
            "article": compact_article(
                articles[b.article_id], bookmarked=True, read=b.article_id in reading_map
            ),
            "created_at": iso_z(b.created_at),
        }
        for b in bookmarks
        if b.article_id in articles
    ]

    # Personal knowledge map: only concepts the user has actually opened.
    map_readings = ordered[:40]
    map_ids = {r.article_id for r in map_readings if r.article_id in articles}
    nodes = [
        {
            "id": a_id,
            "title": articles[a_id].title,
            "domain": articles[a_id].domain,
            "domain_name": domain_info(articles[a_id].domain)["name"],
            "domain_color": domain_info(articles[a_id].domain)["color"],
            "entity_type": articles[a_id].entity_type,
            "entity_type_name": ENTITY_TYPES.get(articles[a_id].entity_type, {}).get("name", ""),
            "visits": reading_map[a_id].view_count if a_id in reading_map else 1,
            "bookmarked": a_id in bookmark_ids,
        }
        for a_id in map_ids
    ]
    edges = []
    if map_ids:
        for rel in db.execute(
            select(Relation).where(
                Relation.from_id.in_(map_ids), Relation.to_id.in_(map_ids)
            )
        ).scalars().all():
            edges.append(
                {
                    "source": rel.from_id,
                    "target": rel.to_id,
                    "type": rel.type,
                    "source_kind": rel.source,
                    "confidence": rel.confidence,
                }
            )

    interest_rows = (
        db.execute(
            select(InterestScore)
            .where(InterestScore.user_id == user.id)
            .order_by(InterestScore.share.desc())
            .limit(4)
        )
        .scalars()
        .all()
    )
    interest_top = [
        {
            "domain": row.domain,
            "name": domain_info(row.domain)["name"],
            "color": domain_info(row.domain)["color"],
            "share": row.share,
            "event_count": row.event_count,
        }
        for row in interest_rows
    ]

    total_days_active = len(
        {
            _app_date(r.last_seen_at)
            for r in readings
        }
    )
    week_start = week_start_of(today)
    return {
        "date": today.isoformat(),
        "sentence": sentence,
        "stats": {
            "total_concepts": total_read,
            "week_concepts": week_concepts,
            "total_bookmarks": len(bookmarks),
            "streak_days": _streak(active_dates, today),
            "active_days": total_days_active,
            "week_domains": len(week_domain_counter),
            "total_domains": len(domain_counter),
        },
        "week": {
            "start": week_start.isoformat(),
            "end": (week_start + timedelta(days=6)).isoformat(),
        },
        "week_activity": week_activity,
        "checkin_days": checkin_days,
        "domain_distribution": domain_distribution,
        "recent": recent,
        "path": path,
        "bookmarks": bookmark_payload,
        "interest_top": interest_top,
        "personal_map": {"nodes": nodes, "edges": edges},
    }


def history(db: Session, user: User, limit: int = 50, offset: int = 0) -> dict:
    articles = _load_map(db)
    total = (
        db.scalar(select(func.count()).select_from(Reading).where(Reading.user_id == user.id))
        or 0
    )
    readings = (
        db.execute(
            select(Reading)
            .where(Reading.user_id == user.id)
            .order_by(Reading.last_seen_at.desc())
            .offset(offset)
            .limit(limit)
        )
        .scalars()
        .all()
    )
    bookmark_ids = {
        b.article_id
        for b in db.execute(select(Bookmark).where(Bookmark.user_id == user.id)).scalars().all()
    }
    items = [
        _reading_payload(articles[r.article_id], r, bookmarked=r.article_id in bookmark_ids)
        for r in readings
        if r.article_id in articles
    ]
    return {"items": items, "total": total, "limit": limit, "offset": offset}


def delete_history_item(db: Session, user: User, article_id: str) -> bool:
    reading = db.get(Reading, (user.id, article_id))
    if reading is None:
        return False
    db.delete(reading)
    db.execute(
        delete(Event).where(
            Event.user_id == user.id,
            Event.item_id == article_id,
            Event.event_type.in_(READ_EVENT_TYPES),
        )
    )
    db.commit()
    return True


def clear_history(db: Session, user: User) -> int:
    count = (
        db.scalar(select(func.count()).select_from(Reading).where(Reading.user_id == user.id))
        or 0
    )
    db.execute(delete(Reading).where(Reading.user_id == user.id))
    db.execute(
        delete(Event).where(
            Event.user_id == user.id, Event.event_type.in_(READ_EVENT_TYPES)
        )
    )
    db.commit()
    return int(count)



def directory_overview(db: Session, user: User) -> dict:
    """Counts actual opens only. A bookmark, a read signal or a path edge isn't another view."""
    if not reader_settings(db, user.id)["history_enabled"]:
        return {"enabled": False}
    today = app_today()
    start = week_start_of(today)
    opens = activity_query(user.id).where(Activity.event_type == "open")
    recent = [public_activity(a) for a in db.scalars(opens.limit(50))]
    total = db.scalar(select(func.count(func.distinct(Activity.pageid))).where(
        Activity.user_id == user.id, Activity.event_type == "open"))
    days: list[set[int]] = [set() for _ in range(7)]
    # Newest explicit evidence wins. Older visits can fall back to a saved category.
    domains = {}
    weekly = opens.outerjoin(ActivityStep).with_only_columns(
        Activity.pageid, Activity.timestamp, ActivityStep.domain
    ).where(Activity.timestamp >= _day_start_utc(start),
            Activity.timestamp < _day_start_utc(today + timedelta(days=1)))
    for pid, stamp, domain in db.execute(weekly):
        days[(_app_date(stamp) - start).days].add(pid)
        if domain:
            domains.setdefault(pid, domain)
    unique = set().union(*days)
    for row in db.scalars(select(DirectoryEntry).where(DirectoryEntry.user_id == user.id)):
        if row.pageid in unique:
            domains.setdefault(row.pageid, CATEGORY_DOMAIN.get(row.snapshot.get("category"), "unknown"))
    distribution = Counter(domains.get(pid, "unknown") for pid in unique)
    edges = Counter((r["from_pageid"], r["pageid"]) for r in recent if r["from_pageid"])
    return {
        "enabled": True, "timezone": settings.app_timezone, "total": total, "recent": recent,
        "week": {"start": start.isoformat(), "days": [len(day) for day in days],
                 "count": len(unique), "domains": dict(distribution.most_common())},
        "edges": [{"from_pageid": a, "pageid": b, "count": n} for (a, b), n in edges.most_common()],
    }
