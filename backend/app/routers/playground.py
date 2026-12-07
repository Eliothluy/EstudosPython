"""Router REST do Playground Científico Livre (NS-3 / 5G-LENA, PyTorch RL, Open RAN)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.services import playground_service
from app.services import sandbox_runner as sandbox_runner_module
from app.services.playground_service import (
    DEFAULT_PLAYGROUND_MEMORY_LIMIT_MB,
    DEFAULT_PLAYGROUND_TIMEOUT_SECONDS,
)
from app.services.sandbox_runner import SandboxError, SandboxRunner, get_sandbox_runner

router = APIRouter(prefix="/api/playground", tags=["playground"])

_ORIGINAL_GET_SANDBOX_RUNNER = get_sandbox_runner


def get_runner_dependency() -> SandboxRunner:
    """Dependência FastAPI que resolve o SandboxRunner ativo (Docker ou bwrap)."""
    try:
        if get_sandbox_runner is not _ORIGINAL_GET_SANDBOX_RUNNER:
            return get_sandbox_runner()
        return sandbox_runner_module.get_sandbox_runner()
    except SandboxError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Sandbox de execução indisponível no host: {exc}",
        ) from exc


class PlaygroundFileItem(BaseModel):
    """Arquivo somente leitura enviado para montagem em /workspace/traces."""

    name: str = Field(..., min_length=1, max_length=64)
    content: str = Field(default="")


class PlaygroundTemplateView(BaseModel):
    """Template científico pré-configurado do playground."""

    id: str
    title: str
    category: str
    description: str
    code: str
    sample_files: list[PlaygroundFileItem] = Field(default_factory=list)
    timeout_seconds: int
    memory_limit_mb: int


class PlaygroundTemplatesResponse(BaseModel):
    """Lista de templates disponíveis para o playground."""

    templates: list[PlaygroundTemplateView]


class PlaygroundRunRequest(BaseModel):
    """Requisição de execução isolada no playground livre."""

    code: str = Field(..., min_length=1, max_length=200_000)
    timeout_seconds: int = Field(
        default=DEFAULT_PLAYGROUND_TIMEOUT_SECONDS, ge=1, le=15
    )
    memory_limit_mb: int = Field(
        default=DEFAULT_PLAYGROUND_MEMORY_LIMIT_MB, ge=128, le=768
    )
    files: list[PlaygroundFileItem] = Field(default_factory=list, max_length=5)


class PlaygroundRunResponse(BaseModel):
    """Resultado sanitizado da execução livre com gráficos extraídos."""

    ok: bool
    stdout: str
    stderr: str
    error_type: str | None = None
    execution_time_ms: float
    timed_out: bool
    sandbox_engine: str
    mounted_files: list[str] = Field(default_factory=list)
    charts: list[dict[str, Any]] = Field(default_factory=list)


@router.get("/templates", response_model=PlaygroundTemplatesResponse)
def list_playground_templates() -> PlaygroundTemplatesResponse:
    """Retorna catálogo de templates científicos executáveis no playground."""
    templates = playground_service.get_playground_templates()
    return PlaygroundTemplatesResponse(
        templates=[PlaygroundTemplateView.model_validate(item) for item in templates]
    )


@router.post("/run", response_model=PlaygroundRunResponse)
def execute_playground_code(
    payload: PlaygroundRunRequest,
    runner: SandboxRunner = Depends(get_runner_dependency),
) -> PlaygroundRunResponse:
    """Executa código Python científico em container isolado com arquivos read-only."""
    try:
        result = playground_service.run_playground_code(
            runner,
            code=payload.code,
            files=payload.files,
            timeout_seconds=payload.timeout_seconds,
            memory_limit_mb=payload.memory_limit_mb,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except SandboxError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Sandbox de execução indisponível no host: {exc}",
        ) from exc

    return PlaygroundRunResponse.model_validate(result)
