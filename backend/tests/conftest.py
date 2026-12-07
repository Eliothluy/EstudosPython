"""Fixtures compartilhadas para a suíte de QA da Python Research Academy."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.config import PROJECT_ROOT, settings
from app.db.database import init_db
from app.main import app
from app.services.content_loader import content_loader

CONTENT_DIR = (PROJECT_ROOT / "content").resolve()


@pytest.fixture()
def isolated_db(tmp_path: Path) -> Iterator[Path]:
    """Isola SQLite WAL e backups em tmp_path e restaura settings ao final."""
    orig_data_dir = settings.data_dir
    orig_db_path = settings.database_path
    orig_backups_dir = settings.backups_dir

    test_data_dir = tmp_path.resolve()
    test_db_path = (test_data_dir / "test.db").resolve()
    test_backups_dir = (test_data_dir / "backups").resolve()

    settings.data_dir = test_data_dir
    settings.database_path = test_db_path
    settings.backups_dir = test_backups_dir

    init_db()
    try:
        yield test_db_path
    finally:
        settings.data_dir = orig_data_dir
        settings.database_path = orig_db_path
        settings.backups_dir = orig_backups_dir


@pytest.fixture()
def client(isolated_db: Path) -> Iterator[TestClient]:
    """Fornece TestClient(app) com banco isolado e conteúdo oficial carregado."""
    orig_content_dir = settings.content_dir
    settings.content_dir = CONTENT_DIR
    content_loader.content_dir = CONTENT_DIR
    content_loader.reload(strict_concepts=True)

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        settings.content_dir = orig_content_dir
        content_loader.content_dir = orig_content_dir
        content_loader._loaded = False
