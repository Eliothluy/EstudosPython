"""Modelos Pydantic v2 estritos para os schemas JSON em content/."""

from collections import Counter
import re
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

Difficulty = Literal[
    "very_easy",
    "easy",
    "intermediate",
    "hard",
    "advanced",
    "challenge",
    "project",
]

RegularDifficulty = Literal[
    "very_easy",
    "easy",
    "intermediate",
    "hard",
    "advanced",
    "challenge",
]

EXPECTED_EXERCISE_XP: dict[str, int] = {
    "very_easy": 10,
    "easy": 20,
    "intermediate": 35,
    "hard": 50,
    "advanced": 75,
    "challenge": 50,
}

EXPECTED_PROJECT_XP: dict[int, int] = {
    0: 150,
    1: 150,
    2: 175,
    3: 200,
    4: 200,
    5: 225,
    6: 250,
    7: 275,
    8: 300,
}

EXPECTED_LEVEL_MIN_XP: tuple[int, ...] = (
    0,
    100,
    250,
    450,
    750,
    1150,
    1650,
    2250,
    2950,
    3650,
    4250,
    4700,
)

_EXERCISE_ID_RE = re.compile(r"^m0([0-8])-ex([0-9]{2})$")
_PROJECT_ID_RE = re.compile(r"^m0([0-8])-proj$")
_MODULE_ID_RE = re.compile(r"^mod-0([0-8])-[a-z0-9-]+$")


class CompletionCriteria(BaseModel):
    """Critérios obrigatórios de progressão e maestria do módulo."""

    unlock_next_min_exercises: int = Field(default=7, ge=1)
    mastery_min_exercises: int = Field(default=8, ge=1)
    require_project_for_mastery: Literal[True] = True


class SandboxProfile(BaseModel):
    """Limites padrão de execução do sandbox para o módulo."""

    timeout_seconds: int = Field(default=5, ge=1, le=60)
    memory_limit_mb: int = Field(default=256, ge=64, le=2048)


class CodeExample(BaseModel):
    """Exemplo de código ilustrativo dentro de uma lição."""

    title: str = Field(..., min_length=1)
    code: str = Field(..., min_length=1)
    explanation: str | None = None


class Lesson(BaseModel):
    """Lição teórica com suporte a Markdown + KaTeX (0 XP ao ler)."""

    id: str = Field(..., min_length=1)
    order: int = Field(..., ge=1)
    title: str = Field(..., min_length=1)
    summary: str = Field(..., min_length=1)
    concepts: list[str] = Field(..., min_length=1)
    content_markdown: str = Field(..., min_length=1)
    code_examples: list[CodeExample] = Field(default_factory=list)


class ModuleMeta(BaseModel):
    """Schema oficial de content/modules/mod_0X/module.json."""

    id: str = Field(..., min_length=1)
    order: int = Field(..., ge=0, le=8)
    tier: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    subtitle: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    learning_objectives: list[str] = Field(..., min_length=1)
    prerequisites: list[str] = Field(default_factory=list)
    completion_criteria: CompletionCriteria
    sandbox_profile: SandboxProfile
    lessons: list[Lesson] = Field(..., min_length=4)

    @model_validator(mode="after")
    def _validate_module_consistency(self) -> "ModuleMeta":
        match = _MODULE_ID_RE.match(self.id)
        if not match:
            raise ValueError(
                f"ID de módulo inválido: {self.id!r}. Esperado formato 'mod-0X-slug'."
            )
        if int(match.group(1)) != self.order:
            raise ValueError(
                f"Ordem do módulo ({self.order}) diverge do prefixo do ID ({self.id!r})."
            )

        lesson_ids = [lesson.id for lesson in self.lessons]
        if len(set(lesson_ids)) != len(lesson_ids):
            raise ValueError(f"IDs de lições duplicados no módulo {self.id!r}.")

        lesson_orders = [lesson.order for lesson in self.lessons]
        if len(set(lesson_orders)) != len(lesson_orders):
            raise ValueError(f"Ordens de lições duplicadas no módulo {self.id!r}.")
        return self


class ExerciseExample(BaseModel):
    """Exemplo ilustrativo de entrada/saída de um exercício."""

    input: str
    output: str
    explanation: str = ""


class TestCase(BaseModel):
    """Caso de teste público ou oculto executado pelo harness."""

    id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    test_code: str = Field(..., min_length=1)
    hint_on_fail: str = Field(..., min_length=1)


class HintItem(BaseModel):
    """Dica progressiva em 3 níveis."""

    level: Literal[1, 2, 3]
    text: str = Field(..., min_length=1)


