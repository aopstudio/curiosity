"""Recommendation engine.

The pipeline mirrors the product plan's modules in one readable file:
candidate generation -> graph & interest ranking -> diversity / novelty -> reason.
Everything runs locally and deterministically per user + day, with an explainable reason
attached to every pick.
"""

from __future__ import annotations

import hashlib
import random
import secrets
from collections import defaultdict
from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..models import (
    Article,
    Bookmark,
    DailyRecommendation,
    Event,
    Preference,
    Reading,
    Relation,
    User,
)
from ..serializers import compact_article, iso_z
from .clock import app_today, utc_now_naive
from .domains import domain_info
from .interest import compute_profile, get_preference, profile_shares

KIND_INTEREST = "interest"
KIND_CROSS = "cross_domain"
KIND_RANDOM = "random"
KIND_STARTER = "starter"

KIND_LABELS = {
    KIND_INTEREST: "兴趣延伸",
    KIND_CROSS: "跨领域",
    KIND_RANDOM: "随机发现",
    KIND_STARTER: "新旅程",
}


# --------------------------------------------------------------------------- context
def build_context(db: Session, user: User, ignore_reads: bool = False) -> dict:
    pref = get_preference(db, user)
    profile = compute_profile(db, user)
    shares = profile_shares(profile)
    articles = db.execute(select(Article)).scalars().all()
    by_id = {a.id: a for a in articles}
    now = utc_now_naive()

    readings = db.execute(select(Reading).where(Reading.user_id == user.id)).scalars().all()
    read_ids = set() if ignore_reads else {r.article_id for r in readings}
    bookmarks = db.execute(select(Bookmark).where(Bookmark.user_id == user.id)).scalars().all()
    bookmark_ids = set() if ignore_reads else {b.article_id for b in bookmarks}

    # Recency-weighted anchors: recently read or bookmarked articles.
    anchors: dict[str, float] = {}
    for reading in readings:
        age = max(0.0, (now - reading.last_seen_at).total_seconds() / 86400)
        if age <= 60:
            anchors[reading.article_id] = max(anchors.get(reading.article_id, 0.0), 0.5 ** (age / 30.0))
    for bookmark in bookmarks:
        age = max(0.0, (now - bookmark.created_at).total_seconds() / 86400)
        if age <= 60:
            anchors[bookmark.article_id] = max(
                anchors.get(bookmark.article_id, 0.0), 0.8 * (0.5 ** (age / 30.0))
            )

    # keep the ten strongest anchors
    anchors = dict(sorted(anchors.items(), key=lambda kv: kv[1], reverse=True)[:10])

    adjacency: dict[str, list[dict]] = defaultdict(list)
    for rel in db.execute(select(Relation)).scalars().all():
        if rel.from_id not in by_id or rel.to_id not in by_id:
            continue
        adjacency[rel.from_id].append(
            {
                "other": rel.to_id,
                "type": rel.type,
                "source": rel.source,
                "confidence": rel.confidence,
                "note": rel.note,
            }
        )
        adjacency[rel.to_id].append(
            {
                "other": rel.from_id,
                "type": rel.type,
                "source": rel.source,
                "confidence": rel.confidence,
                "note": rel.note,
            }
        )

    skipped: set[str] = set()
    skip_cutoff = now - timedelta(days=30)
    skip_rows = db.execute(
        select(Event.item_id).where(
            Event.user_id == user.id,
            Event.event_type == "skip",
            Event.timestamp >= skip_cutoff,
        )
    ).all()
    for (item_id,) in skip_rows:
        if item_id:
            skipped.add(item_id)

    today = app_today()
    shown_window_start = (today - timedelta(days=10)).isoformat()
    shown_rows = db.execute(
        select(DailyRecommendation.article_id, func.count())
        .where(
            DailyRecommendation.user_id == user.id,
            DailyRecommendation.date >= shown_window_start,
            DailyRecommendation.date < today.isoformat(),
        )
        .group_by(DailyRecommendation.article_id)
    ).all()
    shown = {article_id: count for article_id, count in shown_rows}

    seed_domains = [d for d in (getattr(pref, "seed_domains", None) or []) if d in shares]
    excluded = set(pref.excluded_domains or [])
    cold_start = not read_ids and not bookmark_ids and not seed_domains
    ranked_domains = sorted(shares.items(), key=lambda kv: kv[1], reverse=True)
    top = [d for d, _ in ranked_domains[:3]]

    return {
        "pref": pref,
        "profile": profile,
        "shares": shares,
        "articles": articles,
        "by_id": by_id,
        "read_ids": read_ids,
        "bookmark_ids": bookmark_ids,
        "anchors": anchors,
        "adjacency": adjacency,
        "skipped": skipped,
        "shown": shown,
        "seed_domains": seed_domains,
        "excluded": excluded,
        "cold_start": cold_start,
        "top_domains": top,
    }


