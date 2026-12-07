"""Router REST de perfis multi-usuário, perfil ativo, dashboard acadêmico e roadmap."""

import re
import sqlite3
import unicodedata
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status

from app.config import settings
from app.db.database import get_db
from app.db.repositories import (
    ProfileAlreadyExistsError,
    create_profile,
    delete_profile,
    get_total_xp,
    list_profiles,
    update_profile,
)
from app.models.api import (
    DashboardResponse,
    DeleteProfileResponse,
    ProfileCreateRequest,
    ProfileListItem,
    ProfileResponse,
    ProfilesListResponse,
    ProfileUpdateRequest,
    RoadmapResponse,
)
from app.routers.deps import get_current_user_id
from app.services import gamification
from app.services.content_loader import ContentLoader, get_content_loader
from app.services.submission_service import atomic_transaction

router = APIRouter(prefix="/api", tags=["dashboard"])


def _generate_profile_slug(name: str) -> str:
    ascii_name = (
        unicodedata.normalize("NFKD", name)
        .encode("ascii", "ignore")
        .decode("ascii")
        .lower()
    )
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name).strip("-")
    if not slug or not slug[0].isalnum():
        slug = "researcher"
    prefix = slug[:30].rstrip("-") or "researcher"
    return f"{prefix}-{uuid4().hex[:6]}"


@router.get("/profiles", response_model=ProfilesListResponse)
def get_profiles(
    conn: sqlite3.Connection = Depends(get_db),
    loader: ContentLoader = Depends(get_content_loader),
) -> ProfilesListResponse:
    """Lista todos os perfis locais com XP total e nível real calculados."""
    levels = loader.get_levels()
    items: list[ProfileListItem] = []
    for row in list_profiles(conn):
        total_xp = get_total_xp(conn, user_id=str(row["id"]))
        level_prog = gamification.compute_level_progress(total_xp, levels)
        items.append(
            ProfileListItem(
                id=str(row["id"]),
                name=str(row["name"]),
                research_track=str(row["research_track"]),
                created_at=str(row["created_at"]),
                total_xp=total_xp,
                level=level_prog.current_level,
                level_title=level_prog.level_title,
            )
        )
    return ProfilesListResponse(profiles=items)


@router.post(
    "/profiles",
    response_model=ProfileListItem,
    status_code=status.HTTP_201_CREATED,
)
def create_user_profile(
    payload: ProfileCreateRequest,
    conn: sqlite3.Connection = Depends(get_db),
    loader: ContentLoader = Depends(get_content_loader),
) -> ProfileListItem:
    """Cria um novo perfil de pesquisador com ID slug opcional ou autogerado."""
    profile_id = payload.id if payload.id is not None else _generate_profile_slug(payload.name)

    try:
        with atomic_transaction(conn):
            created = create_profile(
                conn,
                profile_id,
                payload.name,
                payload.research_track,
            )
    except ProfileAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    level_prog = gamification.compute_level_progress(0, loader.get_levels())
    return ProfileListItem(
        id=str(created["id"]),
        name=str(created["name"]),
        research_track=str(created["research_track"]),
        created_at=str(created["created_at"]),
        total_xp=0,
        level=level_prog.current_level,
        level_title=level_prog.level_title,
    )


@router.delete("/profiles/{profile_id}", response_model=DeleteProfileResponse)
def remove_user_profile(
    profile_id: str,
    conn: sqlite3.Connection = Depends(get_db),
) -> DeleteProfileResponse:
    """Remove um perfil não-padrão e todos os dados associados (ON DELETE CASCADE)."""
    if profile_id in (settings.default_user_id, "default"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Não é permitido remover o perfil padrão 'default'.",
        )

    try:
        with atomic_transaction(conn):
            deleted = delete_profile(conn, profile_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Perfil {profile_id!r} não encontrado.",
        )

    return DeleteProfileResponse(deleted=True, id=profile_id)


@router.get("/profile", response_model=ProfileResponse)
def get_user_profile(
    user_id: str = Depends(get_current_user_id),
    conn: sqlite3.Connection = Depends(get_db),
    loader: ContentLoader = Depends(get_content_loader),
) -> ProfileResponse:
    """Retorna perfil ativo com XP total, nível atual e streaks."""
    try:
        return gamification.build_profile_response(conn, loader, user_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.patch("/profile", response_model=ProfileResponse)
def patch_user_profile(
    payload: ProfileUpdateRequest,
    user_id: str = Depends(get_current_user_id),
    conn: sqlite3.Connection = Depends(get_db),
    loader: ContentLoader = Depends(get_content_loader),
) -> ProfileResponse:
    """Atualiza nome e/ou trilha de pesquisa do perfil ativo."""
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
            user_id,
            name=payload.name,
            research_track=payload.research_track,
        )

    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Perfil do pesquisador não encontrado.",
        )

    return gamification.build_profile_response(conn, loader, user_id)


@router.get("/dashboard", response_model=DashboardResponse)
def get_dashboard(
    user_id: str = Depends(get_current_user_id),
    conn: sqlite3.Connection = Depends(get_db),
    loader: ContentLoader = Depends(get_content_loader),
) -> DashboardResponse:
    """Retorna resumo completo do dashboard para o perfil ativo."""
    return gamification.build_dashboard_response(conn, loader, user_id)


@router.get("/roadmap", response_model=RoadmapResponse)
def get_roadmap(
    user_id: str = Depends(get_current_user_id),
    conn: sqlite3.Connection = Depends(get_db),
    loader: ContentLoader = Depends(get_content_loader),
) -> RoadmapResponse:
    """Retorna roadmap curricular dos 8 módulos para o perfil ativo."""
    return gamification.build_roadmap_response(conn, loader, user_id)
