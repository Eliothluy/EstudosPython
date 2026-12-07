"""Serviço transacional de execução dry-run e submissão avaliada no sandbox."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
import sqlite3
from typing import Any
from uuid import uuid4

from fastapi import HTTPException, status

from app.config import settings
from app.db.repositories import (
    get_exercise_progress,
    get_exercise_progress_map,
    get_total_xp,
    record_submission_and_progress,
    update_concept_mastery,
    update_submission_xp,
)
from app.models.api import (
    AchievementStatus,
    RunResponse,
    SubmissionResponse,
    TestCaseResultView,
)
from app.models.content import ExerciseDefinition, TestCase
from app.services import gamification
from app.services.content_loader import ContentLoader
from app.services.pedagogy import generate_pedagogical_feedback
from app.services.sandbox_runner import (
    SandboxExecutionResult,
    SandboxRunner,
    SandboxTestCase,
    SandboxTestResult,
)

_SAFE_HIDDEN_PREFIXES = (
    "Falha na verificação",
    "Tempo limite de execução",
    "Erro durante execução",
    "Falha ao carregar",
    "Falha de execução",
    "Violação de integridade",
)


@contextmanager
def atomic_transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Garante atomicidade transacional (BEGIN IMMEDIATE ou SAVEPOINT) na conexão ativa."""
    if conn.in_transaction:
        sp_name = f"sp_pra_{uuid4().hex[:8]}"
        conn.execute(f"SAVEPOINT {sp_name}")
        try:
            yield conn
            conn.execute(f"RELEASE SAVEPOINT {sp_name}")
        except Exception:
            conn.execute(f"ROLLBACK TO SAVEPOINT {sp_name}")
            conn.execute(f"RELEASE SAVEPOINT {sp_name}")
            raise
    else:
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
            conn.commit()
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise


def ensure_exercise_accessible(
    conn: sqlite3.Connection,
    loader: ContentLoader,
    exercise_id: str,
    user_id: str = settings.default_user_id,
) -> ExerciseDefinition:
    """Valida existência do exercício/projeto (404) e desbloqueio do módulo (403)."""
    item = loader.get_exercise(exercise_id)
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Exercício {exercise_id!r} não encontrado.",
        )

    unlock_result = gamification.is_exercise_unlocked(conn, loader, exercise_id, user_id)
    is_unlocked = (
        bool(unlock_result[0])
        if isinstance(unlock_result, tuple)
        else bool(unlock_result)
    )
    if not is_unlocked:
        owner_bundle = loader.get_module(item.module_id)
        prev_bundle = (
            next(
                (b for b in loader.list_modules() if b.order == owner_bundle.order - 1),
                None,
            )
            if owner_bundle is not None
            else None
        )
        if prev_bundle is not None:
            req_min = prev_bundle.module.completion_criteria.unlock_next_min_exercises
            req_total = len(prev_bundle.exercises)
            req_msg = (
                f"Conclua pelo menos {req_min} de {req_total} exercícios em "
                f"'{prev_bundle.module.title}' para desbloqueá-lo."
            )
        else:
            req_msg = "Conclua os requisitos do módulo anterior para desbloqueá-lo."
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Exercício {exercise_id!r} pertence a um módulo bloqueado ({item.module_id}). "
                f"{req_msg}"
            ),
        )
    return item


def _to_sandbox_cases(
    cases: Sequence[TestCase],
    *,
    is_hidden: bool,
) -> list[SandboxTestCase]:
    return [
        SandboxTestCase(
            id=tc.id,
            name=tc.name,
            test_code=tc.test_code,
            is_hidden=is_hidden,
            hint_on_fail=tc.hint_on_fail,
        )
        for tc in cases
    ]


def _sanitize_hidden_message(
    raw_message: str | None,
    error_type: str | None,
) -> str:
    if isinstance(raw_message, str):
        text = raw_message.strip()
        if (
            text.startswith(_SAFE_HIDDEN_PREFIXES)
            and "\n" not in text
            and "assert " not in text.lower()
            and "traceback" not in text.lower()
        ):
            return text
    if error_type == "TimeoutError":
        return "Tempo limite de execução excedido no teste oculto."
    if error_type and error_type != "AssertionError":
        return f"Erro durante execução do teste oculto ({error_type})."
    return "Falha na verificação do teste oculto."


