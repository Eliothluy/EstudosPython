"""Serviço de backup, snapshots locais (.db) e exportação/restauração JSON com SHA-256."""

from datetime import datetime, timezone
import hashlib
import hmac
import json
from pathlib import Path
import sqlite3
import tempfile
from typing import Any
from uuid import uuid4

from fastapi import HTTPException, status
from pydantic import ValidationError

from app.config import settings
from app.db.database import (
    REQUIRED_TABLES,
    apply_pragmas,
    get_connection,
    transaction,
)
from app.db.repositories import (
    TABLE_COLUMNS,
    export_all_tables,
    get_backup,
    list_backups,
    record_backup,
    replace_all_tables,
    utc_now_iso,
)
from app.models.api import (
    JsonBackupPayload,
    RestoreSummaryResponse,
    SnapshotInfo,
)

SQLITE_MAGIC_HEADER = b"SQLite format 3\x00"
MAX_UPLOAD_BYTES = 200 * 1024 * 1024  # 200 MB


def compute_tables_checksum(tables: dict[str, list[dict[str, Any]]]) -> str:
    """Calcula SHA-256 canônico determinístico sobre o dicionário de tabelas."""
    canonical = json.dumps(
        tables,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def compute_file_sha256(file_path: Path) -> str:
    """Calcula SHA-256 de um arquivo em disco via leitura em blocos."""
    digest = hashlib.sha256()
    with file_path.open("rb") as fh:
        while chunk := fh.read(65536):
            digest.update(chunk)
    return digest.hexdigest()


def _resolve_paths(
    db_path: Path | None = None,
    backups_dir: Path | None = None,
) -> tuple[Path, Path]:
    resolved_db = Path(db_path).resolve() if db_path is not None else settings.database_path
    resolved_backups = (
        Path(backups_dir).resolve() if backups_dir is not None else settings.backups_dir
    )
    return resolved_db, resolved_backups


def _safe_snapshot_path(backups_dir: Path, filename: str) -> Path:
    candidate = (backups_dir / filename).resolve()
    backups_root = backups_dir.resolve()
    if not candidate.is_relative_to(backups_root) or candidate == backups_root:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Nome de arquivo de snapshot inválido.",
        )
    return candidate


def _validate_sqlite_file(candidate_path: Path) -> None:
    """Valida cabeçalho SQLite, integrity_check, presença das 8 tabelas e colunas."""
    if not candidate_path.is_file() or candidate_path.stat().st_size < 100:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Arquivo SQLite inválido ou vazio.",
        )

    with candidate_path.open("rb") as fh:
        header = fh.read(len(SQLITE_MAGIC_HEADER))
    if header != SQLITE_MAGIC_HEADER:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Arquivo enviado não possui cabeçalho SQLite 3 válido.",
        )

    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(str(candidate_path))
        conn.row_factory = sqlite3.Row
        integrity_rows = conn.execute("PRAGMA integrity_check;").fetchall()
        if not integrity_rows or str(integrity_rows[0][0]).lower() != "ok":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Falha em PRAGMA integrity_check no arquivo SQLite.",
            )

        table_rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table';"
        ).fetchall()
        existing_tables = {str(r["name"]) for r in table_rows}
        missing_tables = [t for t in REQUIRED_TABLES if t not in existing_tables]
        if missing_tables:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Tabelas obrigatórias ausentes no backup: {', '.join(missing_tables)}.",
            )

        for table_name in REQUIRED_TABLES:
            col_rows = conn.execute(f"PRAGMA table_info({table_name});").fetchall()
            present_cols = {str(r["name"]) for r in col_rows}
            expected_cols = set(TABLE_COLUMNS[table_name])
            missing_cols = expected_cols - present_cols
            if missing_cols:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Colunas ausentes na tabela {table_name}: {', '.join(sorted(missing_cols))}.",
                )

        conn.execute("PRAGMA foreign_keys = ON;")
        fk_errors = conn.execute("PRAGMA foreign_key_check;").fetchall()
        if fk_errors:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Backup contém violações de chave estrangeira ({len(fk_errors)}).",
            )
    except HTTPException:
        raise
    except sqlite3.Error as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Arquivo SQLite corrompido ou ilegível: {exc}",
        ) from exc
    finally:
        if conn is not None:
            conn.close()


