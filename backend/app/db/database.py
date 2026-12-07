"""Gerenciamento de conexão SQLite WAL e inicialização idempotente do schema."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
import sqlite3

from app.config import settings

REQUIRED_TABLES: tuple[str, ...] = (
    "users",
    "exercise_progress",
    "submissions",
    "xp_ledger",
    "user_achievements",
    "lesson_reads",
    "concept_mastery",
    "backups_log",
)

SCHEMA_SQL = """
-- 1. Perfil do pesquisador
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    research_track TEXT NOT NULL DEFAULT '5G/6G & Open RAN Research',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- 2. Progresso por exercício/projeto e usuário
CREATE TABLE IF NOT EXISTS exercise_progress (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    exercise_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'not_started' CHECK (status IN ('not_started', 'in_progress', 'passed')),
    attempts_count INTEGER NOT NULL DEFAULT 0 CHECK (attempts_count >= 0),
    failed_attempts_count INTEGER NOT NULL DEFAULT 0 CHECK (failed_attempts_count >= 0),
    hints_unlocked INTEGER NOT NULL DEFAULT 0 CHECK (hints_unlocked >= 0 AND hints_unlocked <= 3),
    best_score REAL NOT NULL DEFAULT 0.0 CHECK (best_score >= 0.0 AND best_score <= 1.0),
    first_passed_at TEXT,
    last_code TEXT,
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (user_id, exercise_id)
);

-- 3. Histórico completo de submissões executadas no sandbox
CREATE TABLE IF NOT EXISTS submissions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    exercise_id TEXT NOT NULL,
    code TEXT NOT NULL,
    passed INTEGER NOT NULL CHECK (passed IN (0, 1)),
    score REAL NOT NULL DEFAULT 0.0 CHECK (score >= 0.0 AND score <= 1.0),
    public_passed INTEGER NOT NULL DEFAULT 0 CHECK (public_passed >= 0),
    public_total INTEGER NOT NULL DEFAULT 0 CHECK (public_total >= 0),
    hidden_passed INTEGER NOT NULL DEFAULT 0 CHECK (hidden_passed >= 0),
    hidden_total INTEGER NOT NULL DEFAULT 0 CHECK (hidden_total >= 0),
    stdout TEXT NOT NULL DEFAULT '',
    stderr TEXT NOT NULL DEFAULT '',
    error_type TEXT,
    execution_time_ms REAL NOT NULL DEFAULT 0.0 CHECK (execution_time_ms >= 0),
    timed_out INTEGER NOT NULL DEFAULT 0 CHECK (timed_out IN (0, 1)),
    sandbox_engine TEXT NOT NULL CHECK (sandbox_engine IN ('docker', 'bwrap')),
    feedback_json TEXT NOT NULL DEFAULT '{}',
    test_results_json TEXT NOT NULL DEFAULT '[]',
    xp_awarded INTEGER NOT NULL DEFAULT 0 CHECK (xp_awarded >= 0),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- 4. Razão contábil de XP com garantia física anti-duplicação
-- Nota: leitura de lições NÃO concede XP e NÃO entra nesta tabela.
CREATE TABLE IF NOT EXISTS xp_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    source_type TEXT NOT NULL CHECK (source_type IN ('exercise', 'project', 'achievement')),
    source_id TEXT NOT NULL,
    xp_amount INTEGER NOT NULL CHECK (xp_amount > 0),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (user_id, source_type, source_id)
);

-- 5. Conquistas desbloqueadas (dentre as 16 definidas)
CREATE TABLE IF NOT EXISTS user_achievements (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    achievement_id TEXT NOT NULL,
    unlocked_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (user_id, achievement_id)
);

-- 6. Registro informativo de lições lidas (0 XP, não desbloqueia módulo)
CREATE TABLE IF NOT EXISTS lesson_reads (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    module_id TEXT NOT NULL,
    lesson_id TEXT NOT NULL,
    read_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (user_id, module_id, lesson_id)
);

-- 7. Proficiência acumulada por conceito científico
CREATE TABLE IF NOT EXISTS concept_mastery (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    concept TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    failures INTEGER NOT NULL DEFAULT 0 CHECK (failures >= 0),
    passes INTEGER NOT NULL DEFAULT 0 CHECK (passes >= 0),
    last_attempt_at TEXT,
    PRIMARY KEY (user_id, concept)
);

-- 8. Registro de snapshots e backups locais
CREATE TABLE IF NOT EXISTS backups_log (
    id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    checksum_sha256 TEXT NOT NULL,
    size_bytes INTEGER NOT NULL CHECK (size_bytes >= 0),
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- Índices operacionais
CREATE INDEX IF NOT EXISTS idx_exercise_progress_user_status
    ON exercise_progress (user_id, status);
CREATE INDEX IF NOT EXISTS idx_submissions_user_exercise_created
    ON submissions (user_id, exercise_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_submissions_created
    ON submissions (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_xp_ledger_user
    ON xp_ledger (user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_lesson_reads_user_module
    ON lesson_reads (user_id, module_id);
"""


def _resolve_db_path(db_path: Path | None = None) -> Path:
    return Path(db_path).resolve() if db_path is not None else settings.database_path


def apply_pragmas(conn: sqlite3.Connection) -> None:
    """Aplica os pragmas obrigatórios de SQLite WAL e integridade referencial."""
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    """Abre uma conexão SQLite configurada com WAL, FKs ativas e Row factory."""
    resolved_path = _resolve_db_path(db_path)
    resolved_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(
        str(resolved_path),
        timeout=5.0,
        check_same_thread=False,
    )
    conn.row_factory = sqlite3.Row
    apply_pragmas(conn)
    return conn


@contextmanager
def transaction(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Context manager transacional atômico (BEGIN IMMEDIATE + commit/rollback + close)."""
    conn = get_connection(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | None = None) -> Path:
    """Inicializa de forma idempotente as 8 tabelas, índices e usuário padrão."""
    resolved_path = _resolve_db_path(db_path)
    resolved_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path is None:
        settings.backups_dir.mkdir(parents=True, exist_ok=True)

    conn = get_connection(resolved_path)
    try:
        conn.executescript(SCHEMA_SQL)
        apply_pragmas(conn)
        conn.execute(
            """
            INSERT OR IGNORE INTO users (id, name, research_track)
            VALUES (?, ?, ?)
            """,
            (
                settings.default_user_id,
                settings.default_user_name,
                settings.default_research_track,
            ),
        )
        conn.commit()
    finally:
        conn.close()
    return resolved_path


def get_db() -> Iterator[sqlite3.Connection]:
    """Dependência FastAPI que provê conexão SQLite por requisição."""
    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()


def check_db_health(db_path: Path | None = None) -> dict[str, str]:
    """Verifica conectividade, modo WAL e presença das 8 tabelas obrigatórias."""
    conn = get_connection(db_path)
    try:
        conn.execute("SELECT 1").fetchone()
        mode_row = conn.execute("PRAGMA journal_mode;").fetchone()
        journal_mode = str(mode_row[0]).lower() if mode_row is not None else "unknown"
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table';"
        ).fetchall()
        existing_tables = {str(r["name"]) for r in rows}
        missing = [t for t in REQUIRED_TABLES if t not in existing_tables]
        status = "ok" if journal_mode == "wal" and not missing else "degraded"
        return {"status": status, "journal_mode": journal_mode}
    finally:
        conn.close()
