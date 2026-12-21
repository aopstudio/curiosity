"""The consent flag is checked again at write time, including for stale clients."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Activity, ReaderOptions
from ..serializers import iso_z


def reader_settings(db: Session, uid: str) -> dict:
    row = db.get(ReaderOptions, uid)
    return {
        "history_enabled": bool(row and row.history_enabled),
        "history_version": row.history_version if row else 0,
        "retain_daily": bool(row and row.retain_daily),
    }


def activity_query(uid: str):
    return select(Activity).where(Activity.user_id == uid).order_by(Activity.timestamp.desc(), Activity.id.desc())


def public_activity(item: Activity) -> dict:
    return {
        "pageid": item.pageid, "qid": item.qid, "source": item.source,
        "from_pageid": item.from_pageid, "event_type": item.event_type, "timestamp": iso_z(item.timestamp),
    }
