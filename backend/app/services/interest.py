"""User interest profile: a transparent, decaying score over knowledge domains."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..models import Activity, Article, DirectoryEntry, Event, InterestScore, Preference, ReaderRule, User
from .activity import activity_query, reader_settings
from .clock import days_ago, utc_now_naive
from .domains import CATEGORY_DOMAIN, DOMAIN_IDS, domain_info

HALF_LIFE_DAYS = 21.0
PRIOR_WEIGHT = 0.22
SEED_DOMAIN_WEIGHT = 1.2
MANUAL_SPAN = 2.4  # manual slider 0..1, 0.5 is neutral -> at most +/- 1.2

EVENT_WEIGHTS = {
    "open": 1.0,
    "read": 1.6,
    "bookmark": 4.0,
    "unbookmark": 0.0,
    "like": 3.0,
    "skip": -2.0,
    "explore_related": 1.3,
    "search": 2.2,
    "impression": 0.0,
}

SOURCE_MULTIPLIERS = {
    "search": 1.35,
    "explore": 1.15,
    "related": 1.15,
    "for_you": 0.9,
    "discover": 0.85,
    "direct": 1.0,
}


def get_preference(db: Session, user: User) -> Preference:
    pref = db.get(Preference, user.id)
    if pref is None:
        pref = Preference(user_id=user.id)
        db.add(pref)
        db.flush()
    return pref


def _event_domains(event: Event, article_domains: dict[str, str]) -> list[str]:
    if event.event_type == "search":
        domains = (event.meta or {}).get("domains") or []
        return [d for d in domains if d in DOMAIN_IDS]
    domain = article_domains.get(event.item_id or "")
    return [domain] if domain else []


def compute_profile(db: Session, user: User) -> list[dict]:
    """Recompute domain weights from the full event log and persist a snapshot.

    The score is intentionally explainable:
      prior + chosen seed domains + decayed behaviour + manual adjustment.
    """

    pref = get_preference(db, user)
    events = (
        db.execute(
            select(Event).where(
                Event.user_id == user.id,
                Event.event_type.in_(list(EVENT_WEIGHTS.keys())),
            )
        )
        .scalars()
        .all()
    )
    article_domains = dict(db.execute(select(Article.id, Article.domain)).all())
    now = utc_now_naive()

    raw: dict[str, float] = {d: PRIOR_WEIGHT for d in DOMAIN_IDS}
    counts: defaultdict[str, int] = defaultdict(int)

    for event in events:
        base = EVENT_WEIGHTS.get(event.event_type, 0.0)
        if base == 0:
            continue
        domains = _event_domains(event, article_domains)
        if not domains:
            continue
        age_days = max(0.0, (now - event.timestamp).total_seconds() / 86400)
        decay = 0.5 ** (age_days / HALF_LIFE_DAYS)
        mult = SOURCE_MULTIPLIERS.get(event.source or "", 1.0)
        contribution = base * decay * mult / len(domains)
        for domain in domains:
            raw[domain] += contribution
            counts[domain] += 1

    seed_domains = [d for d in (pref.seed_domains or []) if d in DOMAIN_IDS]
    for domain in seed_domains:
        raw[domain] += SEED_DOMAIN_WEIGHT

    manual = pref.manual_weights or {}
    for domain, value in manual.items():
        if domain in raw:
            try:
                raw[domain] += (float(value) - 0.5) * 2.0 * MANUAL_SPAN
            except (TypeError, ValueError):
                continue

    raw = {d: max(0.05, v) for d, v in raw.items()}
    total = sum(raw.values()) or 1.0
    shares = {d: raw[d] / total for d in DOMAIN_IDS}

    # Persist the snapshot so the profile is a first-class, inspectable record.
    db.execute(delete(InterestScore).where(InterestScore.user_id == user.id))
    for domain in DOMAIN_IDS:
        db.add(
            InterestScore(
                user_id=user.id,
                domain=domain,
                weight=round(raw[domain], 4),
                share=round(shares[domain], 4),
                event_count=counts[domain],
                updated_at=now,
            )
        )
    db.flush()

    excluded = set(pref.excluded_domains or [])
    profile: list[dict] = []
    for domain in DOMAIN_IDS:
        info = domain_info(domain)
        profile.append(
            {
                "domain": domain,
                "name": info["name"],
                "name_en": info["name_en"],
                "color": info["color"],
                "weight": round(raw[domain], 4),
                "share": round(shares[domain], 4),
                "event_count": counts[domain],
                "manual": float(manual.get(domain, 0.5)),
                "is_seed": domain in seed_domains,
                "excluded": domain in excluded,
            }
        )
    profile.sort(key=lambda item: item["share"], reverse=True)
    return profile


def profile_shares(profile: list[dict]) -> dict[str, float]:
    return {item["domain"]: item["share"] for item in profile}


def top_domains(profile: list[dict], limit: int = 3) -> list[str]:
    return [item["domain"] for item in profile[:limit]]



def bookmark_strength(row: DirectoryEntry, now: datetime) -> float:
    """A snapshot refresh alone does not change the interest timestamp."""
    return (3 if row.snapshot["favorite"] else 1) * 0.5 ** (days_ago(row.updated_at, now) / 30)


def _reading_strength(event: Activity, now: datetime) -> float:
    # Opening the external original is a signal of interest, not evidence of
    # completion. Passive impressions and a long time on the page add nothing.
    if event.event_type == "read":
        base = {"search": 0.8, "related": 0.65, "daily": 0.35}.get(event.source, 0.45)
    else:
        base = {"search": 0.25, "related": 0.4}.get(event.source, 0)
    return base * 0.5 ** (days_ago(event.timestamp, now) / 30)


def rules_for(db: Session, uid: str) -> dict[str, str]:
    return dict(db.execute(select(ReaderRule.target, ReaderRule.action).where(ReaderRule.user_id == uid)).all())


def set_rule(db: Session, uid: str, target: str, action: str | None) -> None:
    rule = db.get(ReaderRule, (uid, target))
    if action is None:
        if rule:
            db.delete(rule)
    elif rule:
        rule.action = action
    else:
        db.add(ReaderRule(user_id=uid, target=target, action=action))
    db.flush()


def directory_interest(db: Session, user: User, now: datetime | None = None) -> dict:
    """One live profile for the settings UI and daily generation; no derived history stored."""
    now = now or utc_now_naive()
    pref = get_preference(db, user)
    rules = rules_for(db, user.id)
    excluded = set(pref.excluded_domains or [])
    manual = pref.manual_weights or {}
    seeds = pref.seed_domains or []
    origins = {}
    for row in db.scalars(select(DirectoryEntry).where(DirectoryEntry.user_id == user.id)):
        category = row.snapshot.get("category")
        origins[row.pageid] = {
            "pageid": row.pageid, "qid": row.snapshot.get("qid"), "title": row.snapshot["title"],
            "domain": CATEGORY_DOMAIN.get(category), "category": category,
            "signal": "favorite" if row.snapshot["favorite"] else "saved",
            "base": bookmark_strength(row, now),
        }
    # At most one contribution per page. Explicit saves always supersede
    # implicit signals. Repeated clicks cannot accumulate into a favorite.
    if reader_settings(db, user.id)["history_enabled"]:
        for event in db.scalars(activity_query(user.id).limit(500)):
            existing = origins.get(event.pageid)
            strength = _reading_strength(event, now)
            if not strength or existing and ("title" in existing or strength <= existing["base"]):
                continue
            origins[event.pageid] = {
                "pageid": event.pageid, "qid": event.qid, "domain": None, "category": None,
                "signal": event.event_type, "source": event.source, "base": strength,
            }
    totals, counts = defaultdict(float), defaultdict(int)
    for origin in origins.values():
        key = origin["domain"]
        pageid = origin["pageid"]
        rule = rules.get(f"origin:{pageid}")
        origin["excluded"] = rule == "exclude"
        origin["reduced"] = rule == "reduce"
        factor = 0.25 if origin["reduced"] else 1
        if origin["excluded"] or key in excluded or rules.get(f"page:{pageid}") == "hide":
            factor = 0
        origin["weight"] = round(origin["base"] * factor * 2 * manual.get(key, 0.5), 6)
        origin["base"] = round(origin["base"], 6)
        totals[key] += origin["weight"]
        counts[key] += 1

    profile = []
    for key in DOMAIN_IDS:
        info = domain_info(key)
        level = manual.get(key, 0.5)
        topic = (2 * level if key in seeds else 0) + max(0, 2 * level - 1)
        if key in excluded:
            topic = 0
        if rules.get("topic:" + key) == "reduce":
            topic *= 0.25
        profile.append({
            "domain": key, "name": info["name"], "name_en": info["name_en"], "color": info["color"],
            "manual": level, "is_seed": key in seeds, "excluded": key in excluded, "event_count": counts[key],
            "weight": round(totals[key] + topic, 6), "topic_weight": round(topic, 6),
        })
    total = sum(p["weight"] for p in profile) + totals[None]
    for item in profile:
        item["share"] = round(item["weight"] / total, 4) if total else 0
    return {
        "origins": sorted(origins.values(), key=lambda p: (-p["weight"], p["pageid"])),
        "profile": sorted(profile, key=lambda p: -p["weight"]),
        "seed_domains": seeds, "manual_weights": manual, "excluded_domains": sorted(excluded),
        "cold_start": not total, "unclassified_share": round(totals[None] / total, 4) if total else 0,
        "rules": rules,
    }