def _preserve_safety_snapshot_log(
    conn: sqlite3.Connection,
    safety_snapshot: SnapshotInfo,
) -> None:
    """Garante que o snapshot automático pré-restauração permaneça registrado em backups_log."""
    conn.execute(
        """
        INSERT OR IGNORE INTO backups_log (id, filename, checksum_sha256, size_bytes, notes, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            safety_snapshot.id,
            safety_snapshot.filename,
            safety_snapshot.checksum_sha256,
            safety_snapshot.size_bytes,
            safety_snapshot.notes,
            safety_snapshot.created_at,
        ),
    )


def _count_tables(conn: sqlite3.Connection) -> dict[str, int]:
    counts: dict[str, int] = {}
    for table_name in REQUIRED_TABLES:
        row = conn.execute(f"SELECT COUNT(*) AS cnt FROM {table_name}").fetchone()
        counts[table_name] = int(row["cnt"]) if row is not None else 0
    return counts


def _restore_from_sqlite_path(
    source_path: Path,
    target_db_path: Path,
    safety_snapshot: SnapshotInfo,
) -> dict[str, int]:
    # Preserva registros locais de snapshots já existentes antes de sobrescrever o banco
    conn_before = get_connection(target_db_path)
    try:
        existing_backups = list_backups(conn_before)
    finally:
        conn_before.close()

    src = sqlite3.connect(str(source_path))
    dst = get_connection(target_db_path)
    try:
        src.backup(dst)
        apply_pragmas(dst)
    finally:
        dst.close()
        src.close()

    with transaction(target_db_path) as conn:
        for b in existing_backups:
            conn.execute(
                """
                INSERT OR IGNORE INTO backups_log (id, filename, checksum_sha256, size_bytes, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    b["id"],
                    b["filename"],
                    b["checksum_sha256"],
                    b["size_bytes"],
                    b["notes"],
                    b["created_at"],
                ),
            )
        _preserve_safety_snapshot_log(conn, safety_snapshot)
        return _count_tables(conn)


def create_snapshot(
    notes: str = "",
    *,
    db_path: Path | None = None,
    backups_dir: Path | None = None,
) -> SnapshotInfo:
    """Cria snapshot consistente via sqlite3.Connection.backup(), calcula SHA-256 e registra em backups_log."""
    resolved_db, resolved_backups = _resolve_paths(db_path, backups_dir)
    resolved_backups.mkdir(parents=True, exist_ok=True)

    snapshot_id = uuid4().hex
    ts_slug = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    filename = f"academy_{ts_slug}_{snapshot_id[:8]}.db"
    dest_path = _safe_snapshot_path(resolved_backups, filename)

    src = get_connection(resolved_db)
    dst = sqlite3.connect(str(dest_path))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()

    checksum = compute_file_sha256(dest_path)
    size_bytes = dest_path.stat().st_size

    with transaction(resolved_db) as conn:
        record = record_backup(
            conn,
            backup_id=snapshot_id,
            filename=filename,
            checksum_sha256=checksum,
            size_bytes=size_bytes,
            notes=notes.strip(),
        )

    return SnapshotInfo(
        id=record["id"],
        filename=record["filename"],
        checksum_sha256=record["checksum_sha256"],
        size_bytes=int(record["size_bytes"]),
        notes=record["notes"],
        created_at=record["created_at"],
        exists_on_disk=dest_path.is_file(),
    )


def list_snapshots(
    *,
    db_path: Path | None = None,
    backups_dir: Path | None = None,
) -> list[SnapshotInfo]:
    """Lista todos os snapshots registrados em backups_log verificando existência em disco."""
    resolved_db, resolved_backups = _resolve_paths(db_path, backups_dir)
    conn = get_connection(resolved_db)
    try:
        rows = list_backups(conn)
    finally:
        conn.close()

    items: list[SnapshotInfo] = []
    for row in rows:
        try:
            disk_path = _safe_snapshot_path(resolved_backups, row["filename"])
            exists = disk_path.is_file()
        except HTTPException:
            exists = False
        items.append(
            SnapshotInfo(
                id=row["id"],
                filename=row["filename"],
                checksum_sha256=row["checksum_sha256"],
                size_bytes=int(row["size_bytes"]),
                notes=row["notes"],
                created_at=row["created_at"],
                exists_on_disk=exists,
            )
        )
    return items


def export_db_file(db_path: Path | None = None) -> tuple[Path, str]:
    """Gera cópia consistente temporária do banco .db via sqlite3.Connection.backup()."""
    resolved_db, _ = _resolve_paths(db_path, None)
    ts_slug = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    download_name = f"python-research-academy-{ts_slug}.db"

    tmp = tempfile.NamedTemporaryFile(prefix="pra_export_", suffix=".db", delete=False)
    tmp_path = Path(tmp.name)
    tmp.close()

    src = get_connection(resolved_db)
    dst = sqlite3.connect(str(tmp_path))
    try:
        src.backup(dst)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    finally:
        dst.close()
        src.close()

    return tmp_path, download_name


def export_json_backup(db_path: Path | None = None) -> JsonBackupPayload:
    """Exporta todas as 8 tabelas em JSON assinado com checksum_sha256 canônico."""
    resolved_db, _ = _resolve_paths(db_path, None)
    conn = get_connection(resolved_db)
    try:
        tables = export_all_tables(conn)
    finally:
        conn.close()

    checksum = compute_tables_checksum(tables)
    return JsonBackupPayload(
        schema_version="1.0",
        exported_at=utc_now_iso(),
        checksum_sha256=checksum,
        tables=tables,
    )


