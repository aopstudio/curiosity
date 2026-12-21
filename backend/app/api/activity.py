"""Opt-in history for live Wikipedia pages. No titles, queries, summaries or prompts."""
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field, UUID4, model_validator
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Activity, ReaderOptions, User, utcnow
from ..services.daily import forget_batch
from ..services.activity import activity_query, public_activity, reader_settings

router = APIRouter(prefix="/api/activity", tags=["activity"])


class Visit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pageid: int = Field(strict=True, gt=0, le=2147483647)
    qid: str | None = Field(default=None, pattern=r"^Q[1-9][0-9]{0,18}$")
    from_pageid: int | None = Field(default=None, strict=True, gt=0, le=2147483647)
    source: Literal["direct", "random", "search", "related", "daily", "directory", "resume", "back"] = "direct"
    event_type: Literal["open", "read"] = "open"
    event_id: UUID4 | None = None
    version: int | None = Field(default=None, ge=0, le=2147483647)

    @model_validator(mode="after")
    def valid_path(self):
        if self.from_pageid == self.pageid or (self.from_pageid is not None) != (self.source == "related"):
            raise ValueError("关联跳转需要不同的前序页面")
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
    fields = item.model_dump(exclude={"event_id", "version"})
    if item.event_id:
        fields["id"] = item.event_id.hex
        duplicate = db.get(Activity, (user.id, fields["id"]))
    else:
        duplicate = db.scalar(select(Activity.id).filter_by(user_id=user.id, **fields)
                              .where(Activity.timestamp >= now - timedelta(seconds=5)).limit(1))
    if duplicate:
        return {"recorded": False}
    db.add(Activity(user_id=user.id, timestamp=now, **fields))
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
    removed = db.execute(delete(Activity).where(Activity.user_id == user.id)).rowcount
    db.commit()
    return {"removed": removed, **reader_settings(db, user.id)}
