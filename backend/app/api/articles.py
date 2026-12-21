"""Knowledge endpoints: taxonomy, article detail, random discovery, graph, discover."""

from __future__ import annotations

import hashlib
import random
from collections import deque

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_optional_user
from ..models import Article, Bookmark, DailyRecommendation, Reading, Relation, User
from ..serializers import (
    article_detail,
    compact_article,
    iso_z,
    relation_public,
)
from ..services.clock import app_today
from ..services.domains import (
    CATEGORY_LABELS,
    DOMAINS,
    DOMAIN_MAP,
    ENTITY_TYPES,
    RELATION_SOURCES,
    domain_info,
)
from ..services.recommendation import KIND_LABELS
from ..services.interest import compute_profile

router = APIRouter(tags=["knowledge"])

WEEKDAYS = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]


def _state_sets(db: Session, user: User | None) -> tuple[set[str], set[str]]:
    if user is None:
        return set(), set()
    bookmarks = {
        b.article_id
        for b in db.execute(select(Bookmark).where(Bookmark.user_id == user.id)).scalars().all()
    }
    readings = {
        r.article_id
        for r in db.execute(select(Reading).where(Reading.user_id == user.id)).scalars().all()
    }
    return bookmarks, readings


def _related_payload(
    db: Session,
    article: Article,
    user: User | None,
    *,
    limit: int | None = None,
) -> list[dict]:
    rows = (
        db.execute(
            select(Relation).where(
                or_(Relation.from_id == article.id, Relation.to_id == article.id)
            )
        )
        .scalars()
        .all()
    )
    bookmark_ids, read_ids = _state_sets(db, user)
    other_ids = {
        (r.to_id if r.from_id == article.id else r.from_id) for r in rows
    }
    others = {
        a.id: a
        for a in db.execute(select(Article).where(Article.id.in_(other_ids))).scalars().all()
    } if other_ids else {}
    rows = sorted(
        rows, key=lambda r: (0 if r.source != "semantic" else 1, -r.confidence, r.id)
    )
    out: list[dict] = []
    for rel in rows:
        other_id = rel.to_id if rel.from_id == article.id else rel.from_id
        other = others.get(other_id)
        if other is None:
            continue
        out.append({
            **relation_public(
                rel,
                article.id,
                other,
                bookmarked=other_id in bookmark_ids,
                read=other_id in read_ids,
            ),
            "other_id": other_id,
        })
        if limit is not None and len(out) >= limit:
            break
    return out


@router.get("/api/taxonomy")
def taxonomy(db: Session = Depends(get_db)):
    counts = dict(
        db.execute(select(Article.domain, func.count()).group_by(Article.domain)).all()
    )
    domains = []
    for domain in DOMAINS:
        domains.append({**domain, "article_count": int(counts.get(domain["id"], 0))})
    return {
        "category_labels": CATEGORY_LABELS,
        "domains": domains,
        "entity_types": ENTITY_TYPES,
        "relation_sources": RELATION_SOURCES,
        "kinds": KIND_LABELS,
        "total_articles": sum(counts.values()),
    }