def sanitize_test_results(
    test_results: Sequence[SandboxTestResult | Mapping[str, Any]],
) -> list[TestCaseResultView]:
    """Projeta resultados de testes garantindo sigilo absoluto de test_code e assertivas ocultas."""
    views: list[TestCaseResultView] = []
    for entry in test_results:
        if isinstance(entry, Mapping):
            t_id = str(entry.get("id") or "")
            t_name = str(entry.get("name") or t_id)
            if "visibility" in entry:
                is_hidden = entry.get("visibility") == "hidden"
            else:
                is_hidden = bool(entry.get("is_hidden", False))
            passed = bool(entry.get("passed", False))
            err_type = entry.get("error_type")
            raw_msg = entry.get("error") if "error" in entry else entry.get("message")
            hint = entry.get("hint_on_fail")
        else:
            t_id = entry.id
            t_name = entry.name
            is_hidden = bool(entry.is_hidden)
            passed = bool(entry.passed)
            err_type = entry.error_type
            raw_msg = entry.message
            hint = entry.hint_on_fail

        if passed:
            error_val = None
            hint_val = None
        elif is_hidden:
            error_val = _sanitize_hidden_message(
                str(raw_msg) if raw_msg is not None else None,
                str(err_type) if err_type is not None else None,
            )
            hint_val = str(hint) if hint is not None else None
        else:
            error_val = str(raw_msg) if raw_msg is not None else None
            hint_val = str(hint) if hint is not None else None

        views.append(
            TestCaseResultView(
                id=t_id,
                name=t_name,
                visibility="hidden" if is_hidden else "public",
                passed=passed,
                error=error_val,
                hint_on_fail=hint_val,
            )
        )
    return views


def _extract_gamification_field(result: Any, key: str, default: Any = None) -> Any:
    if isinstance(result, Mapping):
        return result.get(key, default)
    return getattr(result, key, default)


def _resolve_level_title(loader: ContentLoader, level: int) -> str:
    for lv in loader.get_levels():
        if lv.level == level:
            return lv.title
    return ""


def run_public_tests(
    conn: sqlite3.Connection,
    loader: ContentLoader,
    runner: SandboxRunner,
    exercise_id: str,
    code: str,
    user_id: str = settings.default_user_id,
) -> RunResponse:
    """Executa dry-run apenas contra public_tests sem persistir submissão, tentativas ou XP."""
    item = ensure_exercise_accessible(conn, loader, exercise_id, user_id)

    public_cases = _to_sandbox_cases(item.public_tests, is_hidden=False)
    sandbox_result: SandboxExecutionResult = runner.execute(
        code,
        public_tests=public_cases,
        hidden_tests=[],
        timeout_seconds=item.timeout_seconds,
        memory_limit_mb=item.memory_limit_mb,
        execution_mode=item.execution_mode,
    )

    test_views = [
        tv
        for tv in sanitize_test_results(sandbox_result.test_results)
        if tv.visibility == "public"
    ]
    public_total = (
        sandbox_result.public_total
        if sandbox_result.public_total > 0
        else len(item.public_tests)
    )
    public_passed = sandbox_result.public_passed
    passed = bool(sandbox_result.passed and not sandbox_result.timed_out)
    score = (
        float(sandbox_result.score)
        if public_total > 0
        else (1.0 if passed else 0.0)
    )

    return RunResponse(
        passed=passed,
        score=max(0.0, min(1.0, score)),
        public_passed=public_passed,
        public_total=public_total,
        stdout=sandbox_result.stdout,
        stderr=sandbox_result.stderr,
        error_type=sandbox_result.error_type,
        execution_time_ms=float(sandbox_result.execution_time_ms),
        timed_out=bool(sandbox_result.timed_out),
        sandbox_engine=sandbox_result.sandbox_engine,
        test_results=test_views,
    )


