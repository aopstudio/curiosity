"""Account-scoped Chinese Wikipedia bookmarks, never a shared article index."""

from fastapi import APIRouter, Depends, Path, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import settings
from ..services.daily import forget_batch
from ..services.domains import CATEGORY_DOMAIN
from ..services.interest import bookmark_strength, directory_interest, set_rule
from ..database import get_db
from ..deps import get_current_user
from ..models import DirectoryBatch, DirectoryEntry, User, utcnow

router = APIRouter(prefix="/api/directory", tags=["directory"])


class Snapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    pageid: int = Field(gt=0, le=2147483647)
    title: str = Field(min_length=1, max_length=255)
    summary: str = Field(min_length=1, max_length=600)
    qid: str | None = Field(default=None, pattern=r"^Q[1-9][0-9]{0,18}$")
    description: str = Field(default="", max_length=300)
    revision: int | None = Field(default=None, gt=0)
    favorite: bool = False
    category: str | None = Field(default=None, max_length=60)

    @field_validator("category")
    @classmethod
    def known_label(cls, value):
        if value is not None and value not in CATEGORY_DOMAIN:
            raise ValueError("未知分类，请留空")
        return value


@router.get("")
def directory(response: Response, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    response.headers["Cache-Control"] = "private, no-store"
    rows = db.scalars(select(DirectoryEntry).where(
        DirectoryEntry.user_id == user.id
    ).order_by(DirectoryEntry.updated_at.desc()))
    now = utcnow()
    return {"ai_enabled": settings.llm_ready, "enabled": settings.wikipedia_enabled, "items": [
        {**row.snapshot, "weight": bookmark_strength(row, now)}
        for row in rows
    ]}


@router.post("")
def save(item: Snapshot, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    key = (user.id, item.pageid)
    row = db.get(DirectoryEntry, key)
    if row is None:
        row = DirectoryEntry(user_id=user.id, pageid=item.pageid)
        db.add(row)
    if not row.snapshot or row.snapshot.get("favorite") != item.favorite:
        row.updated_at = utcnow()
    row.snapshot = item.model_dump()
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        row = db.get(DirectoryEntry, key)
        if row is None:
            raise
        if row.snapshot.get("favorite") != item.favorite:
            row.updated_at = utcnow()
        row.snapshot = item.model_dump()
        db.commit()
    return {"ok": True}


@router.delete("/{pageid}")
def remove(pageid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = db.get(DirectoryEntry, (user.id, pageid))
    if row:
        db.delete(row)
        batch = db.get(DirectoryBatch, user.id)
        if batch and any(item.get("origin") == pageid for item in batch.items):
            db.delete(batch)
        db.commit()
    return {"ok": True}

class OriginPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    excluded: bool = Field(strict=True)


@router.get("/interest")
def interest(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return directory_interest(db, user)


@router.patch("/interest/{pageid}")
def adjust_origin(payload: OriginPatch, pageid: int = Path(gt=0, le=2147483647),
                  db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    forget_batch(db, user.id)
    set_rule(db, user.id, f"origin:{pageid}", "exclude" if payload.excluded else None)
    db.commit()
    return directory_interest(db, user)
