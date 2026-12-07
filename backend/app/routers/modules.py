"""Router de módulos curriculares e registro de leitura de lições (0 XP)."""

import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from app.config import settings
from app.db.database import get_db
from app.db.repositories import (
    get_exercise_progress_map,
    list_lesson_reads,
    record_lesson_read,
)
from app.models.api import (
    LessonReadResponse,
    LessonView,
    ModuleDetailResponse,
    ModuleExerciseSummary,
    ModuleSummary,
)
from app.routers.deps import get_current_user_id
from app.services import gamification
from app.services.content_loader import ContentLoader, get_content_loader
from app.services.submission_service import atomic_transaction

router = APIRouter(prefix="/api/modules", tags=["modules"])


def compute_module_states(
    conn: sqlite3.Connection,
    loader: ContentLoader,
    user_id: str = settings.default_user_id,
) -> dict[str, dict[str, Any]]:
    """Delega cálculo de desbloqueio (>=7/10), maestria e métricas ao serviço gamification."""
    return gamification.compute_module_states(conn, loader, user_id)


def _state_value(state: Any, key: str, default: Any = None) -> Any:
    if isinstance(state, dict):
        return state.get(key, default)
    return getattr(state, key, default)


def _to_exercise_summary(
    item: Any,
    progress_map: dict[str, dict[str, Any]],
) -> ModuleExerciseSummary:
    prog = progress_map.get(item.id)
    return ModuleExerciseSummary(
        id=item.id,
        order=item.order,
        unit=item.unit,
        unit_order=item.unit_order,
        title=item.title,
        difficulty=item.difficulty,
        xp=item.xp,
        status=str(prog["status"]) if prog else "not_started",
        attempts_count=int(prog["attempts_count"]) if prog else 0,
        failed_attempts_count=int(prog["failed_attempts_count"]) if prog else 0,
        best_score=float(prog["best_score"]) if prog else 0.0,
    )


@router.get("", response_model=list[ModuleSummary])
def list_modules(
    user_id: str = Depends(get_current_user_id),
    conn: sqlite3.Connection = Depends(get_db),
    loader: ContentLoader = Depends(get_content_loader),
) -> list[ModuleSummary]:
    """Lista resumida de todos os módulos disponíveis ordenados por order."""
    bundles = loader.list_modules()
    states = gamification.compute_module_states(conn, loader, user_id)
    summaries: list[ModuleSummary] = []

    for bundle in bundles:
        st = states[bundle.id]
        summaries.append(
            ModuleSummary(
                id=bundle.id,
                order=bundle.order,
                tier=bundle.module.tier,
                title=bundle.module.title,
                subtitle=bundle.module.subtitle,
                description=bundle.module.description,
                is_unlocked=bool(_state_value(st, "is_unlocked", False)),
                is_mastered=bool(_state_value(st, "is_mastered", False)),
                exercises_passed=int(_state_value(st, "exercises_passed", 0)),
                exercises_total=int(_state_value(st, "exercises_total", len(bundle.exercises))),
                project_passed=bool(_state_value(st, "project_passed", False)),
                lessons_read_count=int(_state_value(st, "lessons_read_count", 0)),
                lessons_total=int(_state_value(st, "lessons_total", len(bundle.module.lessons))),
                xp_earned=int(_state_value(st, "xp_earned", 0)),
                xp_possible=int(_state_value(st, "xp_possible", bundle.total_xp)),
            )
        )
    return summaries


