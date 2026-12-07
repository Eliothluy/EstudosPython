"""Configurações centralizadas do backend Python Research Academy."""

from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Configurações da aplicação carregadas com suporte a variáveis PRA_*."""

    model_config = SettingsConfigDict(
        env_prefix="PRA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Python Research Academy"
    app_version: str = "0.1.0"

    project_root: Path = PROJECT_ROOT
    data_dir: Path = PROJECT_ROOT / "data"
    database_path: Path = PROJECT_ROOT / "data" / "academy.db"
    backups_dir: Path = PROJECT_ROOT / "data" / "backups"
    content_dir: Path = PROJECT_ROOT / "content"
    frontend_dist_dir: Path = PROJECT_ROOT / "frontend" / "dist"

    sandbox_backend: Literal["auto", "docker", "bwrap"] = "auto"
    sandbox_image: str = "pra-python-sandbox:latest"
    sandbox_default_timeout: int = Field(default=5, ge=1, le=60)
    sandbox_default_memory_mb: int = Field(default=256, ge=64, le=2048)

    default_user_id: str = "default"
    default_user_name: str = "Pesquisador Python"
    default_research_track: str = "5G/6G & Open RAN Research"

    ollama_enabled: bool = False
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5-coder:7b"
    ollama_timeout_seconds: float = Field(default=8.0, ge=1.0, le=60.0)

    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
            "http://127.0.0.1:4173",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
            "http://localhost:8010",
            "http://127.0.0.1:8010",
        ]
    )

    @model_validator(mode="after")
    def _normalize_paths(self) -> "Settings":
        self.project_root = self.project_root.resolve()
        self.data_dir = self.data_dir.resolve()

        if "database_path" not in self.model_fields_set and "data_dir" in self.model_fields_set:
            self.database_path = self.data_dir / "academy.db"
        else:
            self.database_path = self.database_path.resolve()

        if "backups_dir" not in self.model_fields_set and "data_dir" in self.model_fields_set:
            self.backups_dir = self.data_dir / "backups"
        else:
            self.backups_dir = self.backups_dir.resolve()

        self.content_dir = self.content_dir.resolve()
        self.frontend_dist_dir = self.frontend_dist_dir.resolve()
        self.ollama_base_url = self.ollama_base_url.rstrip("/")
        return self


settings = Settings()


def get_settings() -> Settings:
    """Retorna instância de configurações ativa (compatível com Depends)."""
    return settings
