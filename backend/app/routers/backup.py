"""Router de exportação, restauração e snapshots com verificação SHA-256."""

from json import JSONDecodeError
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Body, File, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

from app.models.api import (
    JsonBackupPayload,
    RestoreSummaryResponse,
    SnapshotCreateRequest,
    SnapshotInfo,
    SnapshotsListResponse,
)
from app.services import backup_service

router = APIRouter(prefix="/api/backup", tags=["backup"])


def _unlink_temp_file(path: Path) -> None:
    path.unlink(missing_ok=True)


@router.get("/export")
def export_backup_db() -> FileResponse:
    """Gera snapshot consistente via sqlite3.Connection.backup() para download .db."""
    tmp_path, download_name = backup_service.export_db_file()
    return FileResponse(
        path=str(tmp_path),
        media_type="application/octet-stream",
        filename=download_name,
        background=BackgroundTask(_unlink_temp_file, tmp_path),
    )


@router.get("/export/json", response_model=JsonBackupPayload)
def export_backup_json() -> JsonBackupPayload:
    """Exporta todas as 8 tabelas em JSON assinado com checksum_sha256 canônico."""
    return backup_service.export_json_backup()


@router.post("/restore", response_model=RestoreSummaryResponse)
async def restore_backup(
    request: Request,
    file: UploadFile | None = File(default=None),
) -> RestoreSummaryResponse:
    """Restaura banco via upload multipart (.db) ou payload JSON assinado."""
    content_type = request.headers.get("content-type", "").lower()
    if "application/json" in content_type and file is None:
        try:
            payload = await request.json()
        except JSONDecodeError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"JSON inválido no corpo da requisição: {exc}",
            ) from exc
        if not isinstance(payload, dict):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Payload JSON deve ser um objeto.",
            )
        return backup_service.restore_json_backup(payload)

    if file is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Envie um arquivo .db em multipart/form-data (campo 'file') ou payload JSON.",
        )

    file_bytes = await file.read()
    return backup_service.restore_db_upload(
        file_bytes,
        filename=file.filename or "upload.db",
    )


@router.post("/restore/json", response_model=RestoreSummaryResponse)
def restore_backup_json(payload: dict[str, Any] = Body(...)) -> RestoreSummaryResponse:
    """Restaura todas as 8 tabelas a partir de payload JSON com validação SHA-256."""
    return backup_service.restore_json_backup(payload)


@router.get("/snapshots", response_model=SnapshotsListResponse)
def list_snapshots() -> SnapshotsListResponse:
    """Lista snapshots registrados em backups_log verificando existência em disco."""
    return SnapshotsListResponse(snapshots=backup_service.list_snapshots())


@router.post(
    "/snapshots",
    response_model=SnapshotInfo,
    status_code=status.HTTP_201_CREATED,
)
def create_snapshot(
    payload: SnapshotCreateRequest | None = Body(default=None),
) -> SnapshotInfo:
    """Cria novo snapshot local em data/backups/ com SHA-256 e grava em backups_log."""
    notes = payload.notes if payload is not None else ""
    return backup_service.create_snapshot(notes=notes)


@router.post("/snapshots/{snapshot_id}/restore", response_model=RestoreSummaryResponse)
def restore_snapshot(snapshot_id: str) -> RestoreSummaryResponse:
    """Valida checksum SHA-256 e integridade do snapshot local e restaura o banco."""
    return backup_service.restore_snapshot(snapshot_id)
