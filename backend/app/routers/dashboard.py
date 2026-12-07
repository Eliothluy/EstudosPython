"""Router REST de perfil do pesquisador, dashboard acadêmico e roadmap."""

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, status

from app.config import settings
from app.db.database import get_db
from app.db.repositories import update_profile
from app.models.api import (
    DashboardResponse,
    ProfileResponse,
    ProfileUpdateRequest,
    RoadmapResponse,
)
from app.services import gamification
from app.services.content_loader import ContentLoader, get_content_loader
from app.services.submission_service import atomic_transaction

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/profile", response_model=ProfileResponse)
def get_user_profile(
    conn: sqlite3.Connection = Depends(get_db),
    loader: ContentLoader = Depends(get_content_loader),
) -> ProfileResponse:
    """Retorna perfil do pesquisador com XP total, nível atual e streaks."""
    try:
        return gamification.build_profile_response(conn, loader, settings.default_user_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.patch("/profile", response_model=ProfileResponse)
def patch_user_profile(
    payload: ProfileUpdateRequest,
    conn: sqlite3.Connection = Depends(get_db),
    loader: ContentLoader = Depends(get_content_loader),
) -> ProfileResponse:
    """Atualiza nome e/ou trilha de pesquisa do usuário padrão."""
    if payload.name is not None and not payload.name.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="O nome do pesquisador não pode ser vazio.",
        )
    if payload.research_track is not None and not payload.research_track.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="A trilha de pesquisa não pode ser vazia.",
        )

    with atomic_transaction(conn):
        updated = update_profile(
            conn,
            settings.default_user_id,
            name=payload.name,
            research_track=payload.research_track,
        )

    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Perfil do pesquisador não encontrado.",
        )

    return gamification.build_profile_response(conn, loader, settings.default_user_id)


@router.get("/dashboard", response_model=DashboardResponse)
def get_dashboard(
    conn: sqlite3.Connection = Depends(get_db),
    loader: ContentLoader = Depends(get_content_loader),
) -> DashboardResponse:
    """Retorna resumo completo do dashboard com métricas reais do SQLite."""
    return gamification.build_dashboard_response(conn, loader, settings.default_user_id)


@router.get("/roadmap", response_model=RoadmapResponse)
def get_roadmap(
    conn: sqlite3.Connection = Depends(get_db),
    loader: ContentLoader = Depends(get_content_loader),
) -> RoadmapResponse:
    """Retorna roadmap curricular dos 8 módulos com status de desbloqueio e maestria."""
    return gamification.build_roadmap_response(conn, loader, settings.default_user_id)
