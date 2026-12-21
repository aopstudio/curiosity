"""Small functions that turn ORM rows into API payloads."""

from __future__ import annotations

from datetime import datetime, timezone

from .models import Article, Event, Reading, Relation
from .services.domains import ENTITY_TYPES, RELATION_SOURCES, domain_info


def iso_z(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def user_public(user) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "display_name": user.display_name,
        "is_guest": user.is_guest,
        "created_at": iso_z(user.created_at),
        "last_seen_at": iso_z(user.last_seen_at),
    }


def compact_article(
    article: Article,
    *,
    bookmarked: bool = False,
    read: bool = False,
) -> dict:
    return {
        "id": article.id,
        "title": article.title,
        "title_en": article.title_en,
        "description": article.description,
        "summary": article.summary,
        "domain": article.domain,
        "domain_name": domain_info(article.domain)["name"],
        "domain_color": domain_info(article.domain)["color"],
        "entity_type": article.entity_type,
        "entity_type_name": ENTITY_TYPES.get(article.entity_type, {}).get("name", ""),
        "image_url": article.image_url,
        "tags": article.tags or [],
        "quality": article.quality,
        "featured": article.featured,
        "bookmarked": bookmarked,
        "read": read,
    }


def relation_public(
    relation: Relation,
    current_article_id: str,
    other: Article,
    *,
    bookmarked: bool = False,
    read: bool = False,
) -> dict:
    direction = "out" if relation.from_id == current_article_id else "in"
    return {
        "article": compact_article(other, bookmarked=bookmarked, read=read),
        "type": relation.type,
        "source": relation.source,
        "source_label": RELATION_SOURCES.get(relation.source, relation.source),
        "confidence": relation.confidence,
        "note": relation.note,
        "direction": direction,
    }


def article_detail(
    article: Article,
    relations: list[dict],
    *,
    bookmarked: bool = False,
    reading: Reading | None = None,
) -> dict:
    info = domain_info(article.domain)
    return {
        "id": article.id,
        "wikidata_id": article.wikidata_id,
        "title": article.title,
        "title_en": article.title_en,
        "description": article.description,
        "summary": article.summary,
        "image_url": article.image_url,
        "source_url": article.source_url,
        "source_name": article.source_name,
        "language": article.language,
        "domain": article.domain,
        "domain_info": info,
        "categories": article.categories or [article.domain],
        "tags": article.tags or [],
        "entity_type": article.entity_type,
        "entity_type_name": ENTITY_TYPES.get(article.entity_type, {}).get("name", ""),
        "attributes": article.attributes or [],
        "sections": article.sections or [],
        "quality": article.quality,
        "quality_status": article.quality_status,
        "featured": article.featured,
        "license_metadata": article.license_metadata or {},
        "last_updated": article.last_updated,
        "bookmarked": bookmarked,
        "reading": (
            {
                "first_seen_at": iso_z(reading.first_seen_at),
                "last_seen_at": iso_z(reading.last_seen_at),
                "view_count": reading.view_count,
                "seconds_spent": reading.seconds_spent,
                "completed": reading.completed,
            }
            if reading
            else None
        ),
        "relations": relations,
    }


def event_public(event: Event) -> dict:
    return {
        "id": event.id,
        "item_id": event.item_id,
        "event_type": event.event_type,
        "timestamp": iso_z(event.timestamp),
        "source": event.source,
        "session_id": event.session_id,
        "metadata": event.meta or {},
    }
