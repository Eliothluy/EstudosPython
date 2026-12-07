"""Carregamento e validação estrita de schemas JSON em content/."""

import json
import logging
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from app.config import settings
from app.models.content import (
    AchievementDefinition,
    AchievementsFile,
    ConceptDefinition,
    ConceptsFile,
    ExerciseDefinition,
    ExercisesFile,
    LevelDefinition,
    LevelsFile,
    ModuleBundle,
    ModuleMeta,
    ProjectDefinition,
)

logger = logging.getLogger(__name__)


class ContentValidationError(ValueError):
    """Erro disparado quando algum arquivo em content/ viola o schema oficial."""


def _read_json(path: Path) -> Any:
    try:
        raw_text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ContentValidationError(f"Erro ao ler arquivo {path}: {exc}") from exc
    try:
        return json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ContentValidationError(f"JSON inválido em {path}: {exc}") from exc


class ContentLoader:
    """Carrega e indexa níveis, conquistas, conceitos e módulos em content/."""

    def __init__(self, content_dir: Path | None = None, *, auto_load: bool = False) -> None:
        self.content_dir = (
            Path(content_dir).resolve() if content_dir is not None else settings.content_dir
        )
        self._levels: list[LevelDefinition] = []
        self._achievements: list[AchievementDefinition] = []
        self._concepts: dict[str, ConceptDefinition] = {}
        self._modules: dict[str, ModuleBundle] = {}
        self._exercises_index: dict[str, ExerciseDefinition] = {}
        self._exercise_to_module: dict[str, str] = {}
        self._loaded = False

        if auto_load:
            self.reload()

    def _ensure_loaded(self) -> None:
        if not self._loaded:
            self.reload()

    def reload(self, *, strict_concepts: bool = False) -> None:
        """Recarrega todo o conteúdo em disco com validação estrita dos arquivos presentes."""
        levels: list[LevelDefinition] = []
        achievements: list[AchievementDefinition] = []
        concepts: dict[str, ConceptDefinition] = {}
        bundles: list[ModuleBundle] = []

        if self.content_dir.is_dir():
            levels_path = self.content_dir / "levels.json"
            if levels_path.is_file():
                try:
                    levels_file = LevelsFile.model_validate(_read_json(levels_path))
                    levels = list(levels_file.levels)
                except ValidationError as exc:
                    raise ContentValidationError(
                        f"Schema inválido em {levels_path}: {exc}"
                    ) from exc

            achievements_path = self.content_dir / "achievements.json"
            if achievements_path.is_file():
                try:
                    ach_file = AchievementsFile.model_validate(_read_json(achievements_path))
                    achievements = list(ach_file.achievements)
                except ValidationError as exc:
                    raise ContentValidationError(
                        f"Schema inválido em {achievements_path}: {exc}"
                    ) from exc

            concepts_path = self.content_dir / "concepts.json"
            if concepts_path.is_file():
                try:
                    concepts_file = ConceptsFile.model_validate(_read_json(concepts_path))
                    concepts = {c.id: c for c in concepts_file.concepts}
                except ValidationError as exc:
                    raise ContentValidationError(
                        f"Schema inválido em {concepts_path}: {exc}"
                    ) from exc

            modules_root = self.content_dir / "modules"
            if modules_root.is_dir():
                for mod_dir in sorted(modules_root.iterdir(), key=lambda p: p.name):
                    if not mod_dir.is_dir() or mod_dir.name.startswith((".", "_")):
                        continue
                    bundle = self._load_module_dir(mod_dir)
                    bundles.append(bundle)

        bundles.sort(key=lambda b: b.order)

        modules_map: dict[str, ModuleBundle] = {}
        seen_orders: set[int] = set()
        exercises_index: dict[str, ExerciseDefinition] = {}
        exercise_to_module: dict[str, str] = {}

        for bundle in bundles:
            if bundle.id in modules_map:
                raise ContentValidationError(f"ID de módulo duplicado: {bundle.id!r}")
            if bundle.order in seen_orders:
                raise ContentValidationError(f"Ordem de módulo duplicada: {bundle.order}")
            seen_orders.add(bundle.order)
            modules_map[bundle.id] = bundle

            for item in bundle.all_items:
                if item.id in exercises_index:
                    raise ContentValidationError(
                        f"ID de exercício/projeto duplicado entre módulos: {item.id!r}"
                    )
                exercises_index[item.id] = item
                exercise_to_module[item.id] = bundle.id

        self._levels = levels
        self._achievements = achievements
        self._concepts = concepts
        self._modules = modules_map
        self._exercises_index = exercises_index
        self._exercise_to_module = exercise_to_module
        self._loaded = True

        missing_concepts = self.validate_concept_references()
        if missing_concepts:
            msg = (
                "Conceitos referenciados nos módulos ausentes em concepts.json: "
                + ", ".join(missing_concepts[:10])
            )
            if strict_concepts:
                raise ContentValidationError(msg)
            logger.warning(msg)

    def _load_module_dir(self, mod_dir: Path) -> ModuleBundle:
        module_path = mod_dir / "module.json"
        exercises_path = mod_dir / "exercises.json"
        project_path = mod_dir / "project.json"

        for required in (module_path, exercises_path, project_path):
            if not required.is_file():
                raise ContentValidationError(
                    f"Arquivo obrigatório ausente no módulo {mod_dir.name}: {required}"
                )

        try:
            module_meta = ModuleMeta.model_validate(_read_json(module_path))
            exercises_file = ExercisesFile.model_validate(_read_json(exercises_path))
            project_def = ProjectDefinition.model_validate(_read_json(project_path))
            return ModuleBundle(
                module=module_meta,
                exercises=exercises_file.exercises,
                project=project_def,
            )
        except ValidationError as exc:
            raise ContentValidationError(
                f"Falha de validação Pydantic no módulo {mod_dir.name}: {exc}"
            ) from exc

    def validate_concept_references(self) -> list[str]:
        """Retorna erros de conceitos referenciados inexistentes em concepts.json."""
        self._ensure_loaded()
        if not self._modules or not self._concepts:
            return []

        known = set(self._concepts.keys())
        errors: list[str] = []
        for bundle in self._modules.values():
            for lesson in bundle.module.lessons:
                for concept in lesson.concepts:
                    if concept not in known:
                        errors.append(f"{bundle.id}/{lesson.id}:{concept}")
            for item in bundle.all_items:
                for concept in item.concepts:
                    if concept not in known:
                        errors.append(f"{bundle.id}/{item.id}:{concept}")
        return errors

    def list_modules(self) -> list[ModuleBundle]:
        """Retorna todos os módulos carregados ordenados por order."""
        self._ensure_loaded()
        return list(self._modules.values())

    def get_module(self, module_id: str) -> ModuleBundle | None:
        """Retorna um módulo completo pelo ID ou None."""
        self._ensure_loaded()
        return self._modules.get(module_id)

    def get_exercise(self, exercise_id: str) -> ExerciseDefinition | None:
        """Retorna um exercício regular ou projeto (m0X-proj) pelo ID."""
        self._ensure_loaded()
        return self._exercises_index.get(exercise_id)

    def get_module_for_exercise(self, exercise_id: str) -> ModuleBundle | None:
        """Retorna o ModuleBundle ao qual o exercício/projeto pertence."""
        self._ensure_loaded()
        module_id = self._exercise_to_module.get(exercise_id)
        return self._modules.get(module_id) if module_id else None

    def get_all_exercises(self, *, include_projects: bool = True) -> list[ExerciseDefinition]:
        """Retorna lista ordenada de todos os exercícios (e opcionalmente projetos)."""
        self._ensure_loaded()
        items: list[ExerciseDefinition] = []
        for bundle in self._modules.values():
            items.extend(bundle.exercises)
            if include_projects:
                items.append(bundle.project)
        return items

    def get_levels(self) -> list[LevelDefinition]:
        """Retorna os 12 níveis configurados em levels.json."""
        self._ensure_loaded()
        return list(self._levels)

    def get_achievements(self) -> list[AchievementDefinition]:
        """Retorna as 16 conquistas configuradas em achievements.json."""
        self._ensure_loaded()
        return list(self._achievements)

    def get_concepts(self) -> list[ConceptDefinition]:
        """Retorna o catálogo completo de conceitos científicos."""
        self._ensure_loaded()
        return list(self._concepts.values())

    def get_concept(self, concept_id: str) -> ConceptDefinition | None:
        """Busca um conceito específico pelo ID."""
        self._ensure_loaded()
        return self._concepts.get(concept_id)

    def get_content_counts(self) -> dict[str, int]:
        """Retorna contagens agregadas de módulos, exercícios e projetos carregados."""
        self._ensure_loaded()
        modules_count = len(self._modules)
        exercises_count = sum(len(b.exercises) for b in self._modules.values())
        return {
            "modules": modules_count,
            "exercises": exercises_count,
            "projects": modules_count,
        }


content_loader = ContentLoader(auto_load=False)


def get_content_loader() -> ContentLoader:
    """Dependência FastAPI que fornece o ContentLoader inicializado."""
    if content_loader.content_dir != settings.content_dir:
        content_loader.content_dir = settings.content_dir
        content_loader.reload()
    else:
        content_loader._ensure_loaded()
    return content_loader