@router.get("/{module_id}", response_model=ModuleDetailResponse)
def get_module_detail(
    module_id: str,
    user_id: str = Depends(get_current_user_id),
    conn: sqlite3.Connection = Depends(get_db),
    loader: ContentLoader = Depends(get_content_loader),
) -> ModuleDetailResponse:
    """Retorna metadados, lições com estado de leitura e resumo dos 10 exercícios + projeto."""
    bundle = loader.get_module(module_id)
    if bundle is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Módulo {module_id!r} não encontrado.",
        )

    states = gamification.compute_module_states(conn, loader, user_id)
    st = states[bundle.id]
    progress_map = _state_value(st, "progress_map", None)
    if progress_map is None:
        progress_map = get_exercise_progress_map(conn, user_id=user_id)

    read_pairs = _state_value(st, "read_pairs", None)
    if read_pairs is None:
        read_pairs = {
            (r["module_id"], r["lesson_id"])
            for r in list_lesson_reads(
                conn,
                module_id=bundle.id,
                user_id=user_id,
            )
        }

    lessons = [
        LessonView(
            id=lesson.id,
            order=lesson.order,
            title=lesson.title,
            summary=lesson.summary,
            concepts=list(lesson.concepts),
            content_markdown=lesson.content_markdown,
            code_examples=list(lesson.code_examples),
            read=(bundle.id, lesson.id) in read_pairs,
        )
        for lesson in sorted(bundle.module.lessons, key=lambda l: l.order)
    ]

    exercises = [_to_exercise_summary(ex, progress_map) for ex in bundle.exercises]
    project = _to_exercise_summary(bundle.project, progress_map)
    prev_bundle = next(
        (b for b in loader.list_modules() if b.order == bundle.order - 1),
        None,
    )

    return ModuleDetailResponse(
        id=bundle.id,
        order=bundle.order,
        tier=bundle.module.tier,
        title=bundle.module.title,
        subtitle=bundle.module.subtitle,
        description=bundle.module.description,
        learning_objectives=list(bundle.module.learning_objectives),
        prerequisites=list(bundle.module.prerequisites),
        completion_criteria=bundle.module.completion_criteria,
        sandbox_profile=bundle.module.sandbox_profile,
        is_unlocked=bool(_state_value(st, "is_unlocked", False)),
        is_mastered=bool(_state_value(st, "is_mastered", False)),
        exercises_passed=int(_state_value(st, "exercises_passed", 0)),
        exercises_total=int(_state_value(st, "exercises_total", len(bundle.exercises))),
        unlock_requirement_min=(
            prev_bundle.module.completion_criteria.unlock_next_min_exercises
            if prev_bundle is not None
            else None
        ),
        unlock_requirement_total=(
            len(prev_bundle.exercises) if prev_bundle is not None else None
        ),
        unlock_requirement_module_title=(
            prev_bundle.module.title if prev_bundle is not None else None
        ),
        unlock_requirement_module_order=(
            prev_bundle.order if prev_bundle is not None else None
        ),
        lessons=lessons,
        exercises=exercises,
        project=project,
    )


@router.post(
    "/{module_id}/lessons/{lesson_id}/read",
    response_model=LessonReadResponse,
)
def mark_lesson_read(
    module_id: str,
    lesson_id: str,
    user_id: str = Depends(get_current_user_id),
    conn: sqlite3.Connection = Depends(get_db),
    loader: ContentLoader = Depends(get_content_loader),
) -> LessonReadResponse:
    """Registra leitura informativa de lição (0 XP, não desbloqueia módulo)."""
    bundle = loader.get_module(module_id)
    if bundle is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Módulo {module_id!r} não encontrado.",
        )

    lesson_exists = any(lesson.id == lesson_id for lesson in bundle.module.lessons)
    if not lesson_exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Lição {lesson_id!r} não encontrada no módulo {module_id!r}.",
        )

    states = gamification.compute_module_states(conn, loader, user_id)
    if not bool(_state_value(states[bundle.id], "is_unlocked", False)):
        prev_bundle = next(
            (b for b in loader.list_modules() if b.order == bundle.order - 1),
            None,
        )
        req_msg = (
            f"Conclua pelo menos {prev_bundle.module.completion_criteria.unlock_next_min_exercises} "
            f"de {len(prev_bundle.exercises)} exercícios em '{prev_bundle.module.title}' para desbloqueá-lo."
            if prev_bundle is not None
            else "Conclua os requisitos do módulo anterior para desbloqueá-lo."
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Módulo {module_id!r} está bloqueado. {req_msg}",
        )

    with atomic_transaction(conn):
        record_lesson_read(
            conn,
            module_id=module_id,
            lesson_id=lesson_id,
            user_id=user_id,
        )

    return LessonReadResponse(
        module_id=module_id,
        lesson_id=lesson_id,
        read=True,
        xp_awarded=0,
    )
