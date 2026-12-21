"""Local full-text-ish search plus optional live Wikipedia search."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_optional_user
from ..models import Article, Bookmark, Reading, User
from ..serializers import compact_article
from ..services.domains import DOMAINS
from ..services.wikipedia import WikipediaService, WikipediaUnavailable

router = APIRouter(tags=["search"])


def _snippet(article: Article, needle: str) -> str:
    q = needle.lower()
    for text in (article.summary, article.description):
        if not text:
            continue
        idx = text.lower().find(q)
        if idx >= 0:
            start = max(0, idx - 28)
            end = min(len(text), idx + 78)
            prefix = "…" if start > 0 else ""
            suffix = "…" if end < len(text) else ""
            return f"{prefix}{text[start:end]}{suffix}"
    return article.description or article.summary[:100]


def local_search(articles: list[Article], query: str, limit: int = 20) -> list[dict]:
    q = query.strip().lower()
    if not q:
        return []
    terms = [t for t in q.split() if t]
    scored: list[tuple[float, Article]] = []
    for article in articles:
        title = article.title.lower()
        title_en = (article.title_en or "").lower()
        description = article.description.lower()
        summary = article.summary.lower()
        tags = " ".join(article.tags or []).lower()
        sections = " ".join(
            f"{s.get('heading', '')} {s.get('body', '')}" for s in (article.sections or [])
        ).lower()
        score = 0.0
        if q == title:
            score += 140
        elif title.startswith(q):
            score += 90
        elif q in title:
            score += 68
        if q in title_en:
            score += 50
        if q in tags:
            score += 38
        if q in description:
            score += 28
        if q in summary:
            score += 18
        if q in sections:
            score += 8
        for term in terms:
            haystack = f"{title} {title_en} {tags} {description} {summary}"
            if term in haystack:
                score += 12
            elif len(term) >= 2 and term[0] in haystack and term[-1] in haystack:
                score += 2
        if score > 0:
            score += article.quality * 2 + (1 if article.featured else 0)
            scored.append((score, article))
    scored.sort(key=lambda pair: (-pair[0], pair[1].title))
    return [
        {
            "article": article,
            "score": round(score, 2),
            "snippet": _snippet(article, q),
        }
        for score, article in scored[:limit]
    ]


@router.get("/api/search")
def search(
    q: str = Query(default="", max_length=100),
    remote: bool = Query(default=False),
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    query = q.strip()
    bookmark_ids: set[str] = set()
    read_ids: set[str] = set()
    if user is not None:
        bookmark_ids = {
            b.article_id
            for b in db.execute(
                select(Bookmark).where(Bookmark.user_id == user.id)
            ).scalars().all()
        }
        read_ids = {
            r.article_id
            for r in db.execute(
                select(Reading).where(Reading.user_id == user.id)
            ).scalars().all()
        }
    if not query:
        featured = (
            db.execute(
                select(Article).where(Article.featured == True).order_by(Article.title).limit(6)  # noqa: E712
            )
            .scalars()
            .all()
        )
        return {
            "query": "",
            "local": [],
            "total": 0,
            "suggestions": [
                compact_article(
                    a, bookmarked=a.id in bookmark_ids, read=a.id in read_ids
                )
                for a in featured
            ],
            "domains": [{"id": d["id"], "name": d["name"]} for d in DOMAINS],
            "remote": [],
            "remote_error": None,
        }

    articles = db.execute(select(Article)).scalars().all()
    found = local_search(articles, query, limit)
    local = [
        {
            "article": compact_article(
                item["article"],
                bookmarked=item["article"].id in bookmark_ids,
                read=item["article"].id in read_ids,
            ),
            "snippet": item["snippet"],
            "score": item["score"],
        }
        for item in found
    ]
    remote_results: list[dict] = []
    remote_error: str | None = None
    if remote:
        try:
            remote_results = WikipediaService().search(query, limit=5)
        except WikipediaUnavailable as exc:
            remote_error = str(exc)
    return {
        "query": query,
        "local": local,
        "total": len(local),
        "suggestions": [],
        "domains": [],
        "remote": remote_results,
        "remote_error": remote_error,
    }