class ExerciseDefinition(BaseModel):
    """Schema estrutural compartilhado entre exercícios regulares e projetos."""

    id: str = Field(..., min_length=1)
    module_id: str = Field(..., min_length=1)
    order: int = Field(..., ge=1, le=99)
    title: str = Field(..., min_length=1)
    learning_objective: str | None = None
    unit: str | None = None
    unit_order: int | None = Field(default=None, ge=1, le=20)
    statement: str = Field(..., min_length=1)
    context: str = Field(..., min_length=1)
    difficulty: Difficulty
    xp: int = Field(..., gt=0)
    concepts: list[str] = Field(..., min_length=1)
    requirements: list[str] = Field(..., min_length=1)
    starter_code: str
    examples: list[ExerciseExample] = Field(default_factory=list)
    public_tests: list[TestCase]
    hidden_tests: list[TestCase]
    evaluation_criteria: list[str] = Field(default_factory=list)
    hints: list[HintItem]
    reference_solution: str = Field(..., min_length=1)
    solution_explanation: str = Field(..., min_length=1)
    execution_mode: Literal["module", "script"] = "module"
    timeout_seconds: int = Field(default=5, ge=1, le=60)
    memory_limit_mb: int = Field(default=256, ge=64, le=2048)

    @model_validator(mode="after")
    def _validate_exercise_rules(self) -> "ExerciseDefinition":
        if len(self.hints) != 3:
            raise ValueError(
                f"Item {self.id!r} deve ter exatamente 3 dicas, encontrado {len(self.hints)}."
            )
        hint_levels = {h.level for h in self.hints}
        if hint_levels != {1, 2, 3}:
            raise ValueError(
                f"Item {self.id!r} deve ter dicas nos níveis {{1, 2, 3}}, recebido {hint_levels}."
            )
        self.hints = sorted(self.hints, key=lambda h: h.level)

        all_test_ids = [t.id for t in self.public_tests] + [t.id for t in self.hidden_tests]
        if len(set(all_test_ids)) != len(all_test_ids):
            raise ValueError(f"IDs de testes duplicados em {self.id!r}.")

        if self.difficulty == "project":
            if not _PROJECT_ID_RE.match(self.id):
                raise ValueError(
                    f"ID de projeto inválido: {self.id!r}. Esperado 'm0X-proj'."
                )
            if self.order < 11:
                raise ValueError(f"Projeto {self.id!r} deve ter order >= 11.")
            if not (150 <= self.xp <= 300):
                raise ValueError(f"XP de projeto {self.id!r} deve estar entre 150 e 300.")
            if len(self.public_tests) < 3:
                raise ValueError(
                    f"Projeto {self.id!r} requer >= 3 public_tests (encontrado {len(self.public_tests)})."
                )
            if len(self.hidden_tests) < 4:
                raise ValueError(
                    f"Projeto {self.id!r} requer >= 4 hidden_tests (encontrado {len(self.hidden_tests)})."
                )
        else:
            if not _EXERCISE_ID_RE.match(self.id):
                raise ValueError(
                    f"ID de exercício inválido: {self.id!r}. Esperado 'm0X-ex01'..'m0X-ex99'."
                )
            if self.module_id.startswith("mod-00-"):
                if not (1 <= self.order <= 99):
                    raise ValueError(
                        f"Exercício {self.id!r} deve ter order entre 1 e 99."
                    )
                if not (self.learning_objective and self.learning_objective.strip()):
                    raise ValueError(
                        f"Exercício {self.id!r} do Módulo 0 deve possuir learning_objective."
                    )
                if not (self.unit and self.unit.strip()):
                    raise ValueError(
                        f"Exercício {self.id!r} do Módulo 0 deve possuir unit."
                    )
                if self.unit_order is None:
                    raise ValueError(
                        f"Exercício {self.id!r} do Módulo 0 deve possuir unit_order."
                    )
            elif not (1 <= self.order <= 10):
                raise ValueError(f"Exercício {self.id!r} deve ter order entre 1 e 10.")

            expected_xp = EXPECTED_EXERCISE_XP[self.difficulty]
            if self.xp != expected_xp:
                raise ValueError(
                    f"Exercício {self.id!r} ({self.difficulty}) deve valer {expected_xp} XP, recebido {self.xp}."
                )
            if len(self.public_tests) < 2:
                raise ValueError(
                    f"Exercício {self.id!r} requer >= 2 public_tests (encontrado {len(self.public_tests)})."
                )
            if len(self.hidden_tests) < 3:
                raise ValueError(
                    f"Exercício {self.id!r} requer >= 3 hidden_tests (encontrado {len(self.hidden_tests)})."
                )

        return self


