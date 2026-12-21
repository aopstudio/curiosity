"""Behaviour event recording. Every interaction flows through here."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Article, Bookmark, DailyRecommendation, Event, Reading, User, utcnow
from ..schemas import EventIn
from ..serializers import event_public
from ..services.clock import app_today
from ..services.domains import EVENT_TYPES
from ..services.interest import compute_profile

router = APIRouter(prefix="/api/events", tags=["events"])

ITEM_EVENTS = {
    "impression",
    "open",
    "read",
    "bookmark",
    "unbookmark",
    "like",
    "skip",
    "explore_related",
}


@router.post("")
def record_event(
    payload: EventIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    event_type = payload.event_type
    if event_type not in EVENT_TYPES:
        raise HTTPException(status_code=422, detail=f"未知的事件类型: {event_type}")
    if event_type in ITEM_EVENTS:
        if not payload.item_id:
            raise HTTPException(status_code=422, detail="该事件需要一个 item_id")
        if db.get(Article, payload.item_id) is None:
            raise HTTPException(status_code=404, detail="词条不存在")
    now = utcnow()
    # Legacy clients used to send raw search text. Retain only recognized
    # preference IDs and numeric progress, never arbitrary client metadata.
    from ..services.domains import DOMAIN_IDS
    meta = {k: v for k, v in payload.metadata.items() if k in ("seconds", "completed", "progress")
            and isinstance(v, (bool, int, float))}
    if isinstance(payload.metadata.get("domains"), list):
        meta["domains"] = [key for key in DOMAIN_IDS if key in payload.metadata["domains"]]
    item_id = payload.item_id

    if event_type == "open":
        reading = db.get(Reading, (user.id, item_id))
        if reading is None:
            db.add(
                Reading(
                    user_id=user.id,
                    article_id=item_id,
                    first_seen_at=now,
                    last_seen_at=now,
                    view_count=1,
                )
            )
        else:
            reading.view_count += 1
            reading.last_seen_at = now
    elif event_type == "read":
        reading = db.get(Reading, (user.id, item_id))
        if reading is None:
            reading = Reading(
                user_id=user.id,
                article_id=item_id,
                first_seen_at=now,
                last_seen_at=now,
                view_count=1,
            )
            db.add(reading)
        reading.last_seen_at = now
        try:
            seconds = int(meta.get("seconds", 20))
        except (TypeError, ValueError):
            seconds = 20
        reading.seconds_spent += max(0, min(seconds, 3600))
        progress = meta.get("progress")
        if meta.get("completed") or (isinstance(progress, (int, float)) and progress >= 0.85):
            reading.completed = True
    elif event_type == "bookmark":
        if db.get(Bookmark, (user.id, item_id)) is None:
            db.add(Bookmark(user_id=user.id, article_id=item_id, created_at=now))
    elif event_type == "unbookmark":
        bookmark = db.get(Bookmark, (user.id, item_id))
        if bookmark is not None:
            db.delete(bookmark)
    elif event_type in ("like", "skip"):
        today_rows = (
            db.execute(
                select(DailyRecommendation).where(
                    DailyRecommendation.user_id == user.id,
                    DailyRecommendation.date == (meta.get("date") or app_today().isoformat()),
                    DailyRecommendation.article_id == item_id,
                )
            )
            .scalars()
            .all()
        )
        for row in today_rows:
            row.feedback = event_type

    event = Event(
        user_id=user.id,
        item_id=item_id,
        event_type=event_type,
        timestamp=now,
        source=payload.source,
        session_id=payload.session_id,
        meta=meta,
    )
    db.add(event)
    db.flush()

    if event_type != "impression":
        compute_profile(db, user)
    db.commit()
    db.refresh(event)

    state = {}
    if item_id:
        state["bookmarked"] = db.get(Bookmark, (user.id, item_id)) is not None
        state["read"] = db.get(Reading, (user.id, item_id)) is not None
    return {"ok": True, "event": event_public(event), "state": state}
