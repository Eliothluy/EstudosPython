"""Camada de persistência SQLite WAL e repositórios transacionais."""

from app.db.database import (
    REQUIRED_TABLES,
    apply_pragmas,
    check_db_health,
    get_connection,
    get_db,
    init_db,
    transaction,
)

__all__ = [
    "REQUIRED_TABLES",
    "apply_pragmas",
    "check_db_health",
    "get_connection",
    "get_db",
    "init_db",
    "transaction",
]
