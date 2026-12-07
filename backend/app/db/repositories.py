"""Repositório parametrizado e transacional para todas as 8 tabelas SQLite."""

from collections.abc import Sequence
from datetime import datetime, timezone
import json
import sqlite3
from typing import Any
from uuid import uuid4

from app.db.database import REQUIRED_TABLES

VALID_XP_SOURCE_TYPES = frozenset({"exercise", "project", "achievement"})
VALID_SANDBOX_ENGINES = frozenset({"docker", "bwrap"})

# Ordem segura de deleção (filhos antes dos pais) e inserção (pais antes dos filhos)
TABLE_DELETE_ORDER: tuple[str, ...] = (
    "lesson_reads",
    "concept_mastery",
    "user_achievements",
    "xp_ledger",
    "submissions",
    "exercise_progress",
    "backups_log",
    "users",
)

TABLE_INSERT_ORDER: tuple[str, ...] = (
    "users",
    "exercise_progress",
    "submissions",
    "xp_ledger",
    "user_achievements",
    "lesson_reads",
    "concept_mastery",
    "backups_log",
)

TABLE_COLUMNS: dict[str, tuple[str, ...]] = {
    "users": ("id", "name", "research_track", "created_at"),
    "exercise_progress": (
        "user_id",
        "exercise_id",
        "status",
        "attempts_count",
        "failed_attempts_count",
        "hints_unlocked",
        "best_score",
        "first_passed_at",
        "last_code",
        "updated_at",
    ),
    "submissions": (
        "id",
        "user_id",
        "exercise_id",
        "code",
        "passed",
        "score",
        "public_passed",
        "public_total",
        "hidden_passed",
        "hidden_total",
        "stdout",
        "stderr",
        "error_type",
        "execution_time_ms",
        "timed_out",
        "sandbox_engine",
        "feedback_json",
        "test_results_json",
        "xp_awarded",
        "created_at",
    ),
    "xp_ledger": ("id", "user_id", "source_type", "source_id", "xp_amount", "created_at"),
    "user_achievements": ("user_id", "achievement_id", "unlocked_at"),
    "lesson_reads": ("user_id", "module_id", "lesson_id", "read_at"),
    "concept_mastery": (
        "user_id",
        "concept",
        "attempts",
        "failures",
        "passes",
        "last_attempt_at",
    ),
    "backups_log": (
        "id",
        "filename",
        "checksum_sha256",
        "size_bytes",
        "notes",
        "created_at",
    ),
}

TABLE_ORDER_BY: dict[str, str] = {
    "users": "id ASC",
    "exercise_progress": "user_id ASC, exercise_id ASC",
    "submissions": "created_at ASC, id ASC",
    "xp_ledger": "id ASC",
    "user_achievements": "user_id ASC, achievement_id ASC",
    "lesson_reads": "user_id ASC, module_id ASC, lesson_id ASC",
    "concept_mastery": "user_id ASC, concept ASC",
    "backups_log": "created_at ASC, id ASC",
}


def utc_now_iso() -> str:
    """Retorna timestamp UTC ISO-8601 padronizado com sufixo Z."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


class ProfileAlreadyExistsError(ValueError):
    """Disparado ao tentar criar um perfil com ID já existente."""


def list_profiles(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Lista todos os perfis ordenando o perfil padrão ('default') primeiro e por criação."""
    rows = conn.execute(
        """
        SELECT id, name, research_track, created_at
        FROM users
        ORDER BY CASE WHEN id = 'default' THEN 0 ELSE 1 END ASC, created_at ASC, id ASC
        """
    ).fetchall()
    return [dict(r) for r in rows]