def _best_anchor(ctx: dict, candidate: Article) -> dict | None:
    best: dict | None = None
    for anchor_id, anchor_weight in ctx["anchors"].items():
        if anchor_id == candidate.id:
            continue
        for rel in ctx["adjacency"].get(anchor_id, []):
            if rel["other"] != candidate.id:
                continue
            strength = rel["confidence"] * anchor_weight
            if rel["source"] == "semantic":
                strength *= 0.72
            if best is None or strength > best["weight"]:
                best = {**rel, "anchor_id": anchor_id, "weight": strength}
    return best


def _reason(ctx: dict, article: Article, anchor: dict | None, kind: str) -> str:
    domain_name = domain_info(article.domain)["name"]
    anchor_article = ctx["by_id"].get(anchor["anchor_id"]) if anchor else None
    if ctx["cold_start"] and kind == KIND_STARTER:
        if ctx["seed_domains"] and article.domain in ctx["seed_domains"]:
            return f"你为旅程选了一个好起点：「{domain_name}」。从一个概念开始慢慢走。"
        return "新旅程的第一页：不妨从这个陌生的概念开始。"
    if anchor_article:
        if kind == KIND_CROSS:
            return f"跨一步：从《{anchor_article.title}》经由「{anchor['type']}」来到「{domain_name}」。"
        return f"从你读过的《{anchor_article.title}》延伸：你们通过「{anchor['type']}」相连。"
    if kind == KIND_CROSS:
        return f"换个领域看看「{domain_name}」——你最近很少走到这里。"
    if kind == KIND_RANDOM:
        return f"偶然走入「{domain_name}」：离开熟悉的路，看看另一片知识。"
    return f"「{domain_name}」是你近期常探索的领域，这是它的一条深入线索。"


def _ranked(ctx: dict, exclude_ids: set[str], rng: random.Random) -> dict[str, list[dict]]:
    pref: Preference = ctx["pref"]
    shares = ctx["shares"]
    excluded = ctx["excluded"]
    cold = ctx["cold_start"]
    seed_domains = ctx["seed_domains"]
    top_domains = ctx["top_domains"]

    candidates = [
        a
        for a in ctx["articles"]
        if a.id not in exclude_ids
        and a.id not in ctx["read_ids"]
        and a.id not in ctx["bookmark_ids"]
        and a.domain not in excluded
    ]
    # If the user has read (almost) everything, allow revisiting old favourites.
    if not candidates:
        candidates = [
            a for a in ctx["articles"] if a.id not in exclude_ids and a.domain not in excluded
        ]

    interest: list[dict] = []
    cross: list[dict] = []
    random_pool: list[dict] = []
    for article in candidates:
        share = shares.get(article.domain, 0.0)
        anchor = _best_anchor(ctx, article)
        jitter = rng.random() * 0.45
        repeat_penalty = 0.55 * ctx["shown"].get(article.id, 0)
        skip_penalty = 3.2 if article.id in ctx["skipped"] else 0.0

        interest_score = (
            share * 7.0
            + article.quality * 1.2
            + (anchor["weight"] * 3.4 if anchor else 0.0)
            - repeat_penalty
            - skip_penalty
            + jitter
        )
        if cold and seed_domains:
            if article.domain in seed_domains:
                interest_score += 2.5
            else:
                interest_score -= 1.0
        interest.append(
            {
                "article_id": article.id,
                "domain": article.domain,
                "kind": KIND_STARTER if cold else KIND_INTEREST,
                "score": round(interest_score, 4),
                "reason": _reason(ctx, article, anchor, KIND_STARTER if cold else KIND_INTEREST),
            }
        )

        if cold:
            is_cross = article.domain not in (seed_domains or top_domains[:1])
        else:
            is_cross = article.domain not in top_domains
        if is_cross:
            cross_score = (
                article.quality * 1.1
                + (anchor["weight"] * 3.8 if anchor else 0.0)
                + share * 1.3
                - repeat_penalty
                - skip_penalty
                + jitter
            )
            cross.append(
                {
                    "article_id": article.id,
                    "domain": article.domain,
                    "kind": KIND_CROSS,
                    "score": round(cross_score, 4),
                    "reason": _reason(ctx, article, anchor, KIND_CROSS),
                }
            )

        novelty_weight = (0.3 + article.quality) * (1.3 - min(share, 0.6))
        random_pool.append(
            {
                "article_id": article.id,
                "domain": article.domain,
                "kind": KIND_RANDOM,
                "score": round(article.quality, 4),
                "reason": _reason(ctx, article, None, KIND_RANDOM),
                "_order": rng.random() ** (1.0 / max(0.05, novelty_weight)),
            }
        )

    interest.sort(key=lambda c: c["score"], reverse=True)
    cross.sort(key=lambda c: c["score"], reverse=True)
    random_pool.sort(key=lambda c: c["_order"], reverse=True)
    for item in random_pool:
        item.pop("_order", None)
    interest_key = KIND_STARTER if cold else KIND_INTEREST
    return {interest_key: interest, KIND_CROSS: cross, KIND_RANDOM: random_pool}


