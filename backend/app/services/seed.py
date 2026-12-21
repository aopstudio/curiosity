"""Load the curated seed knowledge base and derive semantic relations."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import quote

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Article, Relation
from .domains import DOMAIN_IDS, ENTITY_TYPES
from .semantic import build_semantic_relations


def _read_json(path: Path):
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def load_seed_files(seed_dir: str | None = None) -> tuple[list[dict], list[dict]]:
    directory = Path(seed_dir or settings.seed_dir)
    articles: list[dict] = []
    for path in sorted(directory.glob("articles*.json")):
        data = _read_json(path)
        if isinstance(data, dict):
            data = data.get("articles", [])
        articles.extend(data)
    relations_path = directory / "relations.json"
    relations = _read_json(relations_path) if relations_path.exists() else []
    return articles, relations


def validate_seed(articles: list[dict], relations: list[dict]) -> list[str]:
    errors: list[str] = []
    ids = [a.get("id") for a in articles]
    if len(ids) != len(set(ids)):
        errors.append("duplicate article ids")
    known = set(ids)
    for a in articles:
        if a.get("domain") not in DOMAIN_IDS:
            errors.append(f"{a.get('id')}: unknown domain {a.get('domain')}")
        if a.get("entity_type") not in ENTITY_TYPES:
            errors.append(f"{a.get('id')}: unknown entity_type {a.get('entity_type')}")
        for field in ("title", "description", "summary"):
            if not a.get(field):
                errors.append(f"{a.get('id')}: missing {field}")
    for r in relations:
        if r.get("from") not in known or r.get("to") not in known:
            errors.append(f"relation references unknown article: {r}")
        if r.get("from") == r.get("to"):
            errors.append(f"self relation: {r}")
    return errors


def _normalize_rel(r: dict) -> dict:
    return {
        "from_id": r["from"],
        "to_id": r["to"],
        "type": r.get("type", "相关"),
        "source": r.get("source", "curated"),
        "confidence": float(r.get("confidence", 1.0)),
        "note": r.get("note"),
    }


def seed_database(db: Session, seed_dir: str | None = None, force: bool = False) -> dict:
    """Insert curated articles/relations when the database is empty."""

    existing = db.scalar(select(func.count()).select_from(Article)) or 0
    if existing and not force:
        if db.scalar(select(Relation.id).where(Relation.source == "semantic").limit(1)) is None:
            build_semantic_relations(db)
            db.commit()
        return {"seeded": False, "articles": existing}

    articles, relations = load_seed_files(seed_dir)
    if not articles:
        raise ValueError("No legacy seed articles found. Set SEED_DIR or disable seeding.")
    errors = validate_seed(articles, relations)
    if errors:
        raise ValueError("Seed data invalid: " + "; ".join(errors[:12]))

    if force:
        db.query(Relation).delete()
        db.query(Article).delete()
        db.flush()

    for raw in articles:
        db.add(
            Article(
                id=raw["id"],
                wikidata_id=raw.get("wikidata_id"),
                title=raw["title"],
                title_en=raw.get("title_en"),
                description=raw["description"],
                summary=raw["summary"],
                image_url=raw.get("image_url") or f"/plates/{raw['id']}.svg",
                source_name=raw.get("source_name", "Curiosity 编辑部 · 参考中文维基百科"),
                source_url=raw.get("source_url")
                or f"https://zh.wikipedia.org/wiki/{quote(raw['title'], safe='')}",
                language=raw.get("language", "zh"),
                domain=raw["domain"],
                categories=raw.get("categories") or [raw["domain"]],
                tags=raw.get("tags") or [],
                entity_type=raw.get("entity_type", "concept"),
                attributes=raw.get("attributes") or [],
                sections=raw.get("sections") or [],
                quality=float(raw.get("quality", 0.85)),
                quality_status=raw.get("quality_status", "curated"),
                featured=bool(raw.get("featured", False)),
                license_metadata={
                    "license": "CC BY-SA 4.0",
                    "attribution": "改编自中文维基百科对应词条；完整内容请阅读原文。",
                    **(raw.get("license_metadata") or {}),
                },
                last_updated=raw.get("last_updated", "2026-12-01"),
            )
        )
    db.flush()

    seen: set[tuple[str, str, str]] = set()
    for raw in relations:
        rel = _normalize_rel(raw)
        key = (rel["from_id"], rel["to_id"], rel["type"])
        if key in seen:
            continue
        seen.add(key)
        db.add(Relation(**rel))
    db.flush()
    semantic_count = build_semantic_relations(db)
    db.commit()
    return {
        "seeded": True,
        "articles": len(articles),
        "curated_relations": len(seen),
        "semantic_relations": semantic_count,
    }
