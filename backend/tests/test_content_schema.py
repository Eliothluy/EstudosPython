"""Testes de validação estrita dos schemas JSON e integridade do currículo em content/."""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path

from app.config import PROJECT_ROOT, settings
from app.models.content import (
    EXPECTED_EXERCISE_XP,
    EXPECTED_LEVEL_MIN_XP,
    EXPECTED_PROJECT_XP,
    AchievementsFile,
    ConceptsFile,
    LevelsFile,
)
from app.services.content_loader import ContentLoader

CONTENT_DIR = (PROJECT_ROOT / "content").resolve()


def _load_json(path: Path) -> object:
    assert path.is_file(), f"Arquivo obrigatório ausente: {path}"
    return json.loads(path.read_text(encoding="utf-8"))


def test_levels_json_schema_and_exact_thresholds() -> None:
    raw = _load_json(CONTENT_DIR / "levels.json")
    parsed = LevelsFile.model_validate(raw)

    assert len(parsed.levels) == 12
    assert [lv.level for lv in parsed.levels] == list(range(1, 13))
    expected_min_xp = [0, 100, 250, 450, 750, 1150, 1650, 2250, 2950, 3650, 4250, 4700]
    assert [lv.min_xp for lv in parsed.levels] == expected_min_xp
    assert tuple(expected_min_xp) == EXPECTED_LEVEL_MIN_XP
    for lv in parsed.levels:
        assert lv.title.strip()
        assert lv.badge.strip()


def test_achievements_json_schema_and_unique_ids() -> None:
    raw = _load_json(CONTENT_DIR / "achievements.json")
    parsed = AchievementsFile.model_validate(raw)

    assert len(parsed.achievements) == 18
    ids = [ach.id for ach in parsed.achievements]
    assert len(set(ids)) == 18
    assert {"mod0-first-steps", "mod0-complete", "academy-fellow"}.issubset(set(ids))
    for ach in parsed.achievements:
        assert ach.xp_bonus >= 0
        assert ach.criteria
        assert ach.title.strip()
        assert ach.description.strip()


def test_concepts_json_and_strict_concept_references() -> None:
    raw = _load_json(CONTENT_DIR / "concepts.json")
    parsed = ConceptsFile.model_validate(raw)
    assert len(parsed.concepts) > 0
    assert len({c.id for c in parsed.concepts}) == len(parsed.concepts)

    loader = ContentLoader(CONTENT_DIR)
    loader.reload(strict_concepts=True)
    assert loader.validate_concept_references() == []


def test_modules_curriculum_structure_and_totals() -> None:
    loader = ContentLoader(settings.content_dir)
    loader.reload(strict_concepts=True)

    bundles = loader.list_modules()
    assert len(bundles) == 9
    assert [b.order for b in bundles] == list(range(0, 9))

    counts = loader.get_content_counts()
    assert counts == {"modules": 9, "exercises": 120, "projects": 9}

    total_base_xp = 0
    all_item_ids: set[str] = set()

    for bundle in bundles:
        mod = bundle.module
        assert len(mod.lessons) >= 4
        for lesson in mod.lessons:
            assert lesson.content_markdown.strip()
            assert len(lesson.concepts) >= 1

        if bundle.order == 0:
            assert mod.id == "mod-00-python-beginners"
            assert len(mod.lessons) == 10
            assert mod.completion_criteria.unlock_next_min_exercises == 28
            assert mod.completion_criteria.mastery_min_exercises == 32
            assert mod.completion_criteria.require_project_for_mastery is True

            assert len(bundle.exercises) == 40
            assert [ex.order for ex in bundle.exercises] == list(range(1, 41))
            assert {ex.unit_order for ex in bundle.exercises} == set(range(1, 11))

            diff_counts = Counter(ex.difficulty for ex in bundle.exercises)
            assert dict(diff_counts) == {
                "very_easy": 12,
                "easy": 12,
                "intermediate": 10,
                "challenge": 6,
            }
            for ex in bundle.exercises:
                assert ex.execution_mode == "script"
                assert ex.learning_objective and ex.learning_objective.strip()
        else:
            assert mod.completion_criteria.unlock_next_min_exercises == 7
            assert mod.completion_criteria.mastery_min_exercises == 8
            assert mod.completion_criteria.require_project_for_mastery is True

            assert len(bundle.exercises) == 10
            assert [ex.order for ex in bundle.exercises] == list(range(1, 11))

            diff_counts = Counter(ex.difficulty for ex in bundle.exercises)
            assert dict(diff_counts) == {
                "very_easy": 2,
                "easy": 2,
                "intermediate": 2,
                "hard": 2,
                "advanced": 2,
            }

        for ex in bundle.exercises:
            assert ex.id not in all_item_ids
            all_item_ids.add(ex.id)
            assert ex.xp == EXPECTED_EXERCISE_XP[ex.difficulty]
            assert len(ex.public_tests) >= 2
            assert len(ex.hidden_tests) >= 3
            assert len(ex.hints) == 3
            assert [h.level for h in ex.hints] == [1, 2, 3]
            assert ex.starter_code.strip()
            assert ex.reference_solution.strip()
            assert ex.solution_explanation.strip()
            compile(ex.starter_code, f"{ex.id}:starter_code", "exec")
            compile(ex.reference_solution, f"{ex.id}:reference_solution", "exec")
            for tc in [*ex.public_tests, *ex.hidden_tests]:
                compile(tc.test_code, f"{ex.id}:{tc.id}", "exec")

        proj = bundle.project
        assert proj.id not in all_item_ids
        all_item_ids.add(proj.id)
        assert proj.id == f"m0{bundle.order}-proj"
        assert proj.difficulty == "project"
        expected_proj_order = 41 if bundle.order == 0 else 11
        assert proj.order == expected_proj_order
        assert 150 <= proj.xp <= 300
        assert proj.xp == EXPECTED_PROJECT_XP[bundle.order]
        assert len(proj.public_tests) >= 3
        assert len(proj.hidden_tests) >= 4
        assert len(proj.hints) == 3
        assert [h.level for h in proj.hints] == [1, 2, 3]
        assert proj.starter_code.strip()
        assert proj.reference_solution.strip()
        assert proj.solution_explanation.strip()
        compile(proj.starter_code, f"{proj.id}:starter_code", "exec")
        compile(proj.reference_solution, f"{proj.id}:reference_solution", "exec")
        for tc in [*proj.public_tests, *proj.hidden_tests]:
            compile(tc.test_code, f"{proj.id}:{tc.id}", "exec")

        total_base_xp += bundle.total_xp

    assert len(all_item_ids) == 129
    assert total_base_xp == 5975