def _quotas(pref: Preference) -> dict[str, int]:
    total = max(3, min(12, int(pref.daily_count or 6)))
    cross = int(round(total * float(pref.cross_domain_ratio or 0.0)))
    rnd = int(round(total * float(pref.random_ratio or 0.0)))
    if float(pref.random_ratio or 0.0) > 0 and total >= 3:
        rnd = max(1, rnd)
    cross = max(0, min(cross, total - 1))
    rnd = max(0, min(rnd, total - cross))
    interest = total - cross - rnd
    return {KIND_INTEREST: interest, KIND_CROSS: cross, KIND_RANDOM: rnd}


def _select(ctx: dict, ranked: dict[str, list[dict]], quotas: dict[str, int]) -> list[dict]:
    selected: list[dict] = []
    chosen: set[str] = set()
    interest_key = KIND_STARTER if ctx["cold_start"] else KIND_INTEREST

    def take(pool_key: str, count: int, max_per_domain: int | None = None) -> int:
        taken = 0
        per_domain: dict[str, int] = defaultdict(int)
        for candidate in ranked.get(pool_key, []):
            if taken >= count:
                break
            if candidate["article_id"] in chosen:
                continue
            if max_per_domain is not None and per_domain[candidate["domain"]] >= max_per_domain:
                continue
            selected.append(candidate)
            chosen.add(candidate["article_id"])
            per_domain[candidate["domain"]] += 1
            taken += 1
        return taken

    take(interest_key, quotas[KIND_INTEREST], max_per_domain=2)
    take(KIND_CROSS, quotas[KIND_CROSS], max_per_domain=1)
    take(KIND_RANDOM, quotas[KIND_RANDOM])

    total = sum(quotas.values())
    if len(selected) < total:
        # relax the per-domain cap, then fill from any pool
        for key in (interest_key, KIND_CROSS, KIND_RANDOM, KIND_INTEREST):
            if len(selected) >= total:
                break
            take(key, total - len(selected))
        if len(selected) < total:
            for key in (interest_key, KIND_CROSS, KIND_RANDOM):
                if len(selected) >= total:
                    break
                for candidate in ranked.get(key, []):
                    if len(selected) >= total:
                        break
                    if candidate["article_id"] in chosen:
                        continue
                    selected.append(candidate)
                    chosen.add(candidate["article_id"])
    return selected[:total]


def _seed_for(user_id: str, date_str: str) -> int:
    digest = hashlib.sha256(f"{user_id}:{date_str}".encode()).digest()
    return int.from_bytes(digest[:8], "big") % (2**31 - 1)


def _make_rows(db: Session, user: User, day: str, refresh: bool) -> list[DailyRecommendation]:
    ctx = build_context(db, user)
    quotas = _quotas(ctx["pref"])
    rng_seed = secrets.randbelow(2**31 - 1) if refresh else _seed_for(user.id, day)
    rng = random.Random(rng_seed)
    ranked = _ranked(ctx, set(), rng)
    picks = _select(ctx, ranked, quotas)

    total = sum(quotas.values())
    if len(picks) < total:
        # Fall back to re-visiting old favourites when almost everything is read.
        ctx2 = build_context(db, user, ignore_reads=True)
        ranked2 = _ranked(ctx2, {p["article_id"] for p in picks}, rng)
        for pool in (ranked2.get(KIND_STARTER if ctx2["cold_start"] else KIND_INTEREST, []),
                     ranked2.get(KIND_CROSS, []), ranked2.get(KIND_RANDOM, []),
                     ranked2.get(KIND_INTEREST, [])):
            for candidate in pool:
                if len(picks) >= total:
                    break
                if any(p["article_id"] == candidate["article_id"] for p in picks):
                    continue
                item = dict(candidate)
                item["reason"] = "旧友重访：" + item["reason"]
                picks.append(item)

    rows: list[DailyRecommendation] = []
    for index, pick in enumerate(picks, start=1):
        row = DailyRecommendation(
            user_id=user.id,
            date=day,
            article_id=pick["article_id"],
            kind=pick["kind"],
            rank=index,
            reason=pick["reason"],
            score=pick["score"],
            seed=rng_seed,
            generated_at=utc_now_naive(),
        )
        db.add(row)
        rows.append(row)
    db.flush()
    return rows


