"""Guest sessions, account upgrade, login and data export/deletion."""

from __future__ import annotations

import json
import secrets

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, get_optional_user
from ..models import (
    Activity,
    ActivityStep,
    ReaderOptions,
    ReaderRule,
    DirectoryBatch,
    Bookmark,
    DirectoryEntry,
    DailyRecommendation,
    Event,
    InterestScore,
    Preference,
    Reading,
    User,
    utcnow,
)
from ..services.daily import daily_context
from ..services.interest import rules_for
from ..services.activity import atlas_rows, reader_settings
from ..schemas import GuestIn, LoginIn, RegisterIn, UserPatch
from ..security import create_access_token, hash_password, verify_password
from ..serializers import iso_z, user_public

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _new_user(db: Session, *, display_name: str | None = None) -> User:
    user = User(
        display_name=(display_name or "").strip()
        or f"漫游者 {secrets.token_hex(2).upper()}",
        is_guest=True,
    )
    db.add(user)
    db.flush()
    db.add(Preference(user_id=user.id))
    db.flush()
    return user


def _auth_payload(user: User) -> dict:
    return {"token": create_access_token(user.id), "user": user_public(user)}


@router.post("/guest")
def create_guest(
    payload: GuestIn | None = None,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    if user is not None:
        user.last_seen_at = utcnow()
        db.commit()
        return _auth_payload(user)
    new_user = _new_user(db, display_name=payload.name if payload else None)
    db.commit()
    return _auth_payload(new_user)


@router.post("/register")
def register(
    payload: RegisterIn,
    db: Session = Depends(get_db),
    current: User | None = Depends(get_optional_user),
):
    existing = db.scalar(select(User).where(User.email == payload.email))
    if existing and (current is None or existing.id != current.id):
        raise HTTPException(status_code=409, detail="这个邮箱已经注册过了，可以直接登录")
    if current is not None and not current.is_guest:
        raise HTTPException(status_code=409, detail="当前账户已经绑定了邮箱")

    if current is not None:
        user = current
        user.email = payload.email
        user.password_hash = hash_password(payload.password)
        user.is_guest = False
        if payload.display_name and payload.display_name.strip():
            user.display_name = payload.display_name.strip()
    else:
        user = _new_user(db, display_name=payload.display_name)
        user.email = payload.email
        user.password_hash = hash_password(payload.password)
        user.is_guest = False
    db.commit()
    return _auth_payload(user)


@router.post("/login")
def login(payload: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="邮箱或密码不正确")
    user.last_seen_at = utcnow()
    db.commit()
    return _auth_payload(user)


@router.get("/me")
def me(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    bookmark_count = (
        db.scalar(select(func.count()).select_from(Bookmark).where(Bookmark.user_id == user.id))
        or 0
    )
    read_count = (
        db.scalar(select(func.count()).select_from(Reading).where(Reading.user_id == user.id))
        or 0
    )
    data = user_public(user)
    saved_count = db.scalar(select(func.count()).select_from(DirectoryEntry).where(DirectoryEntry.user_id == user.id))
    data["stats"] = {"bookmarks": bookmark_count + (saved_count or 0), "read": read_count}
    return data


@router.patch("/me")
def update_me(
    payload: UserPatch,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    name = payload.display_name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="名字不能为空")
    user.display_name = name
    db.commit()
    return user_public(user)


def _export_data(db: Session, user: User) -> dict:
    events = (
        db.execute(
            select(Event).where(Event.user_id == user.id).order_by(Event.timestamp.desc())
        )
        .scalars()
        .all()
    )
    readings = (
        db.execute(
            select(Reading)
            .where(Reading.user_id == user.id)
            .order_by(Reading.last_seen_at.desc())
        )
        .scalars()
        .all()
    )
    bookmarks = (
        db.execute(
            select(Bookmark)
            .where(Bookmark.user_id == user.id)
            .order_by(Bookmark.created_at.desc())
        )
        .scalars()
        .all()
    )
    pref = db.get(Preference, user.id)
    scores = (
        db.execute(select(InterestScore).where(InterestScore.user_id == user.id))
        .scalars()
        .all()
    )
    recs = (
        db.execute(
            select(DailyRecommendation)
            .where(DailyRecommendation.user_id == user.id)
            .order_by(DailyRecommendation.date.desc(), DailyRecommendation.rank.asc())
            .limit(200)
        )
        .scalars()
        .all()
    )
    daily = daily_context(db, user)
    activity = list(atlas_rows(db, user.id, opens_only=False))
    activity.reverse()
    return {
        "directory_daily": {"date": daily["date"], "items": daily["items"]} if daily["retain_daily"] else None,
        "directory_profile": daily["profile"],
        "reader_rules": rules_for(db, user.id),
        "activity": activity,
        "content_sources": {
            "summary": "维基百科贡献者 · 导言节选，已转为纯文本 · CC BY-SA 4.0 https://creativecommons.org/licenses/by-sa/4.0/",
            "description": "Wikidata · CC0 https://creativecommons.org/publicdomain/zero/1.0/",
        },
        "directory": [
            {
                **row.snapshot,
                "source_url": (
                    f"https://zh.wikipedia.org/w/index.php?oldid={row.snapshot['revision']}"
                    if row.snapshot.get("revision")
                    else f"https://zh.wikipedia.org/?curid={row.pageid}"
                ),
            }
            for row in db.scalars(select(DirectoryEntry).where(DirectoryEntry.user_id == user.id))
        ],
        "exported_at": iso_z(utcnow()),
        "profile": {
            "id": user.id,
            "display_name": user.display_name,
            "email": user.email,
            "is_guest": user.is_guest,
            "created_at": iso_z(user.created_at),
        },
        "preferences": {**reader_settings(db, user.id), **{
            k: getattr(pref, k)
            for k in (
                "daily_count",
                "interest_ratio",
                "cross_domain_ratio",
                "random_ratio",
                "seed_domains",
                "excluded_domains",
                "manual_weights",
                "theme",
                "daily_reminder",
                "reminder_time",
                "weekly_digest",
            )
        }}
        if pref
        else reader_settings(db, user.id),
        "bookmarks": [
            {"article_id": b.article_id, "created_at": iso_z(b.created_at)} for b in bookmarks
        ],
        "reading_history": [
            {
                "article_id": r.article_id,
                "first_seen_at": iso_z(r.first_seen_at),
                "last_seen_at": iso_z(r.last_seen_at),
                "view_count": r.view_count,
                "seconds_spent": r.seconds_spent,
                "completed": r.completed,
            }
            for r in readings
        ],
        "interest_profile": [
            {"domain": s.domain, "weight": s.weight, "share": s.share, "events": s.event_count}
            for s in scores
        ],
        "daily_recommendations": [
            {
                "date": r.date,
                "article_id": r.article_id,
                "kind": r.kind,
                "rank": r.rank,
                "reason": r.reason,
                "feedback": r.feedback,
            }
            for r in recs
        ],
        "events": [
            {
                "event_type": e.event_type,
                "item_id": e.item_id,
                "timestamp": iso_z(e.timestamp),
                "source": e.source,
                "metadata": e.meta or {},
            }
            for e in events[:2000]
        ],
    }


@router.get("/export")
def export_me(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    data = _export_data(db, user)
    body = json.dumps(data, ensure_ascii=False, indent=2)
    return Response(
        content=body,
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="curiosity-data.json"'},
    )


@router.delete("/me")
def delete_me(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    for model in (DirectoryBatch, ReaderRule, ActivityStep, Activity, ReaderOptions, DirectoryEntry, Event, Reading, Bookmark, InterestScore, DailyRecommendation, Preference):
        db.query(model).filter(model.user_id == user.id).delete(synchronize_session=False)
    db.delete(user)
    db.commit()
    return {"ok": True}
