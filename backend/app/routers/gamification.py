"""Router REST de gamificação (níveis, conquistas, xp_ledger) e histórico de submissões."""

import json
import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.db.database import get_db
from app.db.repositories import count_submissions, get_submission, list_submissions
from app.models.api import (
    GamificationOverviewResponse,
    SubmissionDetailResponse,
    SubmissionsListResponse,
    SubmissionSummary,
)
from app.routers.deps import get_current_user_id
from app.services import gamification
from app.services.content_loader import ContentLoader, get_content_loader
from app.services.submission_service import sanitize_test_results

router = APIRouter(prefix="/api", tags=["gamification"])


def _safe_json_loads(raw: Any, default: Any) -> Any:
    if isinstance(raw, type(default)):
        return raw
    if not isinstance(raw, str) or not raw.strip():
        return default
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, type(default)) else default
    except json.JSONDecodeError:
        return default


def _to_submission_summary(
    row: dict[str, Any],
    loader: ContentLoader,
) -> SubmissionSummary:
    item = loader.get_exercise(str(row["exercise_id"]))
    return SubmissionSummary(
        id=str(row["id"]),
        exercise_id=str(row["exercise_id"]),
        exercise_title=item.title if item is not None else None,
        module_id=item.module_id if item is not None else None,
        passed=bool(row["passed"]),
        score=float(row["score"]),
        public_passed=int(row["public_passed"]),
        public_total=int(row["public_total"]),
        hidden_passed=int(row["hidden_passed"]),
        hidden_total=int(row["hidden_total"]),
        error_type=row["error_type"],
        execution_time_ms=float(row["execution_time_ms"]),
        timed_out=bool(row["timed_out"]),
        sandbox_engine=str(row["sandbox_engine"]),
        xp_awarded=int(row["xp_awarded"]),
        created_at=str(row["created_at"]),
    )


@router.get("/gamification/overview", response_model=GamificationOverviewResponse)
def get_gamification_overview(
    user_id: str = Depends(get_current_user_id),
    conn: sqlite3.Connection = Depends(get_db),
    loader: ContentLoader = Depends(get_content_loader),
) -> GamificationOverviewResponse:
    """Retorna panorama completo de níveis (12), conquistas (16), xp_ledger, conceitos e streak."""
    return gamification.build_gamification_overview(conn, loader, user_id)


@router.get("/submissions", response_model=SubmissionsListResponse)
def get_submissions_history(
    module_id: str | None = Query(default=None),
    exercise_id: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user_id: str = Depends(get_current_user_id),
    conn: sqlite3.Connection = Depends(get_db),
    loader: ContentLoader = Depends(get_content_loader),
) -> SubmissionsListResponse:
    """Lista submissões paginadas com filtros opcionais por module_id e exercise_id."""
    module_exercise_ids: list[str] | None = None
    if module_id is not None:
        bundle = loader.get_module(module_id)
        if bundle is None:
            return SubmissionsListResponse(items=[], total=0, limit=limit, offset=offset)
        module_exercise_ids = [item.id for item in bundle.all_items]
        if exercise_id is not None and exercise_id not in module_exercise_ids:
            return SubmissionsListResponse(items=[], total=0, limit=limit, offset=offset)

    rows = list_submissions(
        conn,
        user_id=user_id,
        exercise_id=exercise_id,
        exercise_ids=module_exercise_ids,
        limit=limit,
        offset=offset,
    )
    total = count_submissions(
        conn,
        user_id=user_id,
        exercise_id=exercise_id,
        exercise_ids=module_exercise_ids,
    )
    items = [_to_submission_summary(row, loader) for row in rows]
    return SubmissionsListResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/submissions/{submission_id}", response_model=SubmissionDetailResponse)
def get_submission_detail(
    submission_id: str,
    user_id: str = Depends(get_current_user_id),
    conn: sqlite3.Connection = Depends(get_db),
    loader: ContentLoader = Depends(get_content_loader),
) -> SubmissionDetailResponse:
    """Retorna detalhes completos de uma submissão sem expor test_code de testes ocultos."""
    row = get_submission(conn, submission_id, user_id=user_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Submissão {submission_id!r} não encontrada.",
        )

    summary = _to_submission_summary(row, loader)
    feedback = _safe_json_loads(row.get("feedback_json"), {})
    raw_test_results = _safe_json_loads(row.get("test_results_json"), [])
    test_results = sanitize_test_results(raw_test_results)

    return SubmissionDetailResponse(
        **summary.model_dump(),
        code=str(row["code"]),
        stdout=str(row["stdout"]),
        stderr=str(row["stderr"]),
        feedback=feedback,
        test_results=test_results,
    )