def get_daily(
    db: Session, user: User, day: str | None = None, refresh: bool = False
) -> list[DailyRecommendation]:
    date_str = day or app_today().isoformat()
    rows = (
        db.execute(
            select(DailyRecommendation)
            .where(DailyRecommendation.user_id == user.id, DailyRecommendation.date == date_str)
            .order_by(DailyRecommendation.rank.asc())
        )
        .scalars()
        .all()
    )
    if rows and not refresh:
        return rows
    if rows:
        db.execute(
            delete(DailyRecommendation).where(
                DailyRecommendation.user_id == user.id, DailyRecommendation.date == date_str
            )
        )
        db.flush()
    rows = _make_rows(db, user, date_str, refresh=refresh)
    db.commit()
    return rows


def invalidate_today(db: Session, user_id: str) -> None:
    db.execute(
        delete(DailyRecommendation).where(
            DailyRecommendation.user_id == user_id,
            DailyRecommendation.date == app_today().isoformat(),
        )
    )
    db.flush()


def replace_skipped(
    db: Session, user: User, day: str, article_id: str
) -> DailyRecommendation | None:
    rows = (
        db.execute(
            select(DailyRecommendation)
            .where(DailyRecommendation.user_id == user.id, DailyRecommendation.date == day)
            .order_by(DailyRecommendation.rank.asc())
        )
        .scalars()
        .all()
    )
    row = next((r for r in rows if r.article_id == article_id), None)
    if row is None:
        return None
    row.feedback = "skip"
    current_ids = {r.article_id for r in rows} - {article_id}
    ctx = build_context(db, user)
    rng = random.Random(secrets.randbelow(2**31 - 1))
    ranked = _ranked(ctx, current_ids, rng)
    pool = ranked.get(row.kind, [])
    if not pool:
        order = (
            [KIND_STARTER if ctx["cold_start"] else KIND_INTEREST, KIND_CROSS, KIND_RANDOM, KIND_INTEREST]
        )
        for key in order:
            if ranked.get(key):
                pool = ranked[key]
                break
    if not pool:
        db.commit()
        return row
    pick = pool[0]
    row.article_id = pick["article_id"]
    row.reason = pick["reason"]
    row.score = pick["score"]
    row.feedback = None
    row.generated_at = utc_now_naive()
    db.commit()
    return row


def recommendations_public(
    db: Session, user: User, rows: list[DailyRecommendation]
) -> list[dict]:
    article_ids = [r.article_id for r in rows]
    articles = {
        a.id: a
        for a in db.execute(select(Article).where(Article.id.in_(article_ids))).scalars().all()
    } if article_ids else {}
    bookmarks = {
        b.article_id
        for b in db.execute(select(Bookmark).where(Bookmark.user_id == user.id)).scalars().all()
    }
    out: list[dict] = []
    for row in rows:
        article = articles.get(row.article_id)
        if not article:
            continue
        out.append(
            {
                "article": compact_article(
                    article, bookmarked=article.id in bookmarks, read=False
                ),
                "kind": row.kind,
                "kind_label": KIND_LABELS.get(row.kind, row.kind),
                "reason": row.reason,
                "score": row.score,
                "rank": row.rank,
                "feedback": row.feedback,
                "date": row.date,
                "generated_at": iso_z(row.generated_at),
            }
        )
    return out


def preview_picks(db: Session, user: User, count: int = 3) -> list[dict]:
    """Picks for the weekly digest, without writing to the daily table."""

    ctx = build_context(db, user)
    pref: Preference = ctx["pref"]
    total = max(1, count)
    cross = int(round(total * float(pref.cross_domain_ratio or 0.3)))
    rnd = 1 if total >= 3 else 0
    if cross + rnd > total - 1 and total > 1:
        cross = max(0, total - 1 - rnd)
    quotas = {KIND_INTEREST: total - cross - rnd, KIND_CROSS: cross, KIND_RANDOM: rnd}
    week_seed = f"{user.id}:weekly:{app_today().isocalendar()[:2]}"
    rng = random.Random(int(hashlib.sha256(week_seed.encode()).hexdigest()[:8], 16))
    ranked = _ranked(ctx, set(), rng)
    picks = _select(ctx, ranked, quotas)
    articles = {
        a.id: a
        for a in db.execute(
            select(Article).where(Article.id.in_([p["article_id"] for p in picks]))
        ).scalars().all()
    } if picks else {}
    out = []
    for pick in picks:
        article = articles.get(pick["article_id"])
        if not article:
            continue
        out.append(
            {
                "article": compact_article(article),
                "kind": pick["kind"],
                "kind_label": KIND_LABELS.get(pick["kind"], pick["kind"]),
                "reason": pick["reason"],
                "score": pick["score"],
            }
        )
    return out
