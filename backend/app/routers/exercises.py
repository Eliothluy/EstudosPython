"""Router REST de exercícios, projetos, execução dry-run, submissão, dicas, gabarito e tutor."""

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, status

from app.db.database import get_db
from app.db.repositories import (
    get_exercise_progress,
    get_exercise_progress_map,
    unlock_hint,
    upsert_draft,
)
from app.models.api import (
    CodeSubmissionRequest,
    DraftSaveRequest,
    DraftSaveResponse,
    ExerciseDetailResponse,
    HintUnlockResponse,
    HintView,
    RunResponse,
    SolutionResponse,
    SubmissionResponse,
    TutorRequest,
    TutorResponse,
)
from app.routers.deps import get_current_user_id
from app.services import sandbox_runner as sandbox_runner_module
from app.services import submission_service
from app.services.content_loader import ContentLoader, get_content_loader
from app.services.pedagogy import (
    SOLUTION_FAILURE_THRESHOLD,
    generate_socratic_guidance,
)
from app.services.sandbox_runner import SandboxError, SandboxRunner, get_sandbox_runner
from app.services.submission_service import atomic_transaction, ensure_exercise_accessible

router = APIRouter(prefix="/api/exercises", tags=["exercises"])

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


@router.get("/{exercise_id}", response_model=ExerciseDetailResponse)
def get_exercise_detail(
    exercise_id: str,
    user_id: str = Depends(get_current_user_id),
    conn: sqlite3.Connection = Depends(get_db),
    loader: ContentLoader = Depends(get_content_loader),
) -> ExerciseDetailResponse:
    """Retorna detalhes públicos do exercício/projeto sem reference_solution e sem hidden_tests."""
    item = ensure_exercise_accessible(
        conn,
        loader,
        exercise_id,
        user_id,
    )
    progress = get_exercise_progress(conn, exercise_id, user_id=user_id)
    return ExerciseDetailResponse.from_definition(item, progress)


@router.put("/{exercise_id}/draft", response_model=DraftSaveResponse)
def save_exercise_draft(
    exercise_id: str,
    payload: DraftSaveRequest,
    user_id: str = Depends(get_current_user_id),
    conn: sqlite3.Connection = Depends(get_db),
    loader: ContentLoader = Depends(get_content_loader),
) -> DraftSaveResponse:
    """Salva rascunho de código em exercise_progress.last_code sem contabilizar tentativa."""
    ensure_exercise_accessible(
        conn,
        loader,
        exercise_id,
        user_id,
    )
    with atomic_transaction(conn):
        progress = upsert_draft(
            conn,
            exercise_id,
            payload.code,
            user_id=user_id,
        )
    return DraftSaveResponse(
        exercise_id=exercise_id,
        status=str(progress["status"]),
        last_code=str(progress["last_code"] or ""),
        updated_at=str(progress["updated_at"]),
    )


@router.post("/{exercise_id}/run", response_model=RunResponse)
def run_exercise_public_tests(
    exercise_id: str,
    payload: CodeSubmissionRequest,
    user_id: str = Depends(get_current_user_id),
    conn: sqlite3.Connection = Depends(get_db),
    loader: ContentLoader = Depends(get_content_loader),
    runner: SandboxRunner = Depends(get_runner_dependency),
) -> RunResponse:
    """Executa dry-run apenas nos testes públicos sem alterar histórico, tentativas ou XP."""
    return submission_service.run_public_tests(
        conn,
        loader,
        runner,
        exercise_id,
        payload.code,
        user_id,
    )


@router.post("/{exercise_id}/submit", response_model=SubmissionResponse)
def submit_exercise_solution(
    exercise_id: str,
    payload: CodeSubmissionRequest,
    user_id: str = Depends(get_current_user_id),
    conn: sqlite3.Connection = Depends(get_db),
    loader: ContentLoader = Depends(get_content_loader),
    runner: SandboxRunner = Depends(get_runner_dependency),
) -> SubmissionResponse:
    """Executa public_tests + hidden_tests no sandbox e persiste avaliação e gamificação."""
    return submission_service.submit_solution(
        conn,
        loader,
        runner,
        exercise_id,
        payload.code,
        user_id,
    )


@router.post("/{exercise_id}/hints/unlock", response_model=HintUnlockResponse)
def unlock_next_exercise_hint(
    exercise_id: str,
    user_id: str = Depends(get_current_user_id),
    conn: sqlite3.Connection = Depends(get_db),
    loader: ContentLoader = Depends(get_content_loader),
) -> HintUnlockResponse:
    """Incrementa hints_unlocked (máx. 3) e retorna as dicas progressivas já liberadas."""
    item = ensure_exercise_accessible(
        conn,
        loader,
        exercise_id,
        user_id,
    )
    with atomic_transaction(conn):
        progress = unlock_hint(
            conn,
            exercise_id,
            max_hints=len(item.hints),
            user_id=user_id,
        )

    unlocked_count = int(progress["hints_unlocked"])
    unlocked_hints = [
        HintView(level=hint.level, text=hint.text)
        for hint in item.hints
        if hint.level <= unlocked_count
    ]
    return HintUnlockResponse(hints_unlocked=unlocked_count, hints=unlocked_hints)


@router.get("/{exercise_id}/solution", response_model=SolutionResponse)
def get_exercise_reference_solution(
    exercise_id: str,
    user_id: str = Depends(get_current_user_id),
    conn: sqlite3.Connection = Depends(get_db),
    loader: ContentLoader = Depends(get_content_loader),
) -> SolutionResponse:
    """Libera reference_solution somente após aprovação ou >= 3 tentativas falhas."""
    item = ensure_exercise_accessible(
        conn,
        loader,
        exercise_id,
        user_id,
    )
    progress = get_exercise_progress(conn, exercise_id, user_id=user_id)
    current_status = str(progress["status"]) if progress else "not_started"
    failed_attempts = int(progress["failed_attempts_count"]) if progress else 0

    if current_status != "passed" and failed_attempts < SOLUTION_FAILURE_THRESHOLD:
        remaining = SOLUTION_FAILURE_THRESHOLD - failed_attempts
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Solução de referência bloqueada. Aprove o exercício ou acumule pelo menos "
                f"{SOLUTION_FAILURE_THRESHOLD} tentativas falhas (faltam {remaining} "
                "tentativa(s) falha(s) para liberar)."
            ),
        )

    return SolutionResponse(
        exercise_id=item.id,
        reference_solution=item.reference_solution,
        solution_explanation=item.solution_explanation,
    )


@router.post("/{exercise_id}/tutor", response_model=TutorResponse)
def get_exercise_socratic_tutor(
    exercise_id: str,
    payload: TutorRequest,
    user_id: str = Depends(get_current_user_id),
    conn: sqlite3.Connection = Depends(get_db),
    loader: ContentLoader = Depends(get_content_loader),
) -> TutorResponse:
    """Orientador socrático híbrido (Ollama local opcional ou motor determinístico offline)."""
    item = ensure_exercise_accessible(
        conn,
        loader,
        exercise_id,
        user_id,
    )
    progress_map = get_exercise_progress_map(conn, user_id=user_id)
    progress = progress_map.get(exercise_id) or get_exercise_progress(
        conn, exercise_id, user_id=user_id
    )
    hints_unlocked = int(progress["hints_unlocked"]) if progress else 0
    guidance = generate_socratic_guidance(
        item,
        loader,
        code=payload.code,
        question=payload.question,
        error_type=payload.error_type,
        stderr=payload.stderr,
        hints_unlocked=hints_unlocked,
        progress=progress,
        progress_map=progress_map,
    )
    return TutorResponse.model_validate(guidance)