class ProjectDefinition(ExerciseDefinition):
    """Schema específico para project.json (difficulty == 'project')."""

    difficulty: Literal["project"] = "project"


class ExercisesFile(BaseModel):
    """Schema oficial de content/modules/mod_0X/exercises.json."""

    module_id: str = Field(..., min_length=1)
    exercises: list[ExerciseDefinition] = Field(..., min_length=10)

    @model_validator(mode="after")
    def _validate_exercises_distribution(self) -> "ExercisesFile":
        ids = [ex.id for ex in self.exercises]
        if len(set(ids)) != len(self.exercises):
            raise ValueError(f"IDs de exercícios duplicados em {self.module_id!r}.")

        orders = sorted(ex.order for ex in self.exercises)
        expected_orders = list(range(1, len(self.exercises) + 1))
        if orders != expected_orders:
            raise ValueError(
                f"Ordens dos exercícios em {self.module_id!r} devem ser 1..{len(self.exercises)}, recebido {orders}."
            )

        for ex in self.exercises:
            if ex.module_id != self.module_id:
                raise ValueError(
                    f"Exercício {ex.id!r} tem module_id={ex.module_id!r}, esperado {self.module_id!r}."
                )
            if ex.difficulty == "project":
                raise ValueError(
                    f"exercises.json de {self.module_id!r} não pode conter difficulty='project' ({ex.id!r})."
                )

        dist = Counter(ex.difficulty for ex in self.exercises)
        if self.module_id.startswith("mod-00-"):
            if len(self.exercises) < 35:
                raise ValueError(
                    f"Módulo 0 ({self.module_id!r}) requer >= 35 exercícios (encontrado {len(self.exercises)})."
                )
            expected_beginner_diffs = {"very_easy", "easy", "intermediate", "challenge"}
            if set(dist.keys()) != expected_beginner_diffs:
                raise ValueError(
                    f"Dificuldades em {self.module_id!r} devem cobrir exatamente {sorted(expected_beginner_diffs)}, recebido {dict(dist)}."
                )
        else:
            if len(self.exercises) != 10:
                raise ValueError(
                    f"Módulo {self.module_id!r} deve ter exatamente 10 exercícios (encontrado {len(self.exercises)})."
                )
            expected_dist = {
                "very_easy": 2,
                "easy": 2,
                "intermediate": 2,
                "hard": 2,
                "advanced": 2,
            }
            if dict(dist) != expected_dist:
                raise ValueError(
                    f"Distribuição de dificuldades em {self.module_id!r} inválida: {dict(dist)} (esperado {expected_dist})."
                )

        self.exercises = sorted(self.exercises, key=lambda ex: ex.order)
        return self


class ModuleBundle(BaseModel):
    """Agregado validado contendo módulo, exercícios e 1 projeto."""

    module: ModuleMeta
    exercises: list[ExerciseDefinition]
    project: ProjectDefinition

    @model_validator(mode="after")
    def _validate_bundle(self) -> "ModuleBundle":
        criteria = self.module.completion_criteria
        if self.module.order == 0:
            if len(self.exercises) < 35:
                raise ValueError(
                    f"Módulo {self.module.id!r} deve ter >= 35 exercícios (encontrado {len(self.exercises)})."
                )
            if self.project.order != len(self.exercises) + 1:
                raise ValueError(
                    f"Projeto {self.project.id!r} deve ter order={len(self.exercises) + 1}."
                )
            if criteria.unlock_next_min_exercises > len(self.exercises):
                raise ValueError(
                    f"unlock_next_min_exercises ({criteria.unlock_next_min_exercises}) excede total de exercícios ({len(self.exercises)})."
                )
            if (
                criteria.mastery_min_exercises < criteria.unlock_next_min_exercises
                or criteria.mastery_min_exercises > len(self.exercises)
            ):
                raise ValueError(
                    f"mastery_min_exercises ({criteria.mastery_min_exercises}) inválido para {len(self.exercises)} exercícios."
                )
        else:
            if len(self.exercises) != 10:
                raise ValueError(
                    f"Módulo {self.module.id!r} deve ter exatamente 10 exercícios."
                )
            if self.project.order != 11:
                raise ValueError(
                    f"Projeto {self.project.id!r} deve ter order=11."
                )
            if criteria.unlock_next_min_exercises != 7 or criteria.mastery_min_exercises != 8:
                raise ValueError(
                    f"Critérios de conclusão padrão inválidos em {self.module.id!r}."
                )

        expected_prefix = f"m0{self.module.order}-"
        for ex in self.exercises:
            if ex.module_id != self.module.id:
                raise ValueError(
                    f"Exercício {ex.id!r} não pertence ao módulo {self.module.id!r}."
                )
            if not ex.id.startswith(expected_prefix):
                raise ValueError(
                    f"Exercício {ex.id!r} deve começar com {expected_prefix!r} para módulo ordem {self.module.order}."
                )

        if self.project.module_id != self.module.id:
            raise ValueError(
                f"Projeto {self.project.id!r} tem module_id={self.project.module_id!r}, esperado {self.module.id!r}."
            )
        if not self.project.id.startswith(expected_prefix):
            raise ValueError(
                f"Projeto {self.project.id!r} deve começar com {expected_prefix!r}."
            )

        expected_proj_xp = EXPECTED_PROJECT_XP[self.module.order]
        if self.project.xp != expected_proj_xp:
            raise ValueError(
                f"Projeto {self.project.id!r} deve valer {expected_proj_xp} XP, recebido {self.project.xp}."
            )

        return self

    @property
    def id(self) -> str:
        return self.module.id

    @property
    def order(self) -> int:
        return self.module.order

    @property
    def all_items(self) -> list[ExerciseDefinition]:
        return [*self.exercises, self.project]

    @property
    def exercise_ids(self) -> list[str]:
        return [ex.id for ex in self.exercises]

    @property
    def total_xp(self) -> int:
        return sum(ex.xp for ex in self.exercises) + self.project.xp


