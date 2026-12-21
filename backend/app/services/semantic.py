"""Lightweight offline semantic retrieval: TF-IDF vectors over Chinese bigrams."""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..models import Article, Relation
from .domains import domain_info

_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]+")
_WORD_RE = re.compile(r"[a-zA-Z][a-zA-Z0-9\-']+")

SEMANTIC_THRESHOLD = 0.085
SEMANTIC_MAX_PER_ARTICLE = 3


def tokenize(text: str) -> list[str]:
    text = unicodedata.normalize("NFKC", text or "").lower()
    tokens: list[str] = []
    for word in _WORD_RE.findall(text):
        if len(word) >= 2:
            tokens.append(word)
    for run in _CJK_RE.findall(text):
        if len(run) == 1:
            tokens.append(run)
        else:
            tokens.extend(run[i : i + 2] for i in range(len(run) - 1))
    return tokens


def _article_text(article: Article) -> str:
    domain = domain_info(article.domain)
    tags = " ".join(article.tags or [])
    attributes = " ".join(
        f"{a.get('label', '')} {a.get('value', '')}" for a in (article.attributes or [])
    )
    sections = " ".join(
        f"{s.get('heading', '')} {s.get('body', '')}" for s in (article.sections or [])
    )
    # Repeating title / description gives them a gentle boost.
    return " ".join(
        [
            article.title,
            article.title,
            article.title_en or "",
            article.description,
            article.description,
            tags,
            domain["name"],
            domain.get("description", ""),
            attributes,
            article.summary,
            sections,
        ]
    )


def build_vectors(articles: list[Article]) -> dict[str, dict[str, float]]:
    raw_counts = {article.id: Counter(tokenize(_article_text(article))) for article in articles}
    df: Counter[str] = Counter()
    for counts in raw_counts.values():
        df.update(counts.keys())
    n = len(articles) or 1
    vectors: dict[str, dict[str, float]] = {}
    for article_id, counts in raw_counts.items():
        total = sum(counts.values()) or 1
        vec: dict[str, float] = {}
        for token, freq in counts.items():
            idf = math.log((n + 1) / (df[token] + 1)) + 1.0
            vec[token] = (freq / total) * idf
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        vectors[article_id] = {k: v / norm for k, v in vec.items()}
    return vectors


def cosine(a: dict[str, float], b: dict[str, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(value * b.get(token, 0.0) for token, value in a.items())


def semantic_neighbours(articles: list[Article], limit: int = 6) -> list[dict]:
    """Return the strongest semantic neighbours for each article (in memory)."""

    vectors = build_vectors(articles)
    ids = [a.id for a in articles]
    scores: dict[str, list[tuple[float, str]]] = {i: [] for i in ids}
    for i, a_id in enumerate(ids):
        for b_id in ids[i + 1 :]:
            score = cosine(vectors[a_id], vectors[b_id])
            if score > 0:
                scores[a_id].append((score, b_id))
                scores[b_id].append((score, a_id))
    result: dict[str, list[tuple[float, str]]] = {}
    for article_id, items in scores.items():
        items.sort(reverse=True)
        result[article_id] = items[:limit]
    return result  # type: ignore[return-value]


def build_semantic_relations(db: Session, force: bool = False) -> int:
    """Create semantic 'topic similarity' edges if they have not been built yet.

    These edges are explicitly labelled `semantic` and never presented as facts.
    """

    existing_semantic = db.scalar(
        select(Relation.id).where(Relation.source == "semantic").limit(1)
    )
    if existing_semantic and not force:
        return 0
    if force:
        db.execute(delete(Relation).where(Relation.source == "semantic"))
        db.flush()

    articles = db.execute(select(Article)).scalars().all()
    if len(articles) < 2:
        return 0
    vectors = build_vectors(articles)
    by_id = {a.id: a for a in articles}
    ids = [a.id for a in articles]
    pairs: list[tuple[float, str, str]] = []
    for i, a_id in enumerate(ids):
        for b_id in ids[i + 1 :]:
            score = cosine(vectors[a_id], vectors[b_id])
            if score >= SEMANTIC_THRESHOLD:
                pairs.append((score, a_id, b_id))
    pairs.sort(reverse=True)

    existing_pairs: set[frozenset[str]] = set()
    for relation in db.execute(select(Relation)).scalars().all():
        existing_pairs.add(frozenset((relation.from_id, relation.to_id)))

    per_article: Counter[str] = Counter()
    created = 0
    for score, a_id, b_id in pairs:
        if per_article[a_id] >= SEMANTIC_MAX_PER_ARTICLE and per_article[b_id] >= SEMANTIC_MAX_PER_ARTICLE:
            continue
        if per_article[a_id] >= SEMANTIC_MAX_PER_ARTICLE or per_article[b_id] >= SEMANTIC_MAX_PER_ARTICLE:
            continue
        if frozenset((a_id, b_id)) in existing_pairs:
            continue
        a, b = by_id[a_id], by_id[b_id]
        note = (
            f"两篇词条在主题与用词上较为接近（相似度 {score:.2f}）。"
            "这是一种主题关联，不代表确定的事实关系。"
        )
        db.add(
            Relation(
                from_id=a_id,
                to_id=b_id,
                type="主题相近",
                source="semantic",
                confidence=round(score, 3),
                note=note,
            )
        )
        existing_pairs.add(frozenset((a_id, b_id)))
        per_article[a_id] += 1
        per_article[b_id] += 1
        created += 1
    db.flush()
    return created
