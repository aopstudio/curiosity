"""Curiosity FastAPI application entry point."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .api import activity, topics, directory, articles, auth, events, journey, recommendations, search, settings as settings_api
from .config import settings
from .database import SessionLocal, engine, get_db, init_db
from .http_policy import RequestPolicy, validation_error
from .services.daily import expire_batches
from .models import Article, Relation
from .services.seed import seed_database


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    with SessionLocal() as db:
        expire_batches(db)
        db.commit()
    if settings.seed_on_startup:
        with SessionLocal() as db:
            seed_database(db)
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="Curiosity API",
        description="从一个概念出发，探索整个知识世界。",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.add_exception_handler(RequestValidationError, validation_error)
    app.add_middleware(RequestPolicy)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    for module in (activity, topics, directory, auth, articles, events, recommendations, journey, settings_api, search):
        app.include_router(module.router)

    @app.get("/api/health", tags=["system"])
    def health(db: Session = Depends(get_db)):
        article_count = db.scalar(select(func.count()).select_from(Article)) or 0
        relation_count = db.scalar(select(func.count()).select_from(Relation)) or 0
        build_dir = Path(settings.frontend_build_dir)
        return {
            "status": "ok",
            "articles": article_count,
            "relations": relation_count,
            "database": db.get_bind().url.get_backend_name(),
            "frontend_built": (build_dir / "index.html").exists(),
        }

    build_dir = Path(settings.frontend_build_dir).resolve()
    index_file = build_dir / "index.html"

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        if not index_file.exists():
            return JSONResponse(
                status_code=503,
                content={
                    "detail": "前端尚未构建。请运行 `cd frontend && npm run build`，"
                    "或使用 `npm run dev` 启动开发服务器。"
                },
            )
        if full_path:
            candidate = (build_dir / full_path).resolve()
            try:
                candidate.relative_to(build_dir)
            except ValueError:
                raise HTTPException(status_code=404, detail="Not found")
            if candidate.is_file():
                return FileResponse(candidate)
            if full_path.startswith(("_app/", "icons/")) or full_path in {"sw.js", "manifest.webmanifest"}:
                raise HTTPException(status_code=404, detail="Asset not found")
        return FileResponse(index_file)

    return app


app = create_app()