def submit_solution(
    conn: sqlite3.Connection,
    loader: ContentLoader,
    runner: SandboxRunner,
    exercise_id: str,
    code: str,
    user_id: str = settings.default_user_id,
) -> SubmissionResponse:
    """Avalia public+hidden tests no sandbox e persiste progresso, conceitos, XP e conquistas atomicamente."""
    item = ensure_exercise_accessible(conn, loader, exercise_id, user_id)

    progress_map = get_exercise_progress_map(conn, user_id=user_id)
    progress_before = progress_map.get(exercise_id) or get_exercise_progress(
        conn, exercise_id, user_id=user_id
    )
    hints_unlocked = int(progress_before["hints_unlocked"]) if progress_before else 0

    public_cases = _to_sandbox_cases(item.public_tests, is_hidden=False)
    hidden_cases = _to_sandbox_cases(item.hidden_tests, is_hidden=True)

    sandbox_result: SandboxExecutionResult = runner.execute(
        code,
        public_tests=public_cases,
        hidden_tests=hidden_cases,
        timeout_seconds=item.timeout_seconds,
        memory_limit_mb=item.memory_limit_mb,
        execution_mode=item.execution_mode,
    )

    test_views = sanitize_test_results(sandbox_result.test_results)
    test_results_payload = [tv.model_dump() for tv in test_views]

    passed = bool(sandbox_result.passed)
    is_first_pass = bool(
        passed and (progress_before is None or progress_before.get("status") != "passed")
    )

    feedback = generate_pedagogical_feedback(
        item,
        sandbox_result,
        loader,
        progress_before=progress_before,
        hints_unlocked=hints_unlocked,
        progress_map=progress_map,
    )

    with atomic_transaction(conn):
        recorded = record_submission_and_progress(
            conn,
            exercise_id=exercise_id,
            code=code,
            passed=passed,
            score=float(sandbox_result.score),
            public_passed=int(sandbox_result.public_passed),
            public_total=int(sandbox_result.public_total),
            hidden_passed=int(sandbox_result.hidden_passed),
            hidden_total=int(sandbox_result.hidden_total),
            stdout=sandbox_result.stdout,
            stderr=sandbox_result.stderr,
            error_type=sandbox_result.error_type,
            execution_time_ms=float(sandbox_result.execution_time_ms),
            timed_out=bool(sandbox_result.timed_out),
            sandbox_engine=sandbox_result.sandbox_engine,
            feedback_json=feedback,
            test_results_json=test_results_payload,
            xp_awarded=0,
            user_id=user_id,
        )

        update_concept_mastery(conn, item.concepts, passed, user_id=user_id)

        gam_res = gamification.process_submission_gamification(
            conn,
            loader,
            item,
            passed,
            is_first_pass,
            user_id,
        )

        xp_awarded = int(_extract_gamification_field(gam_res, "xp_awarded", 0) or 0)
        submission_row = recorded["submission"]
        progress_after = recorded["progress"]

        if xp_awarded > 0:
            update_submission_xp(conn, submission_row["id"], xp_awarded)

        raw_total_xp = _extract_gamification_field(gam_res, "total_xp", None)
        total_xp = (
            int(raw_total_xp)
            if raw_total_xp is not None
            else get_total_xp(conn, user_id=user_id)
        )

    level = int(_extract_gamification_field(gam_res, "level", 1) or 1)
    level_title = str(
        _extract_gamification_field(gam_res, "level_title", "")
        or _resolve_level_title(loader, level)
    )

    raw_achievements = _extract_gamification_field(
        gam_res, "newly_unlocked_achievements", []
    ) or []
    newly_unlocked_achievements = [
        ach
        if isinstance(ach, AchievementStatus)
        else AchievementStatus.model_validate(ach)
        for ach in raw_achievements
    ]

    raw_modules = _extract_gamification_field(gam_res, "newly_unlocked_modules", None)
    if raw_modules is None:
        single_mod = _extract_gamification_field(gam_res, "newly_unlocked_module_id", None)
        newly_unlocked_modules = [str(single_mod)] if single_mod else []
    else:
        newly_unlocked_modules = [str(m) for m in raw_modules if m]

    status_after = str(progress_after["status"])
    attempts_count = int(progress_after["attempts_count"])
    failed_attempts_count = int(progress_after["failed_attempts_count"])
    solution_available = status_after == "passed" or failed_attempts_count >= 3

    return SubmissionResponse(
        id=str(submission_row["id"]),
        exercise_id=exercise_id,
        passed=passed,
        score=float(submission_row["score"]),
        public_passed=int(submission_row["public_passed"]),
        public_total=int(submission_row["public_total"]),
        hidden_passed=int(submission_row["hidden_passed"]),
        hidden_total=int(submission_row["hidden_total"]),
        stdout=str(submission_row["stdout"]),
        stderr=str(submission_row["stderr"]),
        error_type=submission_row["error_type"],
        execution_time_ms=float(submission_row["execution_time_ms"]),
        timed_out=bool(submission_row["timed_out"]),
        sandbox_engine=str(submission_row["sandbox_engine"]),
        test_results=test_views,
        feedback=feedback,
        xp_awarded=xp_awarded,
        total_xp=total_xp,
        level=level,
        level_title=level_title,
        newly_unlocked_achievements=newly_unlocked_achievements,
        newly_unlocked_modules=newly_unlocked_modules,
        newly_unlocked_module_id=newly_unlocked_modules[0] if newly_unlocked_modules else None,
        status=status_after,
        attempts_count=attempts_count,
        failed_attempts_count=failed_attempts_count,
        solution_available=solution_available,
        created_at=str(submission_row["created_at"]),
    )
