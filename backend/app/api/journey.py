"""My Journey APIs plus bookmark management."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Article, Bookmark, Event, User, utcnow
from ..serializers import compact_article, iso_z
from ..services import journey as journey_service
from ..services.interest import compute_profile
from ..services.recommendation import invalidate_today

router = APIRouter(tags=["journey"])


@router.get("/api/journey/overview")
def journey_overview(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return journey_service.overview(db, user)


@router.get("/api/journey/history")
def journey_history(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return journey_service.history(db, user, limit=limit, offset=offset)


@router.delete("/api/journey/history/{article_id}")
def delete_history_item(
    article_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    removed = journey_service.delete_history_item(db, user, article_id)
    if not removed:
        raise HTTPException(status_code=404, detail="记录不存在")
    compute_profile(db, user)
    invalidate_today(db, user.id)
    db.commit()
    return {"ok": True, "removed": article_id}


@router.delete("/api/journey/history")
def clear_history(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    count = journey_service.clear_history(db, user)
    compute_profile(db, user)
    invalidate_today(db, user.id)
    db.commit()
    return {"ok": True, "removed": count}


@router.get("/api/bookmarks")
def list_bookmarks(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = (
        db.execute(
            select(Bookmark)
            .where(Bookmark.user_id == user.id)
            .order_by(Bookmark.created_at.desc())
        )
        .scalars()
        .all()
    )
    ids = [row.article_id for row in rows]
    articles = {
        a.id: a
        for a in db.execute(select(Article).where(Article.id.in_(ids))).scalars().all()
    } if ids else {}
    items = []
    for row in rows:
        article = articles.get(row.article_id)
        if not article:
            continue
        items.append(
            {
                "article": compact_article(article, bookmarked=True, read=True),
                "created_at": iso_z(row.created_at),
            }
        )
    return {"items": items, "total": len(items)}


@router.post("/api/bookmarks/{article_id}")
def add_bookmark(
    article_id: str,
    source: str = Query(default="direct"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    article = db.get(Article, article_id)
    if article is None:
        raise HTTPException(status_code=404, detail="词条不存在")
    now = utcnow()
    created = False
    if db.get(Bookmark, (user.id, article_id)) is None:
        db.add(Bookmark(user_id=user.id, article_id=article_id, created_at=now))
        created = True
    if created:
        db.add(
            Event(
                user_id=user.id,
                item_id=article_id,
                event_type="bookmark",
                timestamp=now,
                source=source,
                meta={},
            )
        )
    db.flush()
    compute_profile(db, user)
    db.commit()
    return {"ok": True, "bookmarked": True, "article_id": article_id}


@router.delete("/api/bookmarks/{article_id}")
def remove_bookmark(
    article_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    bookmark = db.get(Bookmark, (user.id, article_id))
    if bookmark is not None:
        db.delete(bookmark)
        db.add(
            Event(
                user_id=user.id,
                item_id=article_id,
                event_type="unbookmark",
                timestamp=utcnow(),
                source="direct",
                meta={},
            )
        )
        db.flush()
        compute_profile(db, user)
        db.commit()
    return {"ok": True, "bookmarked": False, "article_id": article_id}



@router.get("/api/journey/directory")
def directory_journey(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return journey_service.directory_overview(db, user)
