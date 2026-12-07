"""Dependências compartilhadas dos routers REST (resolução do perfil ativo)."""

import sqlite3

from fastapi import Depends, Header, HTTPException, status

from app.config import settings
from app.db.database import get_db
from app.db.repositories import get_profile


def get_current_user_id(
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
    conn: sqlite3.Connection = Depends(get_db),
) -> str:
    """Resolve o user_id ativo via header X-User-Id (fallback para perfil padrão)."""
    if x_user_id is None:
        return settings.default_user_id

    cleaned = x_user_id.strip()
    if not cleaned:
        return settings.default_user_id

    profile = get_profile(conn, user_id=cleaned)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Perfil {cleaned!r} não encontrado.",
        )
    return str(profile["id"])
