"""API privacy headers, body size limits and deployment admission control."""
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from .config import settings
from .services.limits import requests

MAX_BODY = 128 * 1024
PRIVATE = {"Cache-Control": "private, no-store", "Referrer-Policy": "no-referrer"}


async def validation_error(_request: Request, exc: RequestValidationError):
    # Validation payloads can contain the entire request, including passwords.
    return JSONResponse(status_code=422, content={"detail": [
        {"msg": e["msg"], "loc": e["loc"], "type": e["type"]} for e in exc.errors()[:8]
    ]})


class RequestPolicy:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope["path"]
        api = path.startswith("/api/")

        async def respond(message):
            if message["type"] == "http.response.start":
                from starlette.datastructures import MutableHeaders
                headers = MutableHeaders(scope=message)
                headers["Referrer-Policy"] = "no-referrer"
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
                if api:
                    headers["Cache-Control"] = "private, no-store"
                elif path == "/sw.js" or headers.get("Content-Type", "").startswith("text/html"):
                    headers["Cache-Control"] = "no-cache"
            await send(message)

        if api and settings.production and scope["method"] != "OPTIONS":
            ip = (scope.get("client") or ("unknown",))[0]
            auth = path.rstrip("/") in {"/api/auth/guest", "/api/auth/register", "/api/auth/login"}
            limit = settings.auth_per_minute if auth else settings.api_per_minute
            if not requests.allow(("auth:" if auth else "api:") + ip, limit):
                return await JSONResponse({"detail": "请求过多，请稍后重试"}, 429,
                                          headers={"Retry-After": "60"})(scope, receive, respond)

        if api and scope["method"] in {"POST", "PATCH", "PUT"}:
            # Enforce on actual chunks, even when Content-Length is absent.
            body = bytearray()
            while True:
                part = await receive()
                if part["type"] == "http.disconnect":
                    return
                if len(body) + len(part["body"]) > MAX_BODY:
                    return await JSONResponse({"detail": "请求过大"}, 413)(scope, receive, respond)
                body.extend(part["body"])
                if not part.get("more_body"):
                    break
            delivered = False

            async def replay():
                nonlocal delivered
                if delivered:
                    return await receive()
                delivered = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}

            return await self.app(scope, replay, respond)
        return await self.app(scope, receive, respond)
