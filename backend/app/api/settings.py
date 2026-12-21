"""Interest profile editing and recommendation preferences."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Preference, ReaderOptions, User, utcnow
from ..services.daily import forget_batch
from ..services.activity import reader_settings
from ..schemas import PreferencePatch, ProfilePatch
from ..serializers import iso_z
from ..services.domains import DOMAIN_IDS
from ..services.interest import compute_profile, get_preference
from ..services.recommendation import invalidate_today

router = APIRouter(prefix="/api", tags=["settings"])


def preference_public(db: Session, pref: Preference) -> dict:
    return {
        **reader_settings(db, pref.user_id),
        "daily_count": pref.daily_count,
        "interest_ratio": pref.interest_ratio,
        "cross_domain_ratio": pref.cross_domain_ratio,
        "random_ratio": pref.random_ratio,
        "seed_domains": pref.seed_domains or [],
        "excluded_domains": pref.excluded_domains or [],
        "manual_weights": pref.manual_weights or {},
        "theme": pref.theme,
        "daily_reminder": pref.daily_reminder,
        "reminder_time": pref.reminder_time,
        "weekly_digest": pref.weekly_digest,
        "updated_at": iso_z(pref.updated_at),
    }


def _profile_payload(db: Session, user: User) -> dict:
    pref = get_preference(db, user)
    profile = compute_profile(db, user)
    return {
        "profile": profile,
        "seed_domains": pref.seed_domains or [],
        "excluded_domains": pref.excluded_domains or [],
        "manual_weights": pref.manual_weights or {},
        "cold_start": all(item["event_count"] == 0 for item in profile)
        and not pref.seed_domains,
    }


@router.get("/profile")
def get_profile(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    payload = _profile_payload(db, user)
    db.commit()
    return payload


def _clean_domain_list(values: list[str]) -> list[str]:
    seen: list[str] = []
    for value in values:
        if value not in DOMAIN_IDS:
            raise HTTPException(status_code=422, detail=f"未知的知识领域: {value}")
        if value not in seen:
            seen.append(value)
    return seen


@router.patch("/profile")
def update_profile(
    payload: ProfilePatch,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    pref = get_preference(db, user)
    if payload.manual_weights is not None:
        cleaned: dict[str, float] = {}
        for domain, value in payload.manual_weights.items():
            if domain not in DOMAIN_IDS:
                raise HTTPException(status_code=422, detail=f"未知的知识领域: {domain}")
            try:
                cleaned[domain] = round(min(1.0, max(0.0, float(value))), 4)
            except (TypeError, ValueError):
                raise HTTPException(status_code=422, detail="权重必须是 0 到 1 之间的数字")
        pref.manual_weights = cleaned
    if payload.seed_domains is not None:
        pref.seed_domains = _clean_domain_list(payload.seed_domains)
    if payload.excluded_domains is not None:
        pref.excluded_domains = _clean_domain_list(payload.excluded_domains)
    pref.updated_at = utcnow()
    db.flush()
    compute_profile(db, user)
    invalidate_today(db, user.id)
    forget_batch(db, user.id)
    db.commit()
    return _profile_payload(db, user)


@router.get("/preferences")
def get_preferences(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return preference_public(db, get_preference(db, user))


@router.patch("/preferences")
def update_preferences(
    payload: PreferencePatch,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    pref = get_preference(db, user)
    rec_changed = False
    if payload.history_enabled is not None or payload.retain_daily is not None:
        options = db.get(ReaderOptions, user.id)
        if not options:
            options = ReaderOptions(user_id=user.id, history_enabled=False, history_version=0)
            db.add(options)
        if payload.history_enabled is not None and options.history_enabled != payload.history_enabled:
            options.history_enabled = payload.history_enabled
            options.history_version += 1
            rec_changed = True
        if payload.retain_daily is not None and options.retain_daily != payload.retain_daily:
            options.retain_daily = payload.retain_daily
            rec_changed = True

    if payload.daily_count is not None:
        pref.daily_count = payload.daily_count
        rec_changed = True

    ratio_fields = ("interest_ratio", "cross_domain_ratio", "random_ratio")
    if any(getattr(payload, field) is not None for field in ratio_fields):
        values = {}
        for field in ratio_fields:
            provided = getattr(payload, field)
            values[field] = float(provided if provided is not None else getattr(pref, field))
        total = sum(max(0.0, v) for v in values.values())
        if total <= 0:
            raise HTTPException(status_code=422, detail="三种推荐的占比不能全为 0")
        normalized = {field: max(0.0, v) / total for field, v in values.items()}
        # make the rounded values add up exactly to 1.0
        rounded = {field: round(v, 4) for field, v in normalized.items()}
        rounded["random_ratio"] = round(1.0 - rounded["interest_ratio"] - rounded["cross_domain_ratio"], 4)
        for field, value in rounded.items():
            setattr(pref, field, value)
        rec_changed = True

    for field in ("theme", "daily_reminder", "reminder_time", "weekly_digest"):
        value = getattr(payload, field)
        if value is not None:
            setattr(pref, field, value)
    pref.updated_at = utcnow()
    db.flush()
    if rec_changed:
        forget_batch(db, user.id)
        invalidate_today(db, user.id)
    db.commit()
    return preference_public(db, pref)