def get_profile(conn: sqlite3.Connection, user_id: str = "default") -> dict[str, Any] | None:
    """Retorna o perfil do usuário ou None caso não exista."""
    row = conn.execute(
        "SELECT id, name, research_track, created_at FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    return _row_to_dict(row)


def create_profile(
    conn: sqlite3.Connection,
    profile_id: str,
    name: str,
    research_track: str,
) -> dict[str, Any]:
    """Cria um novo perfil validando unicidade de ID e campos obrigatórios."""
    clean_id = profile_id.strip()
    clean_name = name.strip()
    clean_track = research_track.strip()
    if not clean_id:
        raise ValueError("profile_id não pode ser vazio.")
    if not clean_name:
        raise ValueError("name não pode ser vazio.")
    if not clean_track:
        raise ValueError("research_track não pode ser vazio.")

    if get_profile(conn, clean_id) is not None:
        raise ProfileAlreadyExistsError(f"Perfil {clean_id!r} já existe.")

    now = utc_now_iso()
    try:
        conn.execute(
            """
            INSERT INTO users (id, name, research_track, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (clean_id, clean_name, clean_track, now),
        )
    except sqlite3.IntegrityError as exc:
        raise ProfileAlreadyExistsError(f"Perfil {clean_id!r} já existe.") from exc

    created = get_profile(conn, clean_id)
    assert created is not None
    return created


def delete_profile(conn: sqlite3.Connection, user_id: str) -> bool:
    """Remove um perfil e dados associados (ON DELETE CASCADE), proibindo remover 'default'."""
    if user_id == "default":
        raise ValueError("Não é permitido remover o perfil padrão 'default'.")
    cur = conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    return cur.rowcount > 0


def update_profile(
    conn: sqlite3.Connection,
    user_id: str = "default",
    *,
    name: str | None = None,
    research_track: str | None = None,
) -> dict[str, Any] | None:
    """Atualiza campos permitidos do perfil e retorna o registro atualizado."""
    updates: list[str] = []
    params: list[Any] = []
    if name is not None:
        updates.append("name = ?")
        params.append(name.strip())
    if research_track is not None:
        updates.append("research_track = ?")
        params.append(research_track.strip())

    if updates:
        params.append(user_id)
        sql = f"UPDATE users SET {', '.join(updates)} WHERE id = ?"
        conn.execute(sql, tuple(params))

    return get_profile(conn, user_id)


def get_exercise_progress(
    conn: sqlite3.Connection,
    exercise_id: str,
    user_id: str = "default",
) -> dict[str, Any] | None:
    """Busca o progresso de um exercício/projeto específico."""
    row = conn.execute(
        """
        SELECT user_id, exercise_id, status, attempts_count, failed_attempts_count,
               hints_unlocked, best_score, first_passed_at, last_code, updated_at
        FROM exercise_progress
        WHERE user_id = ? AND exercise_id = ?
        """,
        (user_id, exercise_id),
    ).fetchone()
    return _row_to_dict(row)


def get_all_exercise_progress(
    conn: sqlite3.Connection,
    user_id: str = "default",
) -> list[dict[str, Any]]:
    """Lista todo o progresso de exercícios/projetos do usuário."""
    rows = conn.execute(
        """
        SELECT user_id, exercise_id, status, attempts_count, failed_attempts_count,
               hints_unlocked, best_score, first_passed_at, last_code, updated_at
        FROM exercise_progress
        WHERE user_id = ?
        ORDER BY exercise_id ASC
        """,
        (user_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def get_exercise_progress_map(
    conn: sqlite3.Connection,
    user_id: str = "default",
) -> dict[str, dict[str, Any]]:
    """Retorna mapa exercise_id -> registro de progresso."""
    return {row["exercise_id"]: row for row in get_all_exercise_progress(conn, user_id)}


def upsert_draft(
    conn: sqlite3.Connection,
    exercise_id: str,
    code: str,
    user_id: str = "default",
) -> dict[str, Any]:
    """Salva rascunho em exercise_progress.last_code sem contabilizar tentativa."""
    now = utc_now_iso()
    conn.execute(
        """
        INSERT INTO exercise_progress (
            user_id, exercise_id, status, attempts_count, failed_attempts_count,
            hints_unlocked, best_score, first_passed_at, last_code, updated_at
        )
        VALUES (?, ?, 'in_progress', 0, 0, 0, 0.0, NULL, ?, ?)
        ON CONFLICT (user_id, exercise_id) DO UPDATE SET
            status = CASE
                WHEN exercise_progress.status = 'passed' THEN 'passed'
                ELSE 'in_progress'
            END,
            last_code = excluded.last_code,
            updated_at = excluded.updated_at
        """,
        (user_id, exercise_id, code, now),
    )
    row = get_exercise_progress(conn, exercise_id, user_id)
    assert row is not None
    return row


def unlock_hint(
    conn: sqlite3.Connection,
    exercise_id: str,
    max_hints: int = 3,
    user_id: str = "default",
) -> dict[str, Any]:
    """Incrementa hints_unlocked até max_hints (<=3) e retorna progresso atualizado."""
    bounded_max = max(0, min(3, max_hints))
    initial_hints = 1 if bounded_max >= 1 else 0
    now = utc_now_iso()
    conn.execute(
        """
        INSERT INTO exercise_progress (
            user_id, exercise_id, status, attempts_count, failed_attempts_count,
            hints_unlocked, best_score, first_passed_at, last_code, updated_at
        )
        VALUES (?, ?, 'in_progress', 0, 0, ?, 0.0, NULL, NULL, ?)
        ON CONFLICT (user_id, exercise_id) DO UPDATE SET
            status = CASE
                WHEN exercise_progress.status = 'passed' THEN 'passed'
                ELSE 'in_progress'
            END,
            hints_unlocked = MIN(?, exercise_progress.hints_unlocked + 1),
            updated_at = excluded.updated_at
        """,
        (user_id, exercise_id, initial_hints, now, bounded_max),
    )
    row = get_exercise_progress(conn, exercise_id, user_id)
    assert row is not None
    return row


def record_submission_and_progress(
    conn: sqlite3.Connection,
    *,
    exercise_id: str,
    code: str,
    passed: bool,
    score: float,
    public_passed: int,
    public_total: int,
    hidden_passed: int,
    hidden_total: int,
    stdout: str = "",
    stderr: str = "",
    error_type: str | None = None,
    execution_time_ms: float = 0.0,
    timed_out: bool = False,
    sandbox_engine: str = "docker",
    feedback_json: str | dict[str, Any] = "{}",
    test_results_json: str | list[dict[str, Any]] = "[]",
    xp_awarded: int = 0,
    submission_id: str | None = None,
    user_id: str = "default",
) -> dict[str, Any]:
    """Registra submissão e atualiza exercise_progress atomicamente."""
    if sandbox_engine not in VALID_SANDBOX_ENGINES:
        raise ValueError(f"sandbox_engine inválido: {sandbox_engine!r}")

    sub_id = submission_id or uuid4().hex
    now = utc_now_iso()
    passed_int = 1 if passed else 0
    failed_delta = 0 if passed else 1
    new_status = "passed" if passed else "in_progress"
    first_passed_at = now if passed else None
    clamped_score = max(0.0, min(1.0, float(score)))
    feedback_str = (
        feedback_json
        if isinstance(feedback_json, str)
        else json.dumps(feedback_json, ensure_ascii=False)
    )
    test_results_str = (
        test_results_json
        if isinstance(test_results_json, str)
        else json.dumps(test_results_json, ensure_ascii=False)
    )

    conn.execute(
        """
        INSERT INTO submissions (
            id, user_id, exercise_id, code, passed, score,
            public_passed, public_total, hidden_passed, hidden_total,
            stdout, stderr, error_type, execution_time_ms, timed_out,
            sandbox_engine, feedback_json, test_results_json, xp_awarded, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            sub_id,
            user_id,
            exercise_id,
            code,
            passed_int,
            clamped_score,
            max(0, public_passed),
            max(0, public_total),
            max(0, hidden_passed),
            max(0, hidden_total),
            stdout,
            stderr,
            error_type,
            max(0.0, float(execution_time_ms)),
            1 if timed_out else 0,
            sandbox_engine,
            feedback_str,
            test_results_str,
            max(0, int(xp_awarded)),
            now,
        ),
    )

    conn.execute(
        """
        INSERT INTO exercise_progress (
            user_id, exercise_id, status, attempts_count, failed_attempts_count,
            hints_unlocked, best_score, first_passed_at, last_code, updated_at
        )
        VALUES (?, ?, ?, 1, ?, 0, ?, ?, ?, ?)
        ON CONFLICT (user_id, exercise_id) DO UPDATE SET
            status = CASE
                WHEN exercise_progress.status = 'passed' OR excluded.status = 'passed' THEN 'passed'
                ELSE 'in_progress'
            END,
            attempts_count = exercise_progress.attempts_count + 1,
            failed_attempts_count = exercise_progress.failed_attempts_count + excluded.failed_attempts_count,
            best_score = MAX(exercise_progress.best_score, excluded.best_score),
            first_passed_at = COALESCE(exercise_progress.first_passed_at, excluded.first_passed_at),
            last_code = excluded.last_code,
            updated_at = excluded.updated_at
        """,
        (
            user_id,
            exercise_id,
            new_status,
            failed_delta,
            clamped_score,
            first_passed_at,
            code,
            now,
        ),
    )

    submission = get_submission(conn, sub_id, user_id=user_id)
    progress = get_exercise_progress(conn, exercise_id, user_id=user_id)
    assert submission is not None and progress is not None
    return {"submission": submission, "progress": progress}


def update_submission_xp(
    conn: sqlite3.Connection,
    submission_id: str,
    xp_awarded: int,
) -> None:
    """Atualiza o campo xp_awarded de uma submissão existente."""
    conn.execute(
        "UPDATE submissions SET xp_awarded = ? WHERE id = ?",
        (max(0, int(xp_awarded)), submission_id),
    )


def insert_xp_idempotent(
    conn: sqlite3.Connection,
    source_type: str,
    source_id: str,
    xp_amount: int,
    user_id: str = "default",
) -> int:
    """Insere XP em xp_ledger de forma idempotente (UNIQUE constraint).

    Retorna o XP efetivamente concedido (0 se já existia).
    """
    if source_type not in VALID_XP_SOURCE_TYPES:
        raise ValueError(f"source_type inválido para xp_ledger: {source_type!r}")
    if xp_amount <= 0:
        raise ValueError(f"xp_amount deve ser positivo (> 0), recebido: {xp_amount}")

    now = utc_now_iso()
    cur = conn.execute(
        """
        INSERT OR IGNORE INTO xp_ledger (user_id, source_type, source_id, xp_amount, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user_id, source_type, source_id, int(xp_amount), now),
    )
    return int(xp_amount) if cur.rowcount == 1 else 0


def get_total_xp(conn: sqlite3.Connection, user_id: str = "default") -> int:
    """Calcula XP total determinístico a partir de SUM(xp_ledger.xp_amount)."""
    row = conn.execute(
        "SELECT COALESCE(SUM(xp_amount), 0) AS total_xp FROM xp_ledger WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    return int(row["total_xp"]) if row is not None else 0


def list_xp_ledger(
    conn: sqlite3.Connection,
    user_id: str = "default",
) -> list[dict[str, Any]]:
    """Lista entradas da razão contábil xp_ledger em ordem cronológica reversa."""
    rows = conn.execute(
        """
        SELECT id, user_id, source_type, source_id, xp_amount, created_at
        FROM xp_ledger
        WHERE user_id = ?
        ORDER BY created_at DESC, id DESC
        """,
        (user_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def unlock_achievement_idempotent(
    conn: sqlite3.Connection,
    achievement_id: str,
    user_id: str = "default",
) -> bool:
    """Desbloqueia conquista idempotentemente. Retorna True se recém-desbloqueada."""
    now = utc_now_iso()
    cur = conn.execute(
        """
        INSERT OR IGNORE INTO user_achievements (user_id, achievement_id, unlocked_at)
        VALUES (?, ?, ?)
        """,
        (user_id, achievement_id, now),
    )
    return cur.rowcount == 1


def list_user_achievements(
    conn: sqlite3.Connection,
    user_id: str = "default",
) -> list[dict[str, Any]]:
    """Lista conquistas desbloqueadas pelo usuário."""
    rows = conn.execute(
        """
        SELECT user_id, achievement_id, unlocked_at
        FROM user_achievements
        WHERE user_id = ?
        ORDER BY unlocked_at DESC, achievement_id ASC
        """,
        (user_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def record_lesson_read(
    conn: sqlite3.Connection,
    module_id: str,
    lesson_id: str,
    user_id: str = "default",
) -> dict[str, Any]:
    """Registra leitura informativa de lição (0 XP, não altera xp_ledger)."""
    now = utc_now_iso()
    cur = conn.execute(
        """
        INSERT OR IGNORE INTO lesson_reads (user_id, module_id, lesson_id, read_at)
        VALUES (?, ?, ?, ?)
        """,
        (user_id, module_id, lesson_id, now),
    )
    row = conn.execute(
        """
        SELECT user_id, module_id, lesson_id, read_at
        FROM lesson_reads
        WHERE user_id = ? AND module_id = ? AND lesson_id = ?
        """,
        (user_id, module_id, lesson_id),
    ).fetchone()
    assert row is not None
    result = dict(row)
    result["read"] = True
    result["newly_recorded"] = cur.rowcount == 1
    result["xp_awarded"] = 0
    return result


def list_lesson_reads(
    conn: sqlite3.Connection,
    module_id: str | None = None,
    user_id: str = "default",
) -> list[dict[str, Any]]:
    """Lista lições marcadas como lidas pelo usuário."""
    if module_id is not None:
        rows = conn.execute(
            """
            SELECT user_id, module_id, lesson_id, read_at
            FROM lesson_reads
            WHERE user_id = ? AND module_id = ?
            ORDER BY read_at ASC
            """,
            (user_id, module_id),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT user_id, module_id, lesson_id, read_at
            FROM lesson_reads
            WHERE user_id = ?
            ORDER BY read_at ASC
            """,
            (user_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def update_concept_mastery(
    conn: sqlite3.Connection,
    concepts: Sequence[str],
    passed: bool,
    user_id: str = "default",
) -> list[dict[str, Any]]:
    """Atualiza métricas acumuladas de proficiência por conceito."""
    unique_concepts = list(dict.fromkeys(c for c in concepts if c))
    if not unique_concepts:
        return []

    now = utc_now_iso()
    pass_delta = 1 if passed else 0
    fail_delta = 0 if passed else 1
    updated: list[dict[str, Any]] = []

    for concept in unique_concepts:
        conn.execute(
            """
            INSERT INTO concept_mastery (
                user_id, concept, attempts, failures, passes, last_attempt_at
            )
            VALUES (?, ?, 1, ?, ?, ?)
            ON CONFLICT (user_id, concept) DO UPDATE SET
                attempts = concept_mastery.attempts + 1,
                failures = concept_mastery.failures + excluded.failures,
                passes = concept_mastery.passes + excluded.passes,
                last_attempt_at = excluded.last_attempt_at
            """,
            (user_id, concept, fail_delta, pass_delta, now),
        )
        row = conn.execute(
            """
            SELECT user_id, concept, attempts, failures, passes, last_attempt_at
            FROM concept_mastery
            WHERE user_id = ? AND concept = ?
            """,
            (user_id, concept),
        ).fetchone()
        if row is not None:
            updated.append(dict(row))

    return updated


def list_concept_mastery(
    conn: sqlite3.Connection,
    user_id: str = "default",
) -> list[dict[str, Any]]:
    """Lista a proficiência em conceitos do usuário."""
    rows = conn.execute(
        """
        SELECT user_id, concept, attempts, failures, passes, last_attempt_at
        FROM concept_mastery
        WHERE user_id = ?
        ORDER BY concept ASC
        """,
        (user_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def _build_submission_filter(
    *,
    user_id: str,
    exercise_id: str | None,
    exercise_ids: Sequence[str] | None,
) -> tuple[str, list[Any]]:
    clauses = ["user_id = ?"]
    params: list[Any] = [user_id]
    if exercise_id is not None:
        clauses.append("exercise_id = ?")
        params.append(exercise_id)
    elif exercise_ids is not None:
        clean_ids = list(exercise_ids)
        if not clean_ids:
            clauses.append("1 = 0")
        else:
            placeholders = ", ".join("?" for _ in clean_ids)
            clauses.append(f"exercise_id IN ({placeholders})")
            params.extend(clean_ids)
    return " AND ".join(clauses), params


def list_submissions(
    conn: sqlite3.Connection,
    *,
    user_id: str = "default",
    exercise_id: str | None = None,
    exercise_ids: Sequence[str] | None = None,
    limit: int = 20,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """Lista submissões paginadas com filtros opcionais por exercício ou módulo."""
    where_sql, params = _build_submission_filter(
        user_id=user_id,
        exercise_id=exercise_id,
        exercise_ids=exercise_ids,
    )
    safe_limit = max(1, min(200, int(limit)))
    safe_offset = max(0, int(offset))
    rows = conn.execute(
        f"""
        SELECT id, user_id, exercise_id, code, passed, score,
               public_passed, public_total, hidden_passed, hidden_total,
               stdout, stderr, error_type, execution_time_ms, timed_out,
               sandbox_engine, feedback_json, test_results_json, xp_awarded, created_at
        FROM submissions
        WHERE {where_sql}
        ORDER BY created_at DESC, rowid DESC
        LIMIT ? OFFSET ?
        """,
        (*params, safe_limit, safe_offset),
    ).fetchall()
    return [dict(r) for r in rows]


def count_submissions(
    conn: sqlite3.Connection,
    *,
    user_id: str = "default",
    exercise_id: str | None = None,
    exercise_ids: Sequence[str] | None = None,
) -> int:
    """Conta total de submissões correspondentes aos filtros."""
    where_sql, params = _build_submission_filter(
        user_id=user_id,
        exercise_id=exercise_id,
        exercise_ids=exercise_ids,
    )
    row = conn.execute(
        f"SELECT COUNT(*) AS total FROM submissions WHERE {where_sql}",
        tuple(params),
    ).fetchone()
    return int(row["total"]) if row is not None else 0


def get_submission(
    conn: sqlite3.Connection,
    submission_id: str,
    user_id: str | None = "default",
) -> dict[str, Any] | None:
    """Busca detalhes de uma submissão por ID."""
    if user_id is not None:
        row = conn.execute(
            """
            SELECT id, user_id, exercise_id, code, passed, score,
                   public_passed, public_total, hidden_passed, hidden_total,
                   stdout, stderr, error_type, execution_time_ms, timed_out,
                   sandbox_engine, feedback_json, test_results_json, xp_awarded, created_at
            FROM submissions
            WHERE id = ? AND user_id = ?
            """,
            (submission_id, user_id),
        ).fetchone()
    else:
        row = conn.execute(
            """
            SELECT id, user_id, exercise_id, code, passed, score,
                   public_passed, public_total, hidden_passed, hidden_total,
                   stdout, stderr, error_type, execution_time_ms, timed_out,
                   sandbox_engine, feedback_json, test_results_json, xp_awarded, created_at
            FROM submissions
            WHERE id = ?
            """,
            (submission_id,),
        ).fetchone()
    return _row_to_dict(row)


def list_backups(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Lista snapshots registrados em backups_log do mais recente para o mais antigo."""
    rows = conn.execute(
        """
        SELECT id, filename, checksum_sha256, size_bytes, notes, created_at
        FROM backups_log
        ORDER BY created_at DESC, rowid DESC
        """
    ).fetchall()
    return [dict(r) for r in rows]


def get_backup(conn: sqlite3.Connection, backup_id: str) -> dict[str, Any] | None:
    """Busca um registro em backups_log por ID."""
    row = conn.execute(
        """
        SELECT id, filename, checksum_sha256, size_bytes, notes, created_at
        FROM backups_log
        WHERE id = ?
        """,
        (backup_id,),
    ).fetchone()
    return _row_to_dict(row)


def record_backup(
    conn: sqlite3.Connection,
    *,
    backup_id: str,
    filename: str,
    checksum_sha256: str,
    size_bytes: int,
    notes: str = "",
    created_at: str | None = None,
) -> dict[str, Any]:
    """Insere entrada de auditoria na tabela backups_log."""
    ts = created_at or utc_now_iso()
    conn.execute(
        """
        INSERT INTO backups_log (id, filename, checksum_sha256, size_bytes, notes, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (backup_id, filename, checksum_sha256, int(size_bytes), notes, ts),
    )
    row = get_backup(conn, backup_id)
    assert row is not None
    return row


def export_all_tables(conn: sqlite3.Connection) -> dict[str, list[dict[str, Any]]]:
    """Exporta todas as 8 tabelas em formato determinístico."""
    tables: dict[str, list[dict[str, Any]]] = {}
    for table_name in REQUIRED_TABLES:
        cols = ", ".join(TABLE_COLUMNS[table_name])
        order_by = TABLE_ORDER_BY[table_name]
        rows = conn.execute(
            f"SELECT {cols} FROM {table_name} ORDER BY {order_by}"
        ).fetchall()
        tables[table_name] = [dict(r) for r in rows]
    return tables


def replace_all_tables(
    conn: sqlite3.Connection,
    tables: dict[str, list[dict[str, Any]]],
) -> dict[str, int]:
    """Substitui atomicamente o conteúdo das 8 tabelas preservando integridade referencial."""
    if set(tables.keys()) != set(REQUIRED_TABLES):
        raise ValueError("Conjunto de tabelas no backup difere do schema oficial das 8 tabelas.")

    for table_name in TABLE_DELETE_ORDER:
        conn.execute(f"DELETE FROM {table_name}")

    counts: dict[str, int] = {}
    for table_name in TABLE_INSERT_ORDER:
        allowed_cols = TABLE_COLUMNS[table_name]
        allowed_set = set(allowed_cols)
        rows = tables[table_name]
        if not isinstance(rows, list):
            raise ValueError(f"Tabela {table_name!r} deve ser uma lista de registros.")

        for row in rows:
            if not isinstance(row, dict):
                raise ValueError(f"Registro inválido na tabela {table_name!r}.")
            unknown_cols = set(row.keys()) - allowed_set
            if unknown_cols:
                raise ValueError(
                    f"Colunas desconhecidas em {table_name!r}: {sorted(unknown_cols)}"
                )

        if rows:
            cols_present = [c for c in allowed_cols if all(c in r for r in rows)]
            if not cols_present:
                raise ValueError(f"Registros vazios/inválidos em {table_name!r}.")
            # Caso linhas tenham colunas opcionais distintas, normaliza por linha mantendo allowlist
            for row in rows:
                row_cols = [c for c in allowed_cols if c in row]
                placeholders = ", ".join("?" for _ in row_cols)
                col_list = ", ".join(row_cols)
                values = tuple(row[c] for c in row_cols)
                conn.execute(
                    f"INSERT INTO {table_name} ({col_list}) VALUES ({placeholders})",
                    values,
                )

        counts[table_name] = len(rows)

    fk_violations = conn.execute("PRAGMA foreign_key_check;").fetchall()
    if fk_violations:
        raise sqlite3.IntegrityError(
            f"Violação de chave estrangeira detectada na restauração: {len(fk_violations)} erro(s)."
        )

    return counts
