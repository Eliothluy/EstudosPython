"""Motor de gamificação, progressão curricular, conquistas e métricas reais."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import sqlite3
from typing import Any

from app.config import settings
from app.db.repositories import (
    count_submissions,
    get_exercise_progress_map,
    get_profile,
    get_total_xp,
    insert_xp_idempotent,
    list_concept_mastery,
    list_lesson_reads,
    list_submissions,
    list_user_achievements,
    list_xp_ledger,
    unlock_achievement_idempotent,
)
from app.models.api import (
    AchievementStatus,
    ConceptMasteryItem,
    DashboardResponse,
    DashboardStats,
    GamificationOverviewResponse,
    LevelProgressItem,
    ProfileResponse,
    RecommendedItem,
    RoadmapModuleItem,
    RoadmapResponse,
    StreakInfo,
    SubmissionSummary,
    WeakConceptItem,
    XpLedgerEntry,
)
from app.models.content import (
    AchievementDefinition,
    ExerciseDefinition,
    LevelDefinition,
    ModuleBundle,
)
from app.services.content_loader import ContentLoader


@dataclass(frozen=True)
class LevelProgressResult:
    """Resultado estruturado do cálculo de nível atual e progresso nos 12 níveis."""

    current_level: int
    level_title: str
    next_level_xp: int | None
    current_level_item: LevelProgressItem
    levels: list[LevelProgressItem]

    _FIELDS = (
        "current_level",
        "level_title",
        "next_level_xp",
        "current_level_item",
        "levels",
    )

    def keys(self) -> tuple[str, ...]:
        return self._FIELDS

    def values(self) -> tuple[Any, ...]:
        return tuple(getattr(self, field) for field in self._FIELDS)

    def items(self) -> list[tuple[str, Any]]:
        return [(field, getattr(self, field)) for field in self._FIELDS]

    def get(self, key: str, default: Any = None) -> Any:
        if key in self._FIELDS:
            return getattr(self, key)
        return default

    def __contains__(self, key: object) -> bool:
        return isinstance(key, str) and key in self._FIELDS

    def __getitem__(self, key: str) -> Any:
        if key in self._FIELDS:
            return getattr(self, key)
        raise KeyError(key)

    def __iter__(self) -> Iterator[str]:
        return iter(self._FIELDS)


def compute_level_progress(
    total_xp: int,
    levels: list[LevelDefinition],
) -> LevelProgressResult:
    """Calcula nível atual (1..12), título, próximo patamar de XP e lista de níveis."""
    xp = max(0, int(total_xp))
    sorted_levels = sorted(levels, key=lambda lv: lv.level)

    if not sorted_levels:
        fallback_item = LevelProgressItem(
            level=1,
            title="Iniciante Científico",
            min_xp=0,
            badge="SCI-I",
            reached=True,
        )
        return LevelProgressResult(
            current_level=1,
            level_title=fallback_item.title,
            next_level_xp=None,
            current_level_item=fallback_item,
            levels=[fallback_item],
        )

    progress_items: list[LevelProgressItem] = []
    current_idx = 0

    for idx, lv in enumerate(sorted_levels):
        reached = xp >= lv.min_xp
        if reached:
            current_idx = idx
        progress_items.append(
            LevelProgressItem(
                level=lv.level,
                title=lv.title,
                min_xp=lv.min_xp,
                badge=lv.badge,
                reached=reached,
            )
        )

    current_item = progress_items[current_idx]
    next_level_xp = (
        sorted_levels[current_idx + 1].min_xp
        if current_idx + 1 < len(sorted_levels)
        else None
    )

    return LevelProgressResult(
        current_level=current_item.level,
        level_title=current_item.title,
        next_level_xp=next_level_xp,
        current_level_item=current_item,
        levels=progress_items,
    )


def compute_streak(
    conn: sqlite3.Connection,
    user_id: str = settings.default_user_id,
    *,
    today: date | None = None,
) -> tuple[int, int]:
    """Calcula (current_streak, longest_streak) a partir de dias UTC com passed = 1."""
    rows = conn.execute(
        """
        SELECT DISTINCT DATE(created_at) AS utc_day
        FROM submissions
        WHERE user_id = ? AND passed = 1 AND created_at IS NOT NULL
        ORDER BY utc_day ASC
        """,
        (user_id,),
    ).fetchall()

    days: list[date] = []
    for row in rows:
        raw_day = row["utc_day"]
        if not raw_day:
            continue
        try:
            days.append(date.fromisoformat(str(raw_day)))
        except ValueError:
            continue

    if not days:
        return (0, 0)

    longest = 1
    running = 1
    for prev_day, cur_day in zip(days, days[1:]):
        if cur_day == prev_day + timedelta(days=1):
            running += 1
            if running > longest:
                longest = running
        else:
            running = 1

    ref_today = today if today is not None else datetime.now(timezone.utc).date()
    latest_day = days[-1]
    if latest_day < ref_today - timedelta(days=1):
        current = 0
    else:
        current = 1
        for idx in range(len(days) - 1, 0, -1):
            if days[idx] == days[idx - 1] + timedelta(days=1):
                current += 1
            else:
                break

    return (current, longest)


def _compute_states_from_maps(
    bundles: list[ModuleBundle],
    progress_map: dict[str, dict[str, Any]],
    read_pairs: set[tuple[str, str]],
) -> dict[str, dict[str, Any]]:
    """Calcula estados por módulo a partir de mapas já carregados em memória."""
    ordered_bundles = sorted(bundles, key=lambda b: b.order)
    bundles_by_order: dict[int, ModuleBundle] = {b.order: b for b in ordered_bundles}
    min_order = ordered_bundles[0].order if ordered_bundles else 0
    has_legacy_post_m0_progress = any(
        progress_map.get(item.id, {}).get("status") == "passed"
        for b in ordered_bundles
        if b.order >= 1
        for item in b.all_items
    )
    states: dict[str, dict[str, Any]] = {}

    for bundle in ordered_bundles:
        exercises_passed = sum(
            1
            for ex in bundle.exercises
            if progress_map.get(ex.id, {}).get("status") == "passed"
        )
        project_passed = progress_map.get(bundle.project.id, {}).get("status") == "passed"

        if bundle.order == min_order:
            is_unlocked = True
        elif bundle.order == 1 and min_order == 0 and has_legacy_post_m0_progress:
            # Preserva desbloqueio retroativo de estudantes que já possuem avanço em M1..M8.
            is_unlocked = True
        else:
            prev_bundle = bundles_by_order.get(bundle.order - 1)
            if prev_bundle is None:
                is_unlocked = False
            else:
                prev_state = states[prev_bundle.id]
                min_unlock = prev_bundle.module.completion_criteria.unlock_next_min_exercises
                is_unlocked = prev_state["exercises_passed"] >= min_unlock

        criteria = bundle.module.completion_criteria
        is_mastered = exercises_passed >= criteria.mastery_min_exercises and (
            not criteria.require_project_for_mastery or project_passed
        )

        # Leitura de lições (lesson_reads) é meramente informativa: 0 XP e não desbloqueia módulo.
        lessons_read_count = sum(
            1 for lesson in bundle.module.lessons if (bundle.id, lesson.id) in read_pairs
        )

        xp_earned = sum(
            item.xp
            for item in bundle.all_items
            if progress_map.get(item.id, {}).get("status") == "passed"
        )

        states[bundle.id] = {
            "order": bundle.order,
            "is_unlocked": is_unlocked,
            "is_mastered": is_mastered,
            "exercises_passed": exercises_passed,
            "exercises_total": len(bundle.exercises),
            "unlock_next_min_exercises": criteria.unlock_next_min_exercises,
            "mastery_min_exercises": criteria.mastery_min_exercises,
            "project_passed": project_passed,
            "lessons_read_count": lessons_read_count,
            "lessons_total": len(bundle.module.lessons),
            "xp_earned": xp_earned,
            "xp_possible": bundle.total_xp,
            "progress_map": progress_map,
            "read_pairs": read_pairs,
        }

    return states


def compute_module_states(
    conn: sqlite3.Connection,
    loader: ContentLoader,
    user_id: str = settings.default_user_id,
) -> dict[str, dict[str, Any]]:
    """Calcula desbloqueio (>=7/10 no módulo anterior), maestria e métricas por módulo."""
    bundles = loader.list_modules()
    progress_map = get_exercise_progress_map(conn, user_id=user_id)
    read_pairs = {
        (r["module_id"], r["lesson_id"]) for r in list_lesson_reads(conn, user_id=user_id)
    }
    return _compute_states_from_maps(bundles, progress_map, read_pairs)


def is_exercise_unlocked(
    conn: sqlite3.Connection,
    loader: ContentLoader,
    exercise_id: str,
    user_id: str = settings.default_user_id,
) -> tuple[bool, str | None]:
    """Retorna (True, None) se o módulo do exercício estiver desbloqueado; senão (False, module_id)."""
    bundle = loader.get_module_for_exercise(exercise_id)
    if bundle is None:
        return (False, None)

    states = compute_module_states(conn, loader, user_id=user_id)
    mod_state = states.get(bundle.id)
    if mod_state is not None and bool(mod_state["is_unlocked"]):
        return (True, None)
    return (False, bundle.id)


def _load_submission_pass_histories(
    conn: sqlite3.Connection,
    user_id: str,
) -> dict[str, list[int]]:
    """Agrupa sequência cronológica de passed (0/1) por exercício para o usuário."""
    rows = conn.execute(
        """
        SELECT exercise_id, passed
        FROM submissions
        WHERE user_id = ?
        ORDER BY created_at ASC, rowid ASC
        """,
        (user_id,),
    ).fetchall()
    histories: dict[str, list[int]] = {}
    for row in rows:
        ex_id = str(row["exercise_id"])
        histories.setdefault(ex_id, []).append(int(row["passed"]))
    return histories


def _failures_before_first_pass(
    ex_id: str,
    prog: dict[str, Any],
    histories: dict[str, list[int]],
) -> int:
    """Conta falhas ocorridas antes da primeira aprovação (usa exercise_progress como fallback)."""
    seq = histories.get(ex_id)
    if seq:
        failures = 0
        for passed_flag in seq:
            if passed_flag == 1:
                return failures
            failures += 1
        return failures
    return int(prog.get("failed_attempts_count", 0))


def _was_passed_on_first_try(
    ex_id: str,
    prog: dict[str, Any],
    histories: dict[str, list[int]],
) -> bool:
    """Verifica se o exercício foi aprovado já na primeira submissão registrada."""
    seq = histories.get(ex_id)
    if seq:
        return seq[0] == 1
    return (
        int(prog.get("attempts_count", 0)) >= 1
        and int(prog.get("failed_attempts_count", 0)) == 0
    )


def _is_regular_exercise_id(ex_id: str, loader: ContentLoader) -> bool:
    item = loader.get_exercise(ex_id)
    if item is not None:
        return item.difficulty != "project"
    return not ex_id.endswith("-proj")


def _is_project_id(ex_id: str, loader: ContentLoader) -> bool:
    item = loader.get_exercise(ex_id)
    if item is not None:
        return item.difficulty == "project"
    return ex_id.endswith("-proj")


def _is_achievement_criteria_met(
    ach: AchievementDefinition,
    *,
    bundles: list[ModuleBundle],
    module_states: dict[str, dict[str, Any]],
    progress_map: dict[str, dict[str, Any]],
    histories: dict[str, list[int]],
    passed_regular_ids: list[str],
    passed_project_ids: list[str],
    difficulty_passed_counts: dict[str, int],
) -> bool:
    """Avalia se o critério real de uma conquista foi atingido no estado atual do banco."""
    criteria = ach.criteria
    ctype = str(criteria.get("type", ""))

    if ctype in ("exercises_passed_count", "exercises_total", "first_pass"):
        min_count = int(criteria.get("min_count", 1))
        return len(passed_regular_ids) >= min_count

    if ctype in ("exercises_passed_no_hints", "no_hints_count"):
        min_count = int(criteria.get("min_count", 5))
        no_hints_count = sum(
            1
            for ex_id in passed_regular_ids
            if int(progress_map[ex_id].get("hints_unlocked", 0)) == 0
        )
        return no_hints_count >= min_count

    if ctype in ("exercises_passed_first_try", "first_try_count"):
        min_count = int(criteria.get("min_count", 5))
        first_try_count = sum(
            1
            for ex_id in passed_regular_ids
            if _was_passed_on_first_try(ex_id, progress_map[ex_id], histories)
        )
        return first_try_count >= min_count

    if ctype in ("passed_after_failures", "resilient_pass"):
        min_failed = int(criteria.get("min_failed_attempts", 3))
        min_count = int(criteria.get("min_count", 1))
        resilient_count = sum(
            1
            for ex_id in passed_regular_ids
            if _failures_before_first_pass(ex_id, progress_map[ex_id], histories)
            >= min_failed
        )
        return resilient_count >= min_count

    if ctype in ("module_exercises_passed", "module_exercises"):
        module_id = str(criteria.get("module_id", ""))
        st = module_states.get(module_id)
        if st is None:
            return False
        min_exercises = int(criteria.get("min_exercises", 10))
        return int(st["exercises_passed"]) >= min_exercises

    if ctype in ("module_mastery", "module_mastered"):
        module_id = str(criteria.get("module_id", ""))
        st = module_states.get(module_id)
        if st is None:
            return False
        min_exercises = int(criteria.get("min_exercises", 8))
        require_project = bool(criteria.get("require_project", True))
        project_id = criteria.get("project_id")
        if project_id:
            project_ok = progress_map.get(str(project_id), {}).get("status") == "passed"
        else:
            project_ok = bool(st["project_passed"])
        return int(st["exercises_passed"]) >= min_exercises and (
            not require_project or project_ok
        )

    if ctype in ("projects_passed_count", "projects_count"):
        min_count = int(criteria.get("min_count", 3))
        return len(passed_project_ids) >= min_count

    if ctype in ("difficulty_passed_count", "advanced_count"):
        target_diff = str(criteria.get("difficulty", "advanced"))
        min_count = int(criteria.get("min_count", 8))
        return difficulty_passed_counts.get(target_diff, 0) >= min_count

    if ctype in ("all_curriculum_completed", "all_completed"):
        min_exercises = int(criteria.get("min_exercises", 80))
        min_projects = int(criteria.get("min_projects", 8))
        if bundles:
            required_exercises = max(
                min_exercises, sum(len(bundle.exercises) for bundle in bundles)
            )
            required_projects = max(min_projects, len(bundles))
        else:
            required_exercises = min_exercises
            required_projects = min_projects
        return (
            len(passed_regular_ids) >= required_exercises
            and len(passed_project_ids) >= required_projects
        )

    return False


def evaluate_achievements(
    conn: sqlite3.Connection,
    loader: ContentLoader,
    user_id: str = settings.default_user_id,
) -> tuple[list[AchievementStatus], int]:
    """Avalia todas as 16 conquistas, persiste as recém-desbloqueadas e retorna (lista, bonus_xp)."""
    achievements = loader.get_achievements()
    if not achievements:
        return ([], 0)

    bundles = loader.list_modules()
    progress_map = get_exercise_progress_map(conn, user_id=user_id)
    read_pairs = {
        (r["module_id"], r["lesson_id"]) for r in list_lesson_reads(conn, user_id=user_id)
    }
    module_states = _compute_states_from_maps(bundles, progress_map, read_pairs)
    histories = _load_submission_pass_histories(conn, user_id=user_id)

    passed_ids = [
        ex_id for ex_id, prog in progress_map.items() if prog.get("status") == "passed"
    ]
    passed_regular_ids = [
        ex_id for ex_id in passed_ids if _is_regular_exercise_id(ex_id, loader)
    ]
    passed_project_ids = [
        ex_id for ex_id in passed_ids if _is_project_id(ex_id, loader)
    ]

    difficulty_passed_counts: dict[str, int] = {}
    for item in loader.get_all_exercises(include_projects=True):
        if progress_map.get(item.id, {}).get("status") == "passed":
            difficulty_passed_counts[item.difficulty] = (
                difficulty_passed_counts.get(item.difficulty, 0) + 1
            )

    newly_unlocked_defs: list[AchievementDefinition] = []
    bonus_xp_awarded = 0

    for ach in achievements:
        if not _is_achievement_criteria_met(
            ach,
            bundles=bundles,
            module_states=module_states,
            progress_map=progress_map,
            histories=histories,
            passed_regular_ids=passed_regular_ids,
            passed_project_ids=passed_project_ids,
            difficulty_passed_counts=difficulty_passed_counts,
        ):
            continue

        newly_unlocked = unlock_achievement_idempotent(conn, ach.id, user_id=user_id)
        if newly_unlocked:
            if ach.xp_bonus > 0:
                bonus_xp_awarded += insert_xp_idempotent(
                    conn,
                    source_type="achievement",
                    source_id=ach.id,
                    xp_amount=ach.xp_bonus,
                    user_id=user_id,
                )
            newly_unlocked_defs.append(ach)

    if not newly_unlocked_defs:
        return ([], 0)

    unlocked_map = {
        row["achievement_id"]: row["unlocked_at"]
        for row in list_user_achievements(conn, user_id=user_id)
    }
    newly_unlocked_statuses = [
        AchievementStatus(
            id=ach.id,
            title=ach.title,
            description=ach.description,
            category=ach.category,
            icon=ach.icon,
            xp_bonus=ach.xp_bonus,
            unlocked=True,
            unlocked_at=unlocked_map.get(ach.id),
        )
        for ach in newly_unlocked_defs
    ]
    return (newly_unlocked_statuses, bonus_xp_awarded)


def list_achievements_status(
    conn: sqlite3.Connection,
    loader: ContentLoader,
    user_id: str = settings.default_user_id,
) -> list[AchievementStatus]:
    """Lista todas as 16 conquistas com estado real de desbloqueio (somente leitura)."""
    unlocked_map = {
        row["achievement_id"]: row["unlocked_at"]
        for row in list_user_achievements(conn, user_id=user_id)
    }
    return [
        AchievementStatus(
            id=ach.id,
            title=ach.title,
            description=ach.description,
            category=ach.category,
            icon=ach.icon,
            xp_bonus=ach.xp_bonus,
            unlocked=ach.id in unlocked_map,
            unlocked_at=unlocked_map.get(ach.id),
        )
        for ach in loader.get_achievements()
    ]


def _detect_newly_unlocked_modules(
    loader: ContentLoader,
    after_states: dict[str, dict[str, Any]],
    item: ExerciseDefinition,
    is_first_pass: bool,
) -> list[str]:
    """Compara módulos desbloqueados antes vs depois da aprovação do exercício."""
    if not is_first_pass or item.difficulty == "project":
        return []

    bundles = sorted(loader.list_modules(), key=lambda b: b.order)
    if not bundles:
        return []

    owner_bundle = loader.get_module_for_exercise(item.id)
    if owner_bundle is None or owner_bundle.id not in after_states:
        return []

    progress_map = after_states[owner_bundle.id]["progress_map"]
    if progress_map.get(item.id, {}).get("status") != "passed":
        return []

    bundles_by_order = {b.order: b for b in bundles}
    min_order = bundles[0].order
    had_legacy_post_m0_before = any(
        item2.id != item.id and progress_map.get(item2.id, {}).get("status") == "passed"
        for b in bundles
        if b.order >= 1
        for item2 in b.all_items
    )
    before_unlocked: set[str] = set()

    for bundle in bundles:
        if bundle.order == min_order:
            before_unlocked.add(bundle.id)
            continue
        if bundle.order == 1 and min_order == 0 and had_legacy_post_m0_before:
            before_unlocked.add(bundle.id)
            continue
        prev_bundle = bundles_by_order.get(bundle.order - 1)
        if prev_bundle is None:
            continue
        prev_passed = int(after_states[prev_bundle.id]["exercises_passed"])
        if prev_bundle.id == owner_bundle.id:
            prev_passed = max(0, prev_passed - 1)
        min_unlock = prev_bundle.module.completion_criteria.unlock_next_min_exercises
        if prev_passed >= min_unlock:
            before_unlocked.add(bundle.id)

    return [
        bundle.id
        for bundle in bundles
        if after_states[bundle.id]["is_unlocked"] and bundle.id not in before_unlocked
    ]


def process_submission_gamification(
    conn: sqlite3.Connection,
    loader: ContentLoader,
    item: ExerciseDefinition,
    passed: bool,
    is_first_pass: bool,
    user_id: str = settings.default_user_id,
) -> dict[str, Any]:
    """Processa XP idempotente, conquistas, nível e desbloqueio de módulos após submissão."""
    if not passed:
        total_xp = get_total_xp(conn, user_id=user_id)
        level_prog = compute_level_progress(total_xp, loader.get_levels())
        return {
            "xp_awarded": 0,
            "bonus_xp_awarded": 0,
            "total_xp": total_xp,
            "level": level_prog.current_level,
            "level_title": level_prog.level_title,
            "newly_unlocked_achievements": [],
            "newly_unlocked_modules": [],
        }

    source_type = "project" if item.difficulty == "project" else "exercise"
    xp_awarded = insert_xp_idempotent(
        conn,
        source_type=source_type,
        source_id=item.id,
        xp_amount=item.xp,
        user_id=user_id,
    )

    newly_unlocked_achievements, bonus_xp_awarded = evaluate_achievements(
        conn, loader, user_id=user_id
    )

    after_states = compute_module_states(conn, loader, user_id=user_id)
    newly_unlocked_modules = _detect_newly_unlocked_modules(
        loader,
        after_states,
        item,
        is_first_pass=is_first_pass,
    )

    total_xp = get_total_xp(conn, user_id=user_id)
    level_prog = compute_level_progress(total_xp, loader.get_levels())

    return {
        "xp_awarded": xp_awarded,
        "bonus_xp_awarded": bonus_xp_awarded,
        "total_xp": total_xp,
        "level": level_prog.current_level,
        "level_title": level_prog.level_title,
        "newly_unlocked_achievements": newly_unlocked_achievements,
        "newly_unlocked_modules": newly_unlocked_modules,
    }


def _build_weak_concepts(
    conn: sqlite3.Connection,
    loader: ContentLoader,
    user_id: str,
) -> list[WeakConceptItem]:
    """Retorna conceitos com falhas ordenados da menor precisão/maior taxa de erro."""
    rows = list_concept_mastery(conn, user_id=user_id)
    weak: list[WeakConceptItem] = []

    for row in rows:
        attempts = int(row["attempts"])
        failures = int(row["failures"])
        passes = int(row["passes"])
        if attempts <= 0 or failures <= 0:
            continue
        accuracy = round(passes / attempts, 4)
        concept_def = loader.get_concept(row["concept"])
        weak.append(
            WeakConceptItem(
                concept=row["concept"],
                name=concept_def.name if concept_def is not None else None,
                attempts=attempts,
                failures=failures,
                passes=passes,
                accuracy=accuracy,
            )
        )

    weak.sort(
        key=lambda wc: (
            wc.accuracy,
            -(wc.failures / wc.attempts),
            -wc.failures,
            -wc.attempts,
            wc.concept,
        )
    )
    return weak


def _pick_next_recommended(
    loader: ContentLoader,
    states: dict[str, dict[str, Any]],
    progress_map: dict[str, dict[str, Any]],
    weak_concepts: list[WeakConceptItem],
) -> RecommendedItem | None:
    """Seleciona próximo exercício no módulo desbloqueado mais avançado ou com reforço conceitual."""
    bundles = sorted(loader.list_modules(), key=lambda b: b.order)
    unlocked_bundles = [b for b in bundles if states.get(b.id, {}).get("is_unlocked")]
    if not unlocked_bundles:
        return None

    weak_rank: dict[str, tuple[int, WeakConceptItem]] = {
        wc.concept: (idx, wc) for idx, wc in enumerate(weak_concepts)
    }

    def _best_weak_match(item: ExerciseDefinition) -> tuple[int, WeakConceptItem] | None:
        matches = [weak_rank[c] for c in item.concepts if c in weak_rank]
        if not matches:
            return None
        return min(matches, key=lambda pair: pair[0])

    # 1. Localiza o módulo desbloqueado mais avançado que ainda possua itens não aprovados
    target_bundle: ModuleBundle | None = None
    for bundle in reversed(unlocked_bundles):
        has_unpassed = any(
            progress_map.get(item.id, {}).get("status") != "passed"
            for item in bundle.all_items
        )
        if has_unpassed:
            target_bundle = bundle
            break

    if target_bundle is None:
        return None

    unpassed_exercises = [
        ex
        for ex in target_bundle.exercises
        if progress_map.get(ex.id, {}).get("status") != "passed"
    ]

    # 1b. Não avança automaticamente quando há dificuldade recorrente (>= 2 falhas)
    struggling_exercises = [
        ex
        for ex in unpassed_exercises
        if int(progress_map.get(ex.id, {}).get("failed_attempts_count", 0)) >= 2
    ]
    if struggling_exercises:
        focus_ex = struggling_exercises[0]
        focus_concepts = set(focus_ex.concepts)
        earlier_reinforcement = [
            ex
            for ex in unpassed_exercises
            if ex.order < focus_ex.order and any(c in focus_concepts for c in ex.concepts)
        ]
        chosen_ex = earlier_reinforcement[0] if earlier_reinforcement else focus_ex
        concept_label = chosen_ex.concepts[0]
        if weak_rank:
            match = _best_weak_match(chosen_ex)
            if match is not None and match[1].name:
                concept_label = match[1].name
        failures_cnt = int(
            progress_map.get(focus_ex.id, {}).get("failed_attempts_count", 0)
        )
        return RecommendedItem(
            exercise_id=chosen_ex.id,
            module_id=target_bundle.id,
            module_title=target_bundle.module.title,
            order=chosen_ex.order,
            title=chosen_ex.title,
            difficulty=chosen_ex.difficulty,
            xp=chosen_ex.xp,
            status=str(
                progress_map.get(chosen_ex.id, {}).get("status", "not_started")
            ),
            reason=(
                f"Reforço recomendado antes de avançar: '{focus_ex.title}' registrou "
                f"{failures_cnt} tentativa(s) falha(s) em {concept_label}."
            ),
        )

    # 2. Prioriza reforço conceitual dentro do módulo desbloqueado mais avançado
    if unpassed_exercises and weak_rank:
        weak_candidates: list[tuple[int, int, ExerciseDefinition, WeakConceptItem]] = []
        for ex in unpassed_exercises:
            match = _best_weak_match(ex)
            if match is not None:
                rank_idx, wc = match
                weak_candidates.append((rank_idx, ex.order, ex, wc))
        if weak_candidates:
            weak_candidates.sort(key=lambda entry: (entry[0], entry[1]))
            _, _, chosen_ex, chosen_wc = weak_candidates[0]
            concept_label = chosen_wc.name or chosen_wc.concept
            return RecommendedItem(
                exercise_id=chosen_ex.id,
                module_id=target_bundle.id,
                module_title=target_bundle.module.title,
                order=chosen_ex.order,
                title=chosen_ex.title,
                difficulty=chosen_ex.difficulty,
                xp=chosen_ex.xp,
                status=str(
                    progress_map.get(chosen_ex.id, {}).get("status", "not_started")
                ),
                reason=(
                    f"Reforço conceitual em {concept_label} "
                    f"({round(chosen_wc.accuracy * 100)}% de acerto) "
                    f"no módulo {target_bundle.module.title}."
                ),
            )

    # 3. Se houver conceito severamente fraco (< 50% de acerto) em exercício já iniciado
    #    ou pendente de outro módulo desbloqueado, prioriza reforço pedagógico direcionado
    if weak_rank:
        cross_candidates: list[
            tuple[int, int, int, int, ModuleBundle, ExerciseDefinition, WeakConceptItem]
        ] = []
        for bundle in unlocked_bundles:
            for ex in bundle.exercises:
                prog = progress_map.get(ex.id, {})
                if prog.get("status") == "passed":
                    continue
                match = _best_weak_match(ex)
                if match is None:
                    continue
                rank_idx, wc = match
                if wc.accuracy < 0.5 or int(prog.get("failed_attempts_count", 0)) > 0:
                    in_progress_priority = 0 if prog.get("status") == "in_progress" else 1
                    cross_candidates.append(
                        (
                            in_progress_priority,
                            rank_idx,
                            -bundle.order,
                            ex.order,
                            bundle,
                            ex,
                            wc,
                        )
                    )
        if cross_candidates:
            cross_candidates.sort(key=lambda entry: entry[:4])
            _, _, _, _, chosen_bundle, chosen_ex, chosen_wc = cross_candidates[0]
            concept_label = chosen_wc.name or chosen_wc.concept
            return RecommendedItem(
                exercise_id=chosen_ex.id,
                module_id=chosen_bundle.id,
                module_title=chosen_bundle.module.title,
                order=chosen_ex.order,
                title=chosen_ex.title,
                difficulty=chosen_ex.difficulty,
                xp=chosen_ex.xp,
                status=str(
                    progress_map.get(chosen_ex.id, {}).get("status", "not_started")
                ),
                reason=(
                    f"Reforço pedagógico em {concept_label} "
                    f"({chosen_wc.failures} falha(s) registradas) "
                    f"no módulo {chosen_bundle.module.title}."
                ),
            )

    # 4. Próximo exercício regular pendente do módulo desbloqueado mais avançado
    if unpassed_exercises:
        next_ex = unpassed_exercises[0]
        return RecommendedItem(
            exercise_id=next_ex.id,
            module_id=target_bundle.id,
            module_title=target_bundle.module.title,
            order=next_ex.order,
            title=next_ex.title,
            difficulty=next_ex.difficulty,
            xp=next_ex.xp,
            status=str(
                progress_map.get(next_ex.id, {}).get("status", "not_started")
            ),
            reason=f"Próximo exercício recomendado do módulo {target_bundle.module.title}.",
        )

    # 5. Todos os exercícios regulares foram aprovados: recomenda o projeto final
    project = target_bundle.project
    return RecommendedItem(
        exercise_id=project.id,
        module_id=target_bundle.id,
        module_title=target_bundle.module.title,
        order=project.order,
        title=project.title,
        difficulty=project.difficulty,
        xp=project.xp,
        status=str(progress_map.get(project.id, {}).get("status", "not_started")),
        reason=(
            f"Conclua o projeto prático final para conquistar maestria em "
            f"{target_bundle.module.title}."
        ),
    )


def build_profile_response(
    conn: sqlite3.Connection,
    loader: ContentLoader,
    user_id: str = settings.default_user_id,
) -> ProfileResponse:
    """Constrói ProfileResponse com XP real do ledger, nível e streak UTC."""
    profile = get_profile(conn, user_id=user_id)
    if profile is None:
        raise ValueError(f"Perfil de usuário {user_id!r} não encontrado.")

    total_xp = get_total_xp(conn, user_id=user_id)
    level_prog = compute_level_progress(total_xp, loader.get_levels())
    current_streak, longest_streak = compute_streak(conn, user_id=user_id)

    return ProfileResponse(
        id=str(profile["id"]),
        name=str(profile["name"]),
        research_track=str(profile["research_track"]),
        created_at=str(profile["created_at"]),
        total_xp=total_xp,
        level=level_prog.current_level,
        level_title=level_prog.level_title,
        next_level_xp=level_prog.next_level_xp,
        current_streak=current_streak,
        longest_streak=longest_streak,
    )


def build_roadmap_response(
    conn: sqlite3.Connection,
    loader: ContentLoader,
    user_id: str = settings.default_user_id,
) -> RoadmapResponse:
    """Constrói RoadmapResponse dos 8 módulos com métricas reais do SQLite."""
    bundles = sorted(loader.list_modules(), key=lambda b: b.order)
    states = compute_module_states(conn, loader, user_id=user_id)

    items: list[RoadmapModuleItem] = []
    for bundle in bundles:
        st = states[bundle.id]
        criteria = bundle.module.completion_criteria
        items.append(
            RoadmapModuleItem(
                id=bundle.id,
                order=bundle.order,
                tier=bundle.module.tier,
                title=bundle.module.title,
                subtitle=bundle.module.subtitle,
                is_unlocked=bool(st["is_unlocked"]),
                is_mastered=bool(st["is_mastered"]),
                exercises_passed=int(st["exercises_passed"]),
                exercises_total=int(st["exercises_total"]),
                unlock_next_min_exercises=criteria.unlock_next_min_exercises,
                mastery_min_exercises=criteria.mastery_min_exercises,
                project_passed=bool(st["project_passed"]),
                lessons_read_count=int(st["lessons_read_count"]),
                lessons_total=int(st["lessons_total"]),
                xp_earned=int(st["xp_earned"]),
                xp_possible=int(st["xp_possible"]),
            )
        )

    return RoadmapResponse(modules=items)


def build_gamification_overview(
    conn: sqlite3.Connection,
    loader: ContentLoader,
    user_id: str = settings.default_user_id,
) -> GamificationOverviewResponse:
    """Constrói visão completa de gamificação (12 níveis, 16 conquistas, ledger, conceitos, streak)."""
    total_xp = get_total_xp(conn, user_id=user_id)
    level_prog = compute_level_progress(total_xp, loader.get_levels())
    achievements = list_achievements_status(conn, loader, user_id=user_id)

    xp_ledger = [
        XpLedgerEntry(
            id=int(row["id"]),
            source_type=str(row["source_type"]),
            source_id=str(row["source_id"]),
            xp_amount=int(row["xp_amount"]),
            created_at=str(row["created_at"]),
        )
        for row in list_xp_ledger(conn, user_id=user_id)
    ]

    concept_mastery: list[ConceptMasteryItem] = []
    for row in list_concept_mastery(conn, user_id=user_id):
        attempts = int(row["attempts"])
        failures = int(row["failures"])
        passes = int(row["passes"])
        accuracy = round(passes / attempts, 4) if attempts > 0 else 0.0
        concept_def = loader.get_concept(row["concept"])
        concept_mastery.append(
            ConceptMasteryItem(
                concept=str(row["concept"]),
                name=concept_def.name if concept_def is not None else None,
                domain=concept_def.domain if concept_def is not None else None,
                attempts=attempts,
                failures=failures,
                passes=passes,
                accuracy=accuracy,
                last_attempt_at=row["last_attempt_at"],
            )
        )

    current_streak, longest_streak = compute_streak(conn, user_id=user_id)

    return GamificationOverviewResponse(
        total_xp=total_xp,
        current_level=level_prog.current_level_item,
        levels=level_prog.levels,
        achievements=achievements,
        xp_ledger=xp_ledger,
        concept_mastery=concept_mastery,
        streak=StreakInfo(current=current_streak, longest=longest_streak),
    )


def build_dashboard_response(
    conn: sqlite3.Connection,
    loader: ContentLoader,
    user_id: str = settings.default_user_id,
) -> DashboardResponse:
    """Constrói DashboardResponse completo com estatísticas, recomendação e conceitos fracos."""
    profile = build_profile_response(conn, loader, user_id=user_id)
    bundles = sorted(loader.list_modules(), key=lambda b: b.order)
    progress_map = get_exercise_progress_map(conn, user_id=user_id)
    read_rows = list_lesson_reads(conn, user_id=user_id)
    read_pairs = {(r["module_id"], r["lesson_id"]) for r in read_rows}
    states = _compute_states_from_maps(bundles, progress_map, read_pairs)

    stats = DashboardStats(
        modules_unlocked=sum(1 for st in states.values() if st["is_unlocked"]),
        modules_mastered=sum(1 for st in states.values() if st["is_mastered"]),
        exercises_passed=sum(int(st["exercises_passed"]) for st in states.values()),
        exercises_total=sum(int(st["exercises_total"]) for st in states.values()),
        projects_passed=sum(1 for st in states.values() if st["project_passed"]),
        projects_total=len(bundles),
        lessons_read=len(read_rows),
        total_submissions=count_submissions(conn, user_id=user_id),
    )

    weak_concepts = _build_weak_concepts(conn, loader, user_id=user_id)
    next_recommended = _pick_next_recommended(loader, states, progress_map, weak_concepts)

    recent_submissions = [
        SubmissionSummary(
            id=str(row["id"]),
            exercise_id=str(row["exercise_id"]),
            passed=bool(row["passed"]),
            score=float(row["score"]),
            public_passed=int(row["public_passed"]),
            public_total=int(row["public_total"]),
            hidden_passed=int(row["hidden_passed"]),
            hidden_total=int(row["hidden_total"]),
            error_type=row["error_type"],
            execution_time_ms=float(row["execution_time_ms"]),
            timed_out=bool(row["timed_out"]),
            sandbox_engine=str(row["sandbox_engine"]),
            xp_awarded=int(row["xp_awarded"]),
            created_at=str(row["created_at"]),
        )
        for row in list_submissions(conn, user_id=user_id, limit=10, offset=0)
    ]

    ach_by_id = {ach.id: ach for ach in loader.get_achievements()}
    recent_achievements: list[AchievementStatus] = []
    for row in list_user_achievements(conn, user_id=user_id):
        ach = ach_by_id.get(row["achievement_id"])
        if ach is None:
            continue
        recent_achievements.append(
            AchievementStatus(
                id=ach.id,
                title=ach.title,
                description=ach.description,
                category=ach.category,
                icon=ach.icon,
                xp_bonus=ach.xp_bonus,
                unlocked=True,
                unlocked_at=row["unlocked_at"],
            )
        )
        if len(recent_achievements) >= 5:
            break

    return DashboardResponse(
        profile=profile,
        stats=stats,
        next_recommended=next_recommended,
        recent_submissions=recent_submissions,
        recent_achievements=recent_achievements,
        weak_concepts=weak_concepts[:10],
    )