@router.get("/api/articles/random")
def random_article(
    domain: str | None = Query(default=None),
    exclude: str | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    excluded = {part.strip() for part in (exclude or "").split(",") if part.strip()}
    query = select(Article)
    if domain:
        query = query.where(Article.domain == domain)
    pool = [a for a in db.execute(query).scalars().all() if a.id not in excluded]
    if not pool:
        pool = db.execute(query).scalars().all()
    if not pool:
        raise HTTPException(status_code=404, detail="没有可展示的词条")
    rng = random.SystemRandom()
    weights = [max(0.15, a.quality) for a in pool]
    article = rng.choices(pool, weights=weights, k=1)[0]
    bookmark_ids, read_ids = _state_sets(db, user)
    return compact_article(
        article, bookmarked=article.id in bookmark_ids, read=article.id in read_ids
    )


@router.get("/api/articles/{article_id}")
def get_article(
    article_id: str,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    article = db.get(Article, article_id)
    if article is None:
        raise HTTPException(status_code=404, detail="这个知识词条不存在")
    relations = [
        {k: v for k, v in item.items() if k != "other_id"}
        for item in _related_payload(db, article, user)
    ]
    bookmark = False
    reading = None
    if user is not None:
        bookmark = db.get(Bookmark, (user.id, article.id)) is not None
        reading = db.get(Reading, (user.id, article.id))
    return article_detail(article, relations, bookmarked=bookmark, reading=reading)


@router.get("/api/articles/{article_id}/graph")
def article_graph(
    article_id: str,
    depth: int = Query(default=1, ge=1, le=2),
    max_nodes: int = Query(default=24, ge=4, le=40),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    center = db.get(Article, article_id)
    if center is None:
        raise HTTPException(status_code=404, detail="这个知识词条不存在")

    included: dict[str, Article] = {center.id: center}
    frontier = [center.id]
    for _ in range(depth):
        if len(included) >= max_nodes or not frontier:
            break
        rels = (
            db.execute(
                select(Relation).where(
                    or_(Relation.from_id.in_(frontier), Relation.to_id.in_(frontier))
                )
            )
            .scalars()
            .all()
        )
        rels = sorted(rels, key=lambda r: (0 if r.source != "semantic" else 1, -r.confidence))
        next_frontier: list[str] = []
        for rel in rels:
            for other_id in (rel.from_id, rel.to_id):
                if other_id in included:
                    continue
                if len(included) >= max_nodes:
                    break
                other = db.get(Article, other_id)
                if other is None:
                    continue
                included[other_id] = other
                next_frontier.append(other_id)
        frontier = next_frontier

    bookmark_ids, read_ids = _state_sets(db, user)
    nodes = [
        {
            "id": a.id,
            "title": a.title,
            "domain": a.domain,
            "domain_name": domain_info(a.domain)["name"],
            "domain_color": domain_info(a.domain)["color"],
            "entity_type": a.entity_type,
            "entity_type_name": ENTITY_TYPES.get(a.entity_type, {}).get("name", ""),
            "is_center": a.id == center.id,
            "bookmarked": a.id in bookmark_ids,
            "read": a.id in read_ids,
        }
        for a in included.values()
    ]
    ids = list(included.keys())
    relation_rows = (
        db.execute(
            select(Relation).where(
                Relation.from_id.in_(ids),
                Relation.to_id.in_(ids),
                Relation.source != "semantic",
            )
        )
        .scalars()
        .all()
    )
    semantic_rows = (
        db.execute(
            select(Relation).where(
                Relation.from_id.in_(ids),
                Relation.to_id.in_(ids),
                Relation.source == "semantic",
            )
        )
        .scalars()
        .all()
    )
    # Keep semantic edges only where they add information, to keep the map readable.
    edges = [
        {
            "id": f"{r.from_id}->{r.to_id}:{r.type}",
            "source": r.from_id,
            "target": r.to_id,
            "type": r.type,
            "source_kind": r.source,
            "confidence": r.confidence,
            "note": r.note,
        }
        for r in relation_rows
    ]
    visible_semantic = []
    for r in sorted(semantic_rows, key=lambda x: -x.confidence)[:14]:
        if r.from_id == center.id or r.to_id == center.id or len(ids) <= 12:
            visible_semantic.append(r)
    edges.extend(
        {
            "id": f"{r.from_id}->{r.to_id}:{r.type}",
            "source": r.from_id,
            "target": r.to_id,
            "type": r.type,
            "source_kind": r.source,
            "confidence": r.confidence,
            "note": r.note,
        }
        for r in visible_semantic
    )
    return {"center": center.id, "nodes": nodes, "edges": edges, "depth": depth}


@router.get("/api/discover")
def discover(
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    articles = db.execute(select(Article)).scalars().all()
    if not articles:
        raise HTTPException(status_code=503, detail="知识库尚无内容，请先运行 seed 脚本")
    by_id = {a.id: a for a in articles}
    today = app_today()
    date_str = today.isoformat()
    seed = int(hashlib.sha256(f"discover:{date_str}".encode()).hexdigest()[:8], 16)
    rng = random.Random(seed)

    featured_pool = sorted([a for a in articles if a.featured], key=lambda a: a.id) or sorted(
        articles, key=lambda a: a.id
    )
    feature = rng.choice(featured_pool)
    related = _related_payload(db, feature, user, limit=4)
    related = [{k: v for k, v in item.items() if k != "other_id"} for item in related]

    bookmark_ids, read_ids = _state_sets(db, user)
    feature_detail = article_detail(
        feature,
        related,
        bookmarked=feature.id in bookmark_ids,
        reading=db.get(Reading, (user.id, feature.id)) if user else None,
    )

    today_picks: list[dict] = []
    used_domains = {feature.domain}
    others = [a for a in articles if a.id != feature.id]
    rng.shuffle(others)
    others.sort(key=lambda a: -a.quality)
    for article in others:
        if len(today_picks) >= 2:
            break
        if article.domain in used_domains and len(used_domains) < len(DOMAIN_MAP):
            continue
        today_picks.append(
            compact_article(
                article,
                bookmarked=article.id in bookmark_ids,
                read=article.id in read_ids,
            )
        )
        used_domains.add(article.domain)
    if len(today_picks) < 2:
        for article in others:
            if len(today_picks) >= 2:
                break
            if article.id == feature.id or any(p["id"] == article.id for p in today_picks):
                continue
            today_picks.append(
                compact_article(
                    article,
                    bookmarked=article.id in bookmark_ids,
                    read=article.id in read_ids,
                )
            )

    continue_reading = None
    recent: list[dict] = []
    stats = {"total_articles": len(articles), "read_count": 0, "bookmark_count": 0}
    if user is not None:
        readings = (
            db.execute(
                select(Reading)
                .where(Reading.user_id == user.id)
                .order_by(Reading.last_seen_at.desc())
            )
            .scalars()
            .all()
        )
        stats["read_count"] = len(readings)
        stats["bookmark_count"] = len(bookmark_ids)
        for reading in readings:
            article = by_id.get(reading.article_id)
            if article is None:
                continue
            item = {
                "article": compact_article(
                    article,
                    bookmarked=article.id in bookmark_ids,
                    read=True,
                ),
                "last_seen_at": iso_z(reading.last_seen_at),
                "view_count": reading.view_count,
            }
            if continue_reading is None and article.id != feature.id:
                continue_reading = item
            if len(recent) < 4:
                recent.append(item)
            if len(recent) >= 4 and continue_reading is not None:
                break

    return {
        "date": date_str,
        "weekday": WEEKDAYS[today.weekday()],
        "feature": feature_detail,
        "today_picks": today_picks,
        "continue_reading": continue_reading,
        "recent": recent,
        "stats": stats,
        "is_new_user": stats["read_count"] == 0,
    }



@router.get("/api/explore/overview")
def explore_overview(
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    articles = db.execute(select(Article)).scalars().all()
    bookmark_ids, read_ids = _state_sets(db, user)
    domains_payload = []
    for domain in DOMAINS:
        items = sorted(
            [a for a in articles if a.domain == domain["id"]],
            key=lambda a: (not a.featured, -a.quality, a.title),
        )
        domains_payload.append(
            {
                **domain,
                "article_count": len(items),
                "sample": [
                    compact_article(
                        a, bookmarked=a.id in bookmark_ids, read=a.id in read_ids
                    )
                    for a in items[:3]
                ],
            }
        )
    recent = []
    if user is not None:
        readings = (
            db.execute(
                select(Reading)
                .where(Reading.user_id == user.id)
                .order_by(Reading.last_seen_at.desc())
                .limit(5)
            )
            .scalars()
            .all()
        )
        by_id = {a.id: a for a in articles}
        for reading in readings:
            article = by_id.get(reading.article_id)
            if article is None:
                continue
            recent.append(
                {
                    "article": compact_article(
                        article, bookmarked=article.id in bookmark_ids, read=True
                    ),
                    "last_seen_at": iso_z(reading.last_seen_at),
                }
            )
    return {
        "domains": domains_payload,
        "recent": recent,
        "total_articles": len(articles),
        "total_relations": db.scalar(select(func.count()).select_from(Relation)) or 0,
    }


@router.get("/api/domains/{domain_id}")
def domain_articles(
    domain_id: str,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    if domain_id not in DOMAIN_MAP:
        raise HTTPException(status_code=404, detail="未知的知识领域")
    articles = (
        db.execute(select(Article).where(Article.domain == domain_id)).scalars().all()
    )
    articles = sorted(articles, key=lambda a: (not a.featured, -a.quality, a.title))
    bookmark_ids, read_ids = _state_sets(db, user)
    return {
        "domain": {**DOMAIN_MAP[domain_id], "article_count": len(articles)},
        "articles": [
            compact_article(a, bookmarked=a.id in bookmark_ids, read=a.id in read_ids)
            for a in articles
        ],
    }