class LevelDefinition(BaseModel):
    """Definição de um dos 12 níveis progressivos."""

    level: int = Field(..., ge=1, le=12)
    title: str = Field(..., min_length=1)
    min_xp: int = Field(..., ge=0)
    badge: str = Field(..., min_length=1)
    description: str = ""


class LevelsFile(BaseModel):
    """Schema validado de content/levels.json (exatos 12 níveis)."""

    levels: list[LevelDefinition] = Field(..., min_length=12, max_length=12)

    @model_validator(mode="before")
    @classmethod
    def _accept_list_or_wrapper(cls, data: Any) -> Any:
        if isinstance(data, list):
            return {"levels": data}
        return data

    @model_validator(mode="after")
    def _validate_levels(self) -> "LevelsFile":
        sorted_levels = sorted(self.levels, key=lambda lv: lv.level)
        level_nums = [lv.level for lv in sorted_levels]
        if level_nums != list(range(1, 13)):
            raise ValueError(f"Níveis devem ser exatamente 1..12, recebido {level_nums}.")
        min_xps = tuple(lv.min_xp for lv in sorted_levels)
        if min_xps != EXPECTED_LEVEL_MIN_XP:
            raise ValueError(
                f"Faixas min_xp inválidas: recebido {min_xps}, esperado {EXPECTED_LEVEL_MIN_XP}."
            )
        self.levels = sorted_levels
        return self


class AchievementDefinition(BaseModel):
    """Definição de uma das 16 conquistas oficiais."""

    id: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    category: str = Field(..., min_length=1)
    icon: str = Field(..., min_length=1)
    xp_bonus: int = Field(..., ge=0)
    criteria: dict[str, Any]


class AchievementsFile(BaseModel):
    """Schema validado de content/achievements.json (conquistas oficiais)."""

    achievements: list[AchievementDefinition] = Field(..., min_length=16)

    @model_validator(mode="before")
    @classmethod
    def _accept_list_or_wrapper(cls, data: Any) -> Any:
        if isinstance(data, list):
            return {"achievements": data}
        return data

    @model_validator(mode="after")
    def _validate_unique_ids(self) -> "AchievementsFile":
        ids = [a.id for a in self.achievements]
        if len(set(ids)) != len(ids):
            raise ValueError("IDs de conquistas duplicados em achievements.json.")
        return self


class ConceptDefinition(BaseModel):
    """Conceito científico na taxonomia content/concepts.json."""

    id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    domain: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    katex_formula: str | None = None
    module_ids: list[str] = Field(default_factory=list)


class ConceptsFile(BaseModel):
    """Schema validado de content/concepts.json."""

    concepts: list[ConceptDefinition] = Field(..., min_length=1)

    @model_validator(mode="before")
    @classmethod
    def _accept_list_or_wrapper(cls, data: Any) -> Any:
        if isinstance(data, list):
            return {"concepts": data}
        return data

    @model_validator(mode="after")
    def _validate_unique_ids(self) -> "ConceptsFile":
        ids = [c.id for c in self.concepts]
        if len(set(ids)) != len(ids):
            raise ValueError("IDs de conceitos duplicados em concepts.json.")
        return self
