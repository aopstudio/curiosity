"""Bounded, per-process admission and a deployment-wide persistent model quota."""
import time
from collections import OrderedDict, deque
from threading import Lock
from urllib.parse import urlsplit

from fastapi import HTTPException
from sqlalchemy import delete, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import settings
from ..models import ModelUsage
from .clock import app_today


class MinuteLimit:
    def __init__(self):
        self.events = OrderedDict()
        self.lock = Lock()

    def allow(self, key: str, limit: int) -> bool:
        with self.lock:
            now = time.monotonic()
            if key not in self.events and len(self.events) >= 10000:
                self.events.popitem(last=False)
            stamps = self.events.setdefault(key, deque())
            self.events.move_to_end(key)
            while stamps and stamps[0] <= now - 60:
                stamps.popleft()
            if len(stamps) >= limit:
                return False
            stamps.append(now)
            return True


requests = MinuteLimit()
models = MinuteLimit()


def model_endpoint(value: str) -> str:
    endpoint = value.rstrip("/")
    try:
        url = urlsplit(endpoint)
        if (url.hostname and not url.username and not url.password and not url.query and not url.fragment
                and (url.scheme == "https" or
                     (url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1", "::1"}))):
            return endpoint
    except ValueError:
        pass
    raise HTTPException(503, "模型地址需要 HTTPS 或本机服务")


def reserve_model_call(db: Session, uid: str):
    """Charge before sending. Failures also count. No user ID or text in the quota table."""
    if not models.allow(uid, settings.model_user_per_minute) or not models.allow("total", settings.model_per_minute):
        raise HTTPException(429, "模型请求较多，请稍后重试", headers={"Retry-After": "60"})
    day = app_today().isoformat()
    cap = settings.model_daily_limit
    if cap:
        for _ in range(2):
            charged = db.execute(update(ModelUsage).where(ModelUsage.day == day, ModelUsage.calls < cap)
                                 .values(calls=ModelUsage.calls + 1)).rowcount
            if charged:
                db.commit()
                return
            if db.get(ModelUsage, day):
                break
            db.execute(delete(ModelUsage).where(ModelUsage.day < day))
            db.add(ModelUsage(day=day, calls=1))
            try:
                db.commit()
                return
            except IntegrityError:
                db.rollback()
    raise HTTPException(429, "本站今日模型调用额度已用完")
