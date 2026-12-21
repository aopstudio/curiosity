"""Short-lived per-account order for live picks. No encyclopedia text is stored."""
import hashlib
import json
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import settings
from ..models import DirectoryBatch, ReaderOptions, User, new_id
from .activity import reader_settings
from .clock import app_today
from .domains import DOMAIN_IDS
from .interest import directory_interest, get_preference


class Pick(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    pageid: int = Field(gt=0, le=2147483647)
    kind: Literal["random", "interest", "cross"]
    reason: Literal["random", "peer", "mention", "link", "topic"]
    origin: int | None = Field(None, gt=0, le=2147483647)
    topic: str | None = None
    domain: str | None = None

    @model_validator(mode="after")
    def check_evidence(self):
        if any(d is not None and d not in DOMAIN_IDS for d in [self.topic, self.domain]):
            raise ValueError("未知领域")
        if self.reason == "random":
            valid = self.kind == "random" and not self.topic and not self.origin
        elif self.reason == "topic":
            valid = self.kind != "random" and self.topic and not self.origin
        else:
            valid = self.kind != "random" and self.origin and not self.topic
        if not valid:
            raise ValueError("推荐来源与依据不一致")
        return self


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    version: str = Field(max_length=32)
    revision: str | None = Field(max_length=32)
    items: list[Pick] = Field(max_length=12)


class Feedback(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: str = Field(pattern=r"^((page|origin):[1-9][0-9]{0,9}|topic:[a-z]+)$", max_length=64)
    action: Literal["hide", "reduce"] | None

    @model_validator(mode="after")
    def check_target(self):
        scope, key = self.target.split(":")
        if (scope == "topic" and key not in DOMAIN_IDS) or (scope != "topic" and int(key) > 2147483647):
            raise ValueError("无效的反馈目标")
        if self.action and (self.action == "hide") != (scope == "page"):
            raise ValueError("反馈类型与对象不一致")
        return self


def forget_batch(db: Session, uid: str):
    db.execute(delete(DirectoryBatch).where(DirectoryBatch.user_id == uid))


def expire_batches(db: Session):
    db.execute(delete(DirectoryBatch).where(DirectoryBatch.date < app_today().isoformat()))


def eligible(items: list[dict], profile: dict) -> list[dict]:
    origins = {o["pageid"]: o for o in profile["origins"]}
    topics = {d["domain"] for d in profile["profile"] if d["topic_weight"] > 0}
    excluded = set(profile["excluded_domains"])
    accepted = {}
    for item in items:
        pid = item["pageid"]
        origin = origins.get(item.get("origin"))
        domain, topic = item.get("domain"), item.get("topic")
        if (pid in accepted or pid == item.get("origin") or domain in excluded
                or "title" in origins.get(pid, {}) or profile["rules"].get(f"page:{pid}") == "hide"):
            continue
        if item.get("origin") and (not origin or origin["weight"] <= 0):
            continue
        if topic and topic not in topics:
            continue
        if item["kind"] == "cross":
            source = topic or (origin and origin["domain"])
            if not source or not domain or source == domain:
                continue
        accepted[pid] = item
    return list(accepted.values())


def daily_context(db: Session, user: User) -> dict:
    today = app_today().isoformat()
    pref = get_preference(db, user)
    options = reader_settings(db, user.id)
    profile = directory_interest(db, user)
    ratios = {k: getattr(pref, k) for k in ("daily_count", "interest_ratio", "cross_domain_ratio", "random_ratio")}
    # No click timestamps in this fingerprint. Reading a pick must not reshuffle
    # the rest of the day. Only explicit settings/consent and rollover do so.
    state = [user.id, today, ratios, options, pref.seed_domains, pref.manual_weights, pref.excluded_domains,
             sorted(k for k, v in profile["rules"].items() if v == "exclude")]
    version = hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()[:32]
    row = db.get(DirectoryBatch, user.id)
    if row and (not options["retain_daily"] or row.date != today or row.version != version):
        db.delete(row)
        db.flush()
        row = None
    return {
        "user_id": user.id, "date": today, "timezone": settings.app_timezone, "version": version,
        "revision": row.revision if row else None, "retain_daily": options["retain_daily"],
        "items": eligible(row.items, profile) if row else [],
        "profile": profile, "preferences": ratios, "enabled": settings.wikipedia_enabled,
    }


def save_batch(db: Session, user: User, batch: Batch):
    guard = update(ReaderOptions).where(ReaderOptions.user_id == user.id, ReaderOptions.retain_daily.is_(True))
    if not db.execute(guard.values(retain_daily=True)).rowcount:
        raise HTTPException(403, "未允许跨设备保留今日推荐")
    current = daily_context(db, user)
    if any(getattr(batch, k) != current[k] for k in ("date", "version", "revision")):
        raise HTTPException(409, "日期、偏好或推荐已变化，请重新加载")
    items = [pick.model_dump(exclude_none=True) for pick in batch.items]
    if len(items) > current["preferences"]["daily_count"] or items != eligible(items, current["profile"]):
        raise HTTPException(422, "推荐重复、超出上限或来源失效")
    revision = new_id()
    db.merge(DirectoryBatch(user_id=user.id, date=batch.date, version=batch.version, revision=revision, items=items))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "今日推荐已在其他设备上更新") from exc
    return {"revision": revision}
