"""The consent flag is checked again at write time, including for stale clients."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Activity, ActivityStep, ReaderOptions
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


def atlas_rows(db: Session, uid: str, *, opens_only: bool = True):
    """Oldest first. Recover old links only when an explicit source page was recorded."""
    query = (select(Activity, ActivityStep)
             .outerjoin(ActivityStep)
             .where(Activity.user_id == uid)
             .order_by(Activity.timestamp, Activity.id))
    if opens_only:
        query = query.where(Activity.event_type == "open")
    latest = {}
    for event, step in db.execute(query.execution_options(yield_per=500)):
        parent = step.parent_id if step else None
        if not parent:
            if event.event_type == "read":
                parent = latest.get(event.pageid)
            elif event.source == "related":
                parent = latest.get(event.from_pageid)
        if event.event_type == "open":
            latest[event.pageid] = event.id
        yield {**public_activity(event), "event_id": event.id, "parent_id": parent,
               "domain": step.domain if step else None}
