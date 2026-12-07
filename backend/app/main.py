"""Aplicação principal FastAPI da Python Research Academy."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.db.database import init_db
from app.routers import (
    backup,
    dashboard,
    exercises,
    gamification,
    health,
    modules,
    playground,
)
from app.services.content_loader import get_content_loader


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Inicializa banco SQLite WAL e carrega catálogo de conteúdo na inicialização."""
    init_db()
    loader = get_content_loader()
    loader.reload()
    yield


def create_app() -> FastAPI:
    """Constrói e configura a instância FastAPI com CORS, routers e SPA estático."""
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(health.router)
    application.include_router(dashboard.router)
    application.include_router(modules.router)
    application.include_router(exercises.router)
    application.include_router(gamification.router)
    application.include_router(playground.router)
    application.include_router(backup.router)

    dist_dir = settings.frontend_dist_dir
    assets_dir = dist_dir / "assets"
    if assets_dir.is_dir():
        application.mount(
            "/assets",
            StaticFiles(directory=str(assets_dir)),
            name="frontend-assets",
        )

    @application.get("/{full_path:path}", include_in_schema=False)
    def serve_spa_fallback(full_path: str) -> Response:
        """Serve build estático de frontend/dist com fallback SPA apenas fora de /api."""
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")

        dist_root = settings.frontend_dist_dir.resolve()
        if not dist_root.is_dir():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")

        if full_path:
            candidate = (dist_root / full_path).resolve()
            if candidate.is_relative_to(dist_root) and candidate.is_file():
                return FileResponse(str(candidate))

        index_html = dist_root / "index.html"
        if index_html.is_file():
            return FileResponse(str(index_html))

        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")

    return application


app = create_app()
