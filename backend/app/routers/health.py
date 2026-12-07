"""Router de healthcheck do backend, SQLite WAL, conteúdo, sandbox e Ollama opcional."""

import inspect
import shutil

from fastapi import APIRouter, Depends
import httpx

from app.config import settings
from app.db.database import check_db_health
from app.models.api import (
    ContentHealth,
    DatabaseHealth,
    HealthResponse,
    OllamaHealth,
    SandboxHealth,
)
from app.services.content_loader import ContentLoader, get_content_loader

router = APIRouter(prefix="/api", tags=["health"])


async def _get_sandbox_health() -> SandboxHealth:
    """Consulta saúde do sandbox com degradação segura caso módulo ainda não exista."""
    try:
        from app.services.sandbox_runner import check_sandbox_health

        raw = check_sandbox_health()
        if inspect.isawaitable(raw):
            raw = await raw
        if hasattr(raw, "model_dump"):
            raw = raw.model_dump()
        return SandboxHealth.model_validate(raw)
    except Exception:
        return SandboxHealth(
            active_engine="unavailable",
            docker_available=False,
            bwrap_available=shutil.which("bwrap") is not None,
            image=settings.sandbox_image,
        )


async def _get_ollama_health() -> OllamaHealth:
    """Verifica disponibilidade do servidor Ollama local apenas quando habilitado."""
    if not settings.ollama_enabled:
        return OllamaHealth(
            enabled=False,
            available=False,
            model=settings.ollama_model,
        )

    base_url = settings.ollama_base_url.rstrip("/")
    available = False
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=1.5) as client:
            resp = await client.get(f"{base_url}/api/tags")
            available = resp.status_code == 200
    except Exception:
        available = False

    return OllamaHealth(
        enabled=True,
        available=available,
        model=settings.ollama_model,
    )


@router.get("/health", response_model=HealthResponse)
async def get_health(
    loader: ContentLoader = Depends(get_content_loader),
) -> HealthResponse:
    """Retorna status operacional do banco SQLite WAL, sandbox, conteúdo e Ollama opcional."""
    db_info = check_db_health()
    db_health = DatabaseHealth(**db_info)
    sandbox_health = await _get_sandbox_health()
    ollama_health = await _get_ollama_health()
    counts = loader.get_content_counts()
    content_health = ContentHealth(**counts)

    overall_status = "ok" if db_health.status == "ok" else "degraded"
    return HealthResponse(
        status=overall_status,
        version=settings.app_version,
        database=db_health,
        sandbox=sandbox_health,
        content=content_health,
        ollama=ollama_health,
    )
