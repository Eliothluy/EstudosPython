"""Validação E2E real no DockerSandboxRunner para todas as 129 soluções e starter_codes."""

from __future__ import annotations

import pytest

from app.config import PROJECT_ROOT
from app.models.content import ExerciseDefinition
from app.services.content_loader import ContentLoader
from app.services.sandbox_runner import DockerSandboxRunner, SandboxTestCase

CONTENT_DIR = (PROJECT_ROOT / "content").resolve()


def _load_all_129_items() -> list[ExerciseDefinition]:
    loader = ContentLoader(CONTENT_DIR)
    loader.reload(strict_concepts=True)
    return loader.get_all_exercises(include_projects=True)


ALL_ITEMS: list[ExerciseDefinition] = _load_all_129_items()


@pytest.fixture(scope="module")
def docker_runner() -> DockerSandboxRunner:
    return DockerSandboxRunner()


def test_e2e_discovers_all_129_items() -> None:
    assert len(ALL_ITEMS) == 129
    exercises = [item for item in ALL_ITEMS if item.difficulty != "project"]
    projects = [item for item in ALL_ITEMS if item.difficulty == "project"]
    assert len(exercises) == 120
    assert len(projects) == 9


@pytest.mark.parametrize("item", ALL_ITEMS, ids=lambda x: x.id)
def test_item_reference_passes_and_starter_fails(
    item: ExerciseDefinition,
    docker_runner: DockerSandboxRunner,
) -> None:
    public_cases = [
        SandboxTestCase(
            id=tc.id,
            name=tc.name,
            test_code=tc.test_code,
            is_hidden=False,
            hint_on_fail=tc.hint_on_fail,
        )
        for tc in item.public_tests
    ]
    hidden_cases = [
        SandboxTestCase(
            id=tc.id,
            name=tc.name,
            test_code=tc.test_code,
            is_hidden=True,
            hint_on_fail=tc.hint_on_fail,
        )
        for tc in item.hidden_tests
    ]

    ref_res = docker_runner.execute(
        item.reference_solution,
        public_tests=public_cases,
        hidden_tests=hidden_cases,
        timeout_seconds=item.timeout_seconds,
        memory_limit_mb=item.memory_limit_mb,
        execution_mode=item.execution_mode,
    )
    assert ref_res.sandbox_engine == "docker"
    assert ref_res.timed_out is False, f"{item.id} deu timeout na reference_solution"
    assert ref_res.passed is True, (
        f"{item.id} falhou na reference_solution: "
        f"err={ref_res.error_type} msg={ref_res.error_message} "
        f"pub={ref_res.public_passed}/{ref_res.public_total} "
        f"hid={ref_res.hidden_passed}/{ref_res.hidden_total} "
        f"failed={[t.id + ':' + str(t.message) for t in ref_res.test_results if not t.passed]}"
    )
    assert ref_res.public_passed == ref_res.public_total == len(public_cases)
    assert ref_res.hidden_passed == ref_res.hidden_total == len(hidden_cases)

    starter_res = docker_runner.execute(
        item.starter_code,
        public_tests=public_cases,
        hidden_tests=hidden_cases,
        timeout_seconds=item.timeout_seconds,
        memory_limit_mb=item.memory_limit_mb,
        execution_mode=item.execution_mode,
    )
    assert starter_res.sandbox_engine == "docker"
    assert starter_res.passed is False, f"{item.id} passou indevidamente com starter_code!"