def restore_json_backup(
    payload: dict[str, Any] | JsonBackupPayload,
    *,
    db_path: Path | None = None,
    backups_dir: Path | None = None,
) -> RestoreSummaryResponse:
    """Valida schema e checksum SHA-256, cria snapshot de segurança e restaura atomicamente."""
    try:
        parsed = (
            payload
            if isinstance(payload, JsonBackupPayload)
            else JsonBackupPayload.model_validate(payload)
        )
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Payload de backup JSON inválido: {exc}",
        ) from exc

    if set(parsed.tables.keys()) != set(REQUIRED_TABLES):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Backup JSON deve conter exatamente as 8 tabelas oficiais.",
        )

    expected_checksum = compute_tables_checksum(parsed.tables)
    if not hmac.compare_digest(expected_checksum, parsed.checksum_sha256.lower()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Checksum SHA-256 inválido: backup JSON adulterado ou corrompido.",
        )

    resolved_db, resolved_backups = _resolve_paths(db_path, backups_dir)
    safety_snapshot = create_snapshot(
        notes="Snapshot automático pré-restauração (JSON)",
        db_path=resolved_db,
        backups_dir=resolved_backups,
    )

    try:
        with transaction(resolved_db) as conn:
            replace_all_tables(conn, parsed.tables)
            _preserve_safety_snapshot_log(conn, safety_snapshot)
            counts = _count_tables(conn)
    except (ValueError, sqlite3.Error) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Falha ao restaurar tabelas do backup JSON: {exc}",
        ) from exc

    return RestoreSummaryResponse(
        restored=True,
        source="json",
        safety_snapshot_id=safety_snapshot.id,
        checksum_sha256=expected_checksum,
        table_counts=counts,
        message="Backup JSON restaurado com integridade referencial e checksum verificado.",
    )


def restore_db_upload(
    file_bytes: bytes,
    *,
    filename: str = "upload.db",
    db_path: Path | None = None,
    backups_dir: Path | None = None,
) -> RestoreSummaryResponse:
    """Valida upload .db (integrity_check + 8 tabelas), cria snapshot de segurança e restaura."""
    if not file_bytes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Arquivo de backup vazio.",
        )
    if len(file_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Arquivo de backup excede o limite máximo permitido (200 MB).",
        )

    resolved_db, resolved_backups = _resolve_paths(db_path, backups_dir)
    tmp = tempfile.NamedTemporaryFile(prefix="pra_restore_", suffix=".db", delete=False)
    tmp_path = Path(tmp.name)
    try:
        tmp.write(file_bytes)
        tmp.close()

        _validate_sqlite_file(tmp_path)
        upload_checksum = compute_file_sha256(tmp_path)
        safety_snapshot = create_snapshot(
            notes=f"Snapshot automático pré-restauração (upload: {filename})",
            db_path=resolved_db,
            backups_dir=resolved_backups,
        )
        counts = _restore_from_sqlite_path(tmp_path, resolved_db, safety_snapshot)
    finally:
        tmp_path.unlink(missing_ok=True)

    return RestoreSummaryResponse(
        restored=True,
        source="upload_db",
        safety_snapshot_id=safety_snapshot.id,
        checksum_sha256=upload_checksum,
        table_counts=counts,
        message=f"Banco SQLite restaurado a partir do arquivo {filename!r}.",
    )


def restore_snapshot(
    snapshot_id: str,
    *,
    db_path: Path | None = None,
    backups_dir: Path | None = None,
) -> RestoreSummaryResponse:
    """Verifica existência e SHA-256 de snapshot local, cria snapshot de segurança e restaura."""
    resolved_db, resolved_backups = _resolve_paths(db_path, backups_dir)

    conn = get_connection(resolved_db)
    try:
        record = get_backup(conn, snapshot_id)
    finally:
        conn.close()

    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Snapshot {snapshot_id!r} não encontrado.",
        )

    snapshot_path = _safe_snapshot_path(resolved_backups, record["filename"])
    if not snapshot_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Arquivo do snapshot {record['filename']!r} ausente em disco.",
        )

    actual_checksum = compute_file_sha256(snapshot_path)
    if not hmac.compare_digest(actual_checksum, str(record["checksum_sha256"]).lower()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Checksum SHA-256 do snapshot não confere: arquivo corrompido ou adulterado.",
        )

    _validate_sqlite_file(snapshot_path)

    safety_snapshot = create_snapshot(
        notes=f"Snapshot automático pré-restauração (snapshot: {snapshot_id})",
        db_path=resolved_db,
        backups_dir=resolved_backups,
    )
    counts = _restore_from_sqlite_path(snapshot_path, resolved_db, safety_snapshot)

    return RestoreSummaryResponse(
        restored=True,
        source="snapshot",
        safety_snapshot_id=safety_snapshot.id,
        checksum_sha256=actual_checksum,
        table_counts=counts,
        message=f"Snapshot {snapshot_id!r} restaurado com sucesso.",
    )
