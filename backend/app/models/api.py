"""Modelos Pydantic v2 (DTOs) para requisições e respostas da API REST."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.content import (
    CodeExample,
    CompletionCriteria,
    ExerciseDefinition,
    ExerciseExample,
    SandboxProfile,
)


class DatabaseHealth(BaseModel):
    status: str
    journal_mode: str


class SandboxHealth(BaseModel):
    active_engine: str
    docker_available: bool
    bwrap_available: bool
    image: str


class ContentHealth(BaseModel):
    modules: int
    exercises: int
    projects: int


class OllamaHealth(BaseModel):
    enabled: bool
    available: bool
    model: str


class HealthResponse(BaseModel):
    status: str
    version: str
    database: DatabaseHealth
    sandbox: SandboxHealth
    content: ContentHealth
    ollama: OllamaHealth | None = None


class ProfileResponse(BaseModel):
    id: str
    name: str
    research_track: str
    created_at: str
    total_xp: int
    level: int
    level_title: str
    next_level_xp: int | None
    current_streak: int
    longest_streak: int


class ProfileUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    research_track: str | None = Field(default=None, min_length=1, max_length=200)


class ProfileCreateRequest(BaseModel):
    id: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9_-]{1,39}$")
    name: str = Field(..., min_length=1, max_length=120)
    research_track: str = Field(
        default="5G/6G & Open RAN Research", min_length=1, max_length=200
    )

    @field_validator("name", "research_track")
    @classmethod
    def _validate_non_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Campo não pode ser vazio ou conter apenas espaços.")
        return cleaned


class ProfileListItem(BaseModel):
    id: str
    name: str
    research_track: str
    created_at: str
    total_xp: int
    level: int
    level_title: str


class ProfilesListResponse(BaseModel):
    profiles: list[ProfileListItem]


class DeleteProfileResponse(BaseModel):
    deleted: bool = True
    id: str


class LevelProgressItem(BaseModel):
    level: int
    title: str
    min_xp: int
    badge: str
    reached: bool


class AchievementStatus(BaseModel):
    id: str
    title: str
    description: str
    category: str
    icon: str
    xp_bonus: int
    unlocked: bool
    unlocked_at: str | None = None


class XpLedgerEntry(BaseModel):
    id: int
    source_type: str
    source_id: str
    xp_amount: int
    created_at: str


class ConceptMasteryItem(BaseModel):
    concept: str
    name: str | None = None
    domain: str | None = None
    description: str | None = None
    katex_formula: str | None = None
    attempts: int
    failures: int
    passes: int
    accuracy: float
    mastery_rate: float | None = None
    last_attempt_at: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _sync_accuracy_input(cls, data: Any) -> Any:
        if isinstance(data, dict):
            normalized = dict(data)
            if "accuracy" not in normalized and "mastery_rate" in normalized:
                normalized["accuracy"] = normalized["mastery_rate"]
            return normalized
        return data

    @model_validator(mode="after")
    def _sync_mastery_rate(self) -> "ConceptMasteryItem":
        if self.mastery_rate is None:
            self.mastery_rate = self.accuracy
        return self


class StreakInfo(BaseModel):
    current: int
    longest: int


class GamificationOverviewResponse(BaseModel):
    total_xp: int
    current_level: LevelProgressItem
    levels: list[LevelProgressItem]
    achievements: list[AchievementStatus]
    xp_ledger: list[XpLedgerEntry]
    concept_mastery: list[ConceptMasteryItem]
    streak: StreakInfo


class SubmissionSummary(BaseModel):
    id: str
    exercise_id: str
    exercise_title: str | None = None
    module_id: str | None = None
    passed: bool
    score: float
    public_passed: int
    public_total: int
    hidden_passed: int
    hidden_total: int
    error_type: str | None = None
    execution_time_ms: float
    timed_out: bool
    sandbox_engine: str
    xp_awarded: int
    created_at: str


class TestCaseResultView(BaseModel):
    """Resultado de caso de teste sem expor test_code de testes ocultos."""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    visibility: Literal["public", "hidden"]
    passed: bool
    error: str | None = None
    hint_on_fail: str | None = None


class SubmissionDetailResponse(SubmissionSummary):
    code: str
    stdout: str
    stderr: str
    feedback: dict[str, Any] = Field(default_factory=dict)
    test_results: list[TestCaseResultView] = Field(default_factory=list)


class SubmissionsListResponse(BaseModel):
    items: list[SubmissionSummary]
    total: int
    limit: int
    offset: int


class DashboardStats(BaseModel):
    modules_unlocked: int
    modules_mastered: int
    exercises_passed: int
    exercises_total: int
    projects_passed: int
    projects_total: int
    lessons_read: int
    total_submissions: int


class RecommendedItem(BaseModel):
    exercise_id: str
    id: str | None = None
    module_id: str
    module_title: str | None = None
    order: int | None = None
    title: str
    difficulty: str
    xp: int
    status: str = "not_started"
    reason: str = ""

    @model_validator(mode="before")
    @classmethod
    def _sync_identifiers(cls, data: Any) -> Any:
        if isinstance(data, dict):
            normalized = dict(data)
            if "exercise_id" not in normalized and "id" in normalized:
                normalized["exercise_id"] = normalized["id"]
            if "id" not in normalized and "exercise_id" in normalized:
                normalized["id"] = normalized["exercise_id"]
            return normalized
        return data


class WeakConceptItem(BaseModel):
    concept: str
    name: str | None = None
    domain: str | None = None
    description: str | None = None
    katex_formula: str | None = None
    attempts: int
    failures: int
    passes: int
    accuracy: float
    mastery_rate: float | None = None
    last_attempt_at: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _sync_accuracy_input(cls, data: Any) -> Any:
        if isinstance(data, dict):
            normalized = dict(data)
            if "accuracy" not in normalized and "mastery_rate" in normalized:
                normalized["accuracy"] = normalized["mastery_rate"]
            return normalized
        return data

    @model_validator(mode="after")
    def _sync_mastery_rate(self) -> "WeakConceptItem":
        if self.mastery_rate is None:
            self.mastery_rate = self.accuracy
        return self


class DashboardResponse(BaseModel):
    profile: ProfileResponse
    stats: DashboardStats
    next_recommended: RecommendedItem | None = None
    recent_submissions: list[SubmissionSummary] = Field(default_factory=list)
    recent_achievements: list[AchievementStatus] = Field(default_factory=list)
    weak_concepts: list[WeakConceptItem] = Field(default_factory=list)


class RoadmapModuleItem(BaseModel):
    id: str
    order: int
    tier: str
    title: str
    subtitle: str
    is_unlocked: bool
    is_mastered: bool
    exercises_passed: int
    exercises_total: int
    unlock_next_min_exercises: int
    mastery_min_exercises: int
    project_passed: bool
    lessons_read_count: int
    lessons_total: int
    xp_earned: int
    xp_possible: int


class RoadmapResponse(BaseModel):
    modules: list[RoadmapModuleItem]


class ModuleSummary(BaseModel):
    id: str
    order: int
    tier: str
    title: str
    subtitle: str
    description: str
    is_unlocked: bool
    is_mastered: bool
    exercises_passed: int
    exercises_total: int
    project_passed: bool
    lessons_read_count: int
    lessons_total: int
    xp_earned: int
    xp_possible: int


class LessonView(BaseModel):
    id: str
    order: int
    title: str
    summary: str
    concepts: list[str]
    content_markdown: str
    code_examples: list[CodeExample]
    read: bool


class ModuleExerciseSummary(BaseModel):
    id: str
    order: int
    unit: str | None = None
    unit_order: int | None = None
    title: str
    difficulty: str
    xp: int
    status: str
    attempts_count: int
    failed_attempts_count: int
    best_score: float


class ModuleDetailResponse(BaseModel):
    id: str
    order: int
    tier: str
    title: str
    subtitle: str
    description: str
    learning_objectives: list[str]
    prerequisites: list[str]
    completion_criteria: CompletionCriteria
    sandbox_profile: SandboxProfile
    is_unlocked: bool
    is_mastered: bool
    exercises_passed: int
    exercises_total: int
    unlock_requirement_min: int | None = None
    unlock_requirement_total: int | None = None
    unlock_requirement_module_title: str | None = None
    unlock_requirement_module_order: int | None = None
    lessons: list[LessonView]
    exercises: list[ModuleExerciseSummary]
    project: ModuleExerciseSummary


class LessonReadResponse(BaseModel):
    module_id: str
    lesson_id: str
    read: bool = True
    xp_awarded: Literal[0] = 0


class PublicTestCaseView(BaseModel):
    """Projeção pública de caso de teste (nunca inclui testes ocultos)."""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    test_code: str
    hint_on_fail: str


class HintView(BaseModel):
    level: int
    text: str


class ExerciseDetailResponse(BaseModel):
    """Payload público de exercício/projeto sem reference_solution e sem hidden_tests."""

    model_config = ConfigDict(extra="forbid")

    id: str
    module_id: str
    order: int
    unit: str | None = None
    unit_order: int | None = None
    title: str
    learning_objective: str | None = None
    statement: str
    context: str
    difficulty: str
    xp: int
    concepts: list[str]
    requirements: list[str]
    starter_code: str
    examples: list[ExerciseExample]
    public_tests: list[PublicTestCaseView]
    hidden_tests_count: int
    evaluation_criteria: list[str]
    unlocked_hints: list[HintView]
    total_hints: int
    status: str
    attempts_count: int
    failed_attempts_count: int
    hints_unlocked: int
    best_score: float
    last_code: str | None = None
    solution_available: bool
    execution_mode: Literal["module", "script"] = "module"

    @classmethod
    def from_definition(
        cls,
        item: ExerciseDefinition,
        progress: dict[str, Any] | None = None,
    ) -> "ExerciseDetailResponse":
        """Constrói projeção pública segura sem reference_solution nem hidden_tests."""
        status = str(progress["status"]) if progress else "not_started"
        attempts_count = int(progress["attempts_count"]) if progress else 0
        failed_attempts_count = int(progress["failed_attempts_count"]) if progress else 0
        hints_unlocked = int(progress["hints_unlocked"]) if progress else 0
        best_score = float(progress["best_score"]) if progress else 0.0
        last_code = progress["last_code"] if progress else None
        solution_available = status == "passed" or failed_attempts_count >= 3

        unlocked_hints = [
            HintView(level=h.level, text=h.text)
            for h in item.hints
            if h.level <= hints_unlocked
        ]
        public_tests = [
            PublicTestCaseView(
                id=t.id,
                name=t.name,
                test_code=t.test_code,
                hint_on_fail=t.hint_on_fail,
            )
            for t in item.public_tests
        ]

        return cls(
            id=item.id,
            module_id=item.module_id,
            order=item.order,
            unit=item.unit,
            unit_order=item.unit_order,
            title=item.title,
            learning_objective=item.learning_objective,
            statement=item.statement,
            context=item.context,
            difficulty=item.difficulty,
            xp=item.xp,
            concepts=list(item.concepts),
            requirements=list(item.requirements),
            starter_code=item.starter_code,
            examples=list(item.examples),
            public_tests=public_tests,
            hidden_tests_count=len(item.hidden_tests),
            evaluation_criteria=list(item.evaluation_criteria),
            unlocked_hints=unlocked_hints,
            total_hints=len(item.hints),
            status=status,
            attempts_count=attempts_count,
            failed_attempts_count=failed_attempts_count,
            hints_unlocked=hints_unlocked,
            best_score=best_score,
            last_code=last_code,
            solution_available=solution_available,
            execution_mode=item.execution_mode,
        )


class DraftSaveRequest(BaseModel):
    code: str = Field(..., max_length=200_000)


class DraftSaveResponse(BaseModel):
    exercise_id: str
    status: str
    last_code: str
    updated_at: str


class CodeSubmissionRequest(BaseModel):
    code: str = Field(..., min_length=1, max_length=200_000)


class RunResponse(BaseModel):
    passed: bool
    score: float
    public_passed: int
    public_total: int
    stdout: str
    stderr: str
    error_type: str | None = None
    execution_time_ms: float
    timed_out: bool
    sandbox_engine: str
    test_results: list[TestCaseResultView]


class SubmissionResponse(BaseModel):
    id: str
    exercise_id: str
    passed: bool
    score: float
    public_passed: int
    public_total: int
    hidden_passed: int
    hidden_total: int
    stdout: str
    stderr: str
    error_type: str | None = None
    execution_time_ms: float
    timed_out: bool
    sandbox_engine: str
    test_results: list[TestCaseResultView]
    feedback: dict[str, Any] = Field(default_factory=dict)
    xp_awarded: int = 0
    total_xp: int = 0
    level: int = 1
    level_title: str = ""
    newly_unlocked_achievements: list[AchievementStatus] = Field(default_factory=list)
    newly_unlocked_modules: list[str] = Field(default_factory=list)
    newly_unlocked_module_id: str | None = None
    status: str
    attempts_count: int
    failed_attempts_count: int
    solution_available: bool
    created_at: str

    @model_validator(mode="after")
    def _sync_unlocked_module_id(self) -> "SubmissionResponse":
        if self.newly_unlocked_module_id is None and self.newly_unlocked_modules:
            self.newly_unlocked_module_id = self.newly_unlocked_modules[0]
        return self


class HintUnlockResponse(BaseModel):
    hints_unlocked: int
    hints: list[HintView]


class SolutionResponse(BaseModel):
    exercise_id: str
    reference_solution: str
    solution_explanation: str


class TutorRequest(BaseModel):
    code: str = Field(default="", max_length=200_000)
    question: str = Field(default="", max_length=4_000)
    error_type: str | None = Field(default=None, max_length=120)
    stderr: str = Field(default="", max_length=20_000)


class TutorResponse(BaseModel):
    exercise_id: str
    source: Literal["ollama", "deterministic"]
    model: str
    socratic_questions: list[str]
    conceptual_explanation: str
    next_step: str
    related_concepts: list[dict[str, Any]] = Field(default_factory=list)
    fallback_reason: str | None = None
    error_category: Literal["syntax", "logic", "runtime"] | None = None
    error_category_label: str | None = None
    beginner_mode: bool = False
    mini_example: dict[str, Any] | None = None
    reinforcement_exercises: list[dict[str, Any]] = Field(default_factory=list)
    hold_advancement: bool = False


class JsonBackupPayload(BaseModel):
    schema_version: str = "1.0"
    exported_at: str
    checksum_sha256: str = Field(..., min_length=64, max_length=64)
    tables: dict[str, list[dict[str, Any]]]


class SnapshotCreateRequest(BaseModel):
    notes: str = Field(default="", max_length=500)


class SnapshotInfo(BaseModel):
    id: str
    filename: str
    checksum_sha256: str
    size_bytes: int
    notes: str
    created_at: str
    exists_on_disk: bool


class SnapshotsListResponse(BaseModel):
    snapshots: list[SnapshotInfo]


class RestoreSummaryResponse(BaseModel):
    restored: bool
    source: Literal["json", "upload_db", "snapshot"]
    safety_snapshot_id: str
    checksum_sha256: str
    table_counts: dict[str, int]
    message: str
