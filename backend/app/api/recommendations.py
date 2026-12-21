"""Daily picks, weekly digest and recommendation feedback."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import (
    Article,
    Bookmark,
    DailyRecommendation,
    Event,
    Reading,
    User,
    utcnow,
)
from ..schemas import FeedbackIn
from ..serializers import iso_z
from ..services import daily as daily_service, journey as journey_service
from ..services.clock import app_today, week_start_of
from ..services.interest import compute_profile, get_preference, rules_for, set_rule
from ..services.recommendation import (
    get_daily,
    preview_picks,
    recommendations_public,
    replace_skipped,
)

router = APIRouter(prefix="/api/recommendations", tags=["recommendations"])


def _prefs_summary(pref) -> dict:
    return {
        "daily_count": pref.daily_count,
        "interest_ratio": pref.interest_ratio,
        "cross_domain_ratio": pref.cross_domain_ratio,
        "random_ratio": pref.random_ratio,
        "seed_domains": pref.seed_domains or [],
    }


@router.get("/daily")
def daily(
    refresh: bool = Query(default=False),
    date: str | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if date is not None:
        try:
            import datetime as _dt

            _dt.date.fromisoformat(date)
        except ValueError:
            raise HTTPException(status_code=422, detail="日期格式应为 YYYY-MM-DD")
    rows = get_daily(db, user, day=date, refresh=refresh)
    pref = get_preference(db, user)
    read_count = (
        db.scalar(select(func.count()).select_from(Reading).where(Reading.user_id == user.id))
        or 0
    )
    return {
        "date": rows[0].date if rows else (date or app_today().isoformat()),
        "items": recommendations_public(db, user, rows),
        "generated_at": iso_z(rows[0].generated_at) if rows else None,
        "cold_start": read_count == 0 and not pref.seed_domains,
        "preferences": _prefs_summary(pref),
    }


@router.get("/weekly")
def weekly(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    overview = journey_service.overview(db, user)
    picks = preview_picks(db, user, 3)
    today = app_today()
    ws = week_start_of(today)
    week_activity = overview["week_activity"]
    return {
        "week_start": ws.isoformat(),
        "week_end": (ws + timedelta(days=6)).isoformat(),
        "sentence": overview["sentence"],
        "stats": {
            "concepts": overview["stats"]["week_concepts"],
            "domains": overview["stats"]["week_domains"],
            "active_days": sum(1 for day in week_activity if day["active"]),
        },
        "picks": picks,
    }


@router.post("/feedback")
def feedback(
    payload: FeedbackIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    article = db.get(Article, payload.article_id)
    if article is None:
        raise HTTPException(status_code=404, detail="词条不存在")
    date_str = payload.date or app_today().isoformat()
    now = utcnow()
    existing_bookmark = db.get(Bookmark, (user.id, payload.article_id))

    def add_event(event_type: str) -> None:
        db.add(
            Event(
                user_id=user.id,
                item_id=payload.article_id,
                event_type=event_type,
                timestamp=now,
                source="for_you",
                meta={"date": date_str},
            )
        )

    if payload.feedback == "like":
        add_event("like")
        rows = (
            db.execute(
                select(DailyRecommendation).where(
                    DailyRecommendation.user_id == user.id,
                    DailyRecommendation.date == date_str,
                    DailyRecommendation.article_id == payload.article_id,
                )
            )
            .scalars()
            .all()
        )
        for row in rows:
            row.feedback = "like"
        db.flush()
        compute_profile(db, user)
        db.commit()
        return {"ok": True, "feedback": "like"}

    if payload.feedback == "skip":
        add_event("skip")
        db.flush()
        compute_profile(db, user)
        db.flush()
        replaced = replace_skipped(db, user, date_str, payload.article_id)
        replacement = (
            recommendations_public(db, user, [replaced])[0] if replaced is not None else None
        )
        return {"ok": True, "feedback": "skip", "replacement": replacement}

    if payload.feedback == "save":
        if existing_bookmark is None:
            db.add(Bookmark(user_id=user.id, article_id=payload.article_id, created_at=now))
        add_event("bookmark")
        db.flush()
        compute_profile(db, user)
        db.commit()
        return {"ok": True, "feedback": "save", "bookmarked": True}

    # unsave
    if existing_bookmark is not None:
        db.delete(existing_bookmark)
    add_event("unbookmark")
    db.flush()
    compute_profile(db, user)
    db.commit()
    return {"ok": True, "feedback": "unsave", "bookmarked": False}



@router.get("/directory")
def live_daily(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    daily_service.expire_batches(db)
    result = daily_service.daily_context(db, user)
    db.commit()
    return result


@router.post("/directory")
def sync_daily(payload: daily_service.Batch, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return daily_service.save_batch(db, user, payload)


@router.post("/directory/feedback")
def directory_feedback(payload: daily_service.Feedback, db: Session = Depends(get_db),
                       user: User = Depends(get_current_user)):
    previous = rules_for(db, user.id).get(payload.target)
    set_rule(db, user.id, payload.target, payload.action)
    db.commit()
    return {"previous": previous}
