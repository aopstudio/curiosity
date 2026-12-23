"""Opt-in history for live Wikipedia pages. No titles, queries, summaries or prompts."""
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, UUID4, field_validator, model_validator
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Activity, ActivityStep, ReaderOptions, User, utcnow
from ..services.domains import DOMAIN_MAP
from ..services.daily import forget_batch
from ..services.activity import activity_query, atlas_rows, public_activity, reader_settings

router = APIRouter(prefix="/api/activity", tags=["activity"])


class Visit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pageid: int = Field(strict=True, gt=0, le=2147483647)
    qid: str | None = Field(default=None, pattern=r"^Q[1-9][0-9]{0,18}$")
    from_pageid: int | None = Field(default=None, strict=True, gt=0, le=2147483647)
    source: Literal["direct", "random", "search", "related", "daily", "directory", "resume", "back"] = "direct"
    event_type: Literal["open", "read"] = "open"
    event_id: UUID4 | None = None
    parent_id: UUID4 | None = None
    domain: str | None = None
    version: int | None = Field(default=None, ge=0, le=2147483647)

    @field_validator("domain")
    @classmethod
    def known_domain(cls, value):
        if value is not None and value not in DOMAIN_MAP:
            raise ValueError("未知领域")
        return value

    @model_validator(mode="after")
    def valid_path(self):
        if self.from_pageid == self.pageid or (self.from_pageid is not None) != (self.source == "related"):
            raise ValueError("关联跳转需要不同的前序页面")
        if self.parent_id and self.event_type == "open" and self.source not in {"related", "resume", "back"}:
            raise ValueError("独立起点不能指定上一站")
        return self


@router.post("")
def record(item: Visit, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    # Lock the same options row as disable/clear, including on SQLite where
    # SELECT FOR UPDATE alone would not protect a consent check.
    guard = update(ReaderOptions).where(ReaderOptions.user_id == user.id, ReaderOptions.history_enabled.is_(True))
    if item.version is not None:
        guard = guard.where(ReaderOptions.history_version == item.version)
    if not db.execute(guard.values(history_version=ReaderOptions.history_version)).rowcount:
        return {"recorded": False}
    now = utcnow()
    fields = item.model_dump(exclude={"event_id", "version", "parent_id", "domain"})
    if item.event_id:
        fields["id"] = item.event_id.hex
        duplicate = db.get(Activity, (user.id, fields["id"]))
    else:
        duplicate = db.scalar(select(Activity.id).filter_by(user_id=user.id, **fields)
                              .where(Activity.timestamp >= now - timedelta(seconds=5)).limit(1))
    if duplicate:
        return {"recorded": False}
    parent_id = item.parent_id.hex if item.parent_id else None
    if parent_id:
        # Related opens link to the source event. Back, resume and full-text clicks
        # reference the earlier open of the same page, never a new traversal.
        parent = db.get(Activity, (user.id, parent_id))
        expected = item.from_pageid if item.event_type == "open" and item.source == "related" else item.pageid
        if not parent or parent.event_type != "open" or parent.pageid != expected:
            raise HTTPException(409, "原探索记录不存在或已更改")
        now = max(now, parent.timestamp + timedelta(microseconds=1))
    event = Activity(user_id=user.id, timestamp=now, **fields)
    db.add(event)
    db.flush()
    db.add(ActivityStep(user_id=user.id, event_id=event.id, parent_id=parent_id, domain=item.domain))
    db.commit()
    return {"recorded": True}


@router.get("/recent")
def recent(response: Response, limit: int = Query(30, ge=1, le=100),
           db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    response.headers["Cache-Control"] = "private, no-store"
    enabled = reader_settings(db, user.id)["history_enabled"]
    rows = db.scalars(activity_query(user.id).where(Activity.event_type == "open").limit(limit)) if enabled else []
    return {"enabled": enabled, "items": [public_activity(row) for row in rows]}


@router.delete("")
def clear(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    db.execute(update(ReaderOptions).where(ReaderOptions.user_id == user.id)
               .values(history_version=ReaderOptions.history_version + 1))
    forget_batch(db, user.id)
    db.execute(delete(ActivityStep).where(ActivityStep.user_id == user.id))
    removed = db.execute(delete(Activity).where(Activity.user_id == user.id)).rowcount
    db.commit()
    return {"removed": removed, **reader_settings(db, user.id)}


@router.get("/atlas")
def atlas(response: Response, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    response.headers["Cache-Control"] = "private, no-store"
    options = reader_settings(db, user.id)
    if not options["history_enabled"]:
        return {"enabled": False, "items": []}
    return {"enabled": True, "version": options["history_version"], "items": list(atlas_rows(db, user.id))}


class RemovePath(BaseModel):
    model_config = ConfigDict(extra="forbid")
    root_id: UUID4
    version: int = Field(ge=0, le=2147483647)


@router.post("/remove")
def remove_path(item: RemovePath, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    guard = update(ReaderOptions).where(ReaderOptions.user_id == user.id,
                                        ReaderOptions.history_enabled.is_(True),
                                        ReaderOptions.history_version == item.version)
    if not db.execute(guard.values(history_version=ReaderOptions.history_version + 1)).rowcount:
        raise HTTPException(409, "探索历史已变更，请刷新后重试")
    root = item.root_id.hex
    selected = set()
    for row in atlas_rows(db, user.id, opens_only=False):
        if (row["event_id"] == root and not row["parent_id"] and row["event_type"] == "open"
                or row["parent_id"] in selected):
            selected.add(row["event_id"])
    if not selected:
        raise HTTPException(404, "找不到这条探索路径")
    ids = list(selected)
    for start in range(0, len(ids), 500):
        batch = ids[start:start + 500]
        db.execute(delete(ActivityStep).where(ActivityStep.user_id == user.id, ActivityStep.event_id.in_(batch)))
        db.execute(delete(Activity).where(Activity.user_id == user.id, Activity.id.in_(batch)))
    forget_batch(db, user.id)
    db.commit()
    return {"removed": len(ids), **reader_settings(db, user.id)}
