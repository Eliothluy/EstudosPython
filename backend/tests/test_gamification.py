"""Testes reais do motor de gamificação, SQLite WAL, níveis, conquistas e bloqueios."""

from __future__ import annotations

import sqlite3

from fastapi.testclient import TestClient
import pytest

from app.config import PROJECT_ROOT
from app.db.database import REQUIRED_TABLES, check_db_health, get_connection, transaction
from app.db.repositories import (
    get_total_xp,
    insert_xp_idempotent,
    list_user_achievements,
    list_xp_ledger,
    record_submission_and_progress,
    unlock_hint,
)
from app.models.content import EXPECTED_EXERCISE_XP, EXPECTED_LEVEL_MIN_XP
from app.services import gamification
from app.services.content_loader import ContentLoader

CONTENT_DIR = (PROJECT_ROOT / "content").resolve()


def _loader() -> ContentLoader:
    loader = ContentLoader(CONTENT_DIR)
    loader.reload(strict_concepts=True)
    return loader


def _record_real_pass(
    conn: sqlite3.Connection,
    loader: ContentLoader,
    exercise_id: str,
) -> dict:
    item = loader.get_exercise(exercise_id)
    assert item is not None
    prog_before = conn.execute(
        "SELECT status FROM exercise_progress WHERE user_id = 'default' AND exercise_id = ?",
        (exercise_id,),
    ).fetchone()
    is_first_pass = prog_before is None or prog_before["status"] != "passed"

    record_submission_and_progress(
        conn,
        exercise_id=item.id,
        code=item.reference_solution,
        passed=True,
        score=1.0,
        public_passed=len(item.public_tests),
        public_total=len(item.public_tests),
        hidden_passed=len(item.hidden_tests),
        hidden_total=len(item.hidden_tests),
        sandbox_engine="docker",
        xp_awarded=0,
    )
    res = gamification.process_submission_gamification(
        conn,
        loader,
        item,
        passed=True,
        is_first_pass=is_first_pass,
    )
    if res["xp_awarded"] > 0:
        conn.execute(
            "UPDATE submissions SET xp_awarded = ? WHERE id = (SELECT id FROM submissions WHERE exercise_id = ? ORDER BY rowid DESC LIMIT 1)",
            (res["xp_awarded"], item.id),
        )
    return res


def _record_real_fail(
    conn: sqlite3.Connection,
    loader: ContentLoader,
    exercise_id: str,
) -> dict:
    item = loader.get_exercise(exercise_id)
    assert item is not None
    record_submission_and_progress(
        conn,
        exercise_id=item.id,
        code=item.starter_code,
        passed=False,
        score=0.0,
        public_passed=0,
        public_total=len(item.public_tests),
        hidden_passed=0,
        hidden_total=len(item.hidden_tests),
        error_type="NotImplementedError",
        sandbox_engine="docker",
        xp_awarded=0,
    )
    return gamification.process_submission_gamification(
        conn,
        loader,
        item,
        passed=False,
        is_first_pass=False,
    )


def test_sqlite_wal_mode_and_required_tables(isolated_db) -> None:
    health = check_db_health()
    assert health == {"status": "ok", "journal_mode": "wal"}

    conn = get_connection()
    try:
        fk_row = conn.execute("PRAGMA foreign_keys;").fetchone()
        assert fk_row is not None and int(fk_row[0]) == 1

        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table';"
        ).fetchall()
        table_names = {str(r["name"]) for r in rows}
        for required in REQUIRED_TABLES:
            assert required in table_names
    finally:
        conn.close()


def test_xp_by_difficulty_failure_zero_and_anti_duplication(isolated_db) -> None:
    loader = _loader()
    bundle_m0 = loader.get_module("mod-00-python-beginners")
    bundle_m1 = loader.get_module("mod-01-python-fundamentals")
    assert bundle_m0 is not None
    assert bundle_m1 is not None

    # Seleciona um exercício de cada dificuldade (M1 + M0 para cobrir `challenge`) e o projeto de M1
    by_diff = {}
    for ex in [*bundle_m1.exercises, *bundle_m0.exercises]:
        by_diff.setdefault(ex.difficulty, ex)

    with transaction() as conn:
        # Falha concede 0 XP e não grava em xp_ledger
        fail_res = _record_real_fail(conn, loader, by_diff["very_easy"].id)
        assert fail_res["xp_awarded"] == 0
        assert fail_res["total_xp"] == 0
        assert list_xp_ledger(conn) == []

        # Cada dificuldade concede o XP exato esperado
        expected_running_xp = 0
        for diff, expected_xp in EXPECTED_EXERCISE_XP.items():
            ex = by_diff[diff]
            res = _record_real_pass(conn, loader, ex.id)
            assert res["xp_awarded"] == expected_xp
            expected_running_xp += expected_xp + res["bonus_xp_awarded"]
            assert get_total_xp(conn) == expected_running_xp

        # Projeto (150..300) concede XP correto
        proj = bundle_m1.project
        assert 150 <= proj.xp <= 300
        proj_res = _record_real_pass(conn, loader, proj.id)
        assert proj_res["xp_awarded"] == proj.xp
        expected_running_xp += proj.xp + proj_res["bonus_xp_awarded"]
        assert get_total_xp(conn) == expected_running_xp

        # Anti-duplicação: re-aprovar o mesmo exercício concede 0 XP e não duplica ledger
        ledger_count_before = len(list_xp_ledger(conn))
        res_dup = _record_real_pass(conn, loader, by_diff["very_easy"].id)
        assert res_dup["xp_awarded"] == 0
        assert res_dup["bonus_xp_awarded"] == 0
        assert len(list_xp_ledger(conn)) == ledger_count_before
        assert get_total_xp(conn) == expected_running_xp

        # Garantia física no SQLite: CHECK e UNIQUE constraints de xp_ledger
        assert insert_xp_idempotent(conn, "exercise", by_diff["very_easy"].id, 10) == 0
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO xp_ledger (user_id, source_type, source_id, xp_amount) VALUES ('default', 'lesson', 'mod-01-lesson-01', 10)"
            )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO xp_ledger (user_id, source_type, source_id, xp_amount) VALUES ('default', 'exercise', ?, 10)",
                (by_diff["very_easy"].id,),
            )


def test_lesson_reads_give_zero_xp_and_do_not_unlock_next_module(client: TestClient) -> None:
    m0_resp = client.get("/api/modules/mod-00-python-beginners")
    assert m0_resp.status_code == 200
    lessons = m0_resp.json()["lessons"]
    assert len(lessons) == 10

    for lesson in lessons:
        read_resp = client.post(
            f"/api/modules/mod-00-python-beginners/lessons/{lesson['id']}/read"
        )
        assert read_resp.status_code == 200
        data = read_resp.json()
        assert data["read"] is True
        assert data["xp_awarded"] == 0

    profile = client.get("/api/profile").json()
    assert profile["total_xp"] == 0

    modules = {m["id"]: m for m in client.get("/api/modules").json()}
    assert modules["mod-00-python-beginners"]["lessons_read_count"] == len(lessons)
    assert modules["mod-01-python-fundamentals"]["is_unlocked"] is False


def test_locked_module_403_on_all_endpoints(client: TestClient) -> None:
    for ex_id in ("m01-ex01", "m02-ex01"):
        assert client.get(f"/api/exercises/{ex_id}").status_code == 403
        assert (
            client.put(f"/api/exercises/{ex_id}/draft", json={"code": "x = 1"}).status_code
            == 403
        )
        assert (
            client.post(f"/api/exercises/{ex_id}/run", json={"code": "x = 1"}).status_code
            == 403
        )
        assert (
            client.post(f"/api/exercises/{ex_id}/submit", json={"code": "x = 1"}).status_code
            == 403
        )
        assert client.post(f"/api/exercises/{ex_id}/hints/unlock").status_code == 403
        assert client.get(f"/api/exercises/{ex_id}/solution").status_code == 403
    assert (
        client.post(
            "/api/modules/mod-01-python-fundamentals/lessons/mod-01-lesson-01/read"
        ).status_code
        == 403
    )
    assert (
        client.post("/api/modules/mod-02-oop/lessons/mod-02-lesson-01/read").status_code
        == 403
    )


def test_module0_unlocks_module1_at_28_exercises_and_mastery_at_32_plus_project(
    client: TestClient,
) -> None:
    loader = _loader()

    # 27 exercícios + projeto m00-proj não desbloqueiam Módulo 1
    with transaction() as conn:
        for i in range(1, 28):
            res = _record_real_pass(conn, loader, f"m00-ex{i:02d}")
            assert res["newly_unlocked_modules"] == []
        proj_res = _record_real_pass(conn, loader, "m00-proj")
        assert proj_res["newly_unlocked_modules"] == []

    assert client.get("/api/exercises/m01-ex01").status_code == 403
    mods_before = {m["id"]: m for m in client.get("/api/modules").json()}
    assert mods_before["mod-00-python-beginners"]["is_unlocked"] is True
    assert mods_before["mod-00-python-beginners"]["is_mastered"] is False
    assert mods_before["mod-01-python-fundamentals"]["is_unlocked"] is False

    # 28º exercício regular desbloqueia Módulo 1 exatamente
    with transaction() as conn:
        res28 = _record_real_pass(conn, loader, "m00-ex28")
        assert res28["newly_unlocked_modules"] == ["mod-01-python-fundamentals"]

    assert client.get("/api/exercises/m01-ex01").status_code == 200
    mods_after28 = {m["id"]: m for m in client.get("/api/modules").json()}
    assert mods_after28["mod-01-python-fundamentals"]["is_unlocked"] is True
    assert mods_after28["mod-00-python-beginners"]["is_mastered"] is False

    # Exercícios 29..32 atingem maestria do M0 (>=32 + m00-proj) e conquista mod0-complete
    with transaction() as conn:
        for i in range(29, 32):
            _record_real_pass(conn, loader, f"m00-ex{i:02d}")
        res32 = _record_real_pass(conn, loader, "m00-ex32")
        ach_ids = {a.id for a in res32["newly_unlocked_achievements"]}
        assert "mod0-complete" in ach_ids

        unlocked_achs = {row["achievement_id"] for row in list_user_achievements(conn)}
        assert {"mod0-first-steps", "mod0-complete"}.issubset(unlocked_achs)

    mods_after32 = {m["id"]: m for m in client.get("/api/modules").json()}
    assert mods_after32["mod-00-python-beginners"]["is_mastered"] is True


def test_existing_student_progress_preserved_grandfathering(client: TestClient) -> None:
    """Estudante pré-existente com progresso em M1..M8 mantém acesso e conquistas preservados."""
    loader = _loader()

    with transaction() as conn:
        for i in range(1, 8):
            _record_real_pass(conn, loader, f"m01-ex{i:02d}")

    mods = {m["id"]: m for m in client.get("/api/modules").json()}
    assert mods["mod-00-python-beginners"]["is_unlocked"] is True
    assert mods["mod-01-python-fundamentals"]["is_unlocked"] is True
    assert mods["mod-02-oop"]["is_unlocked"] is True
    assert client.get("/api/exercises/m01-ex08").status_code == 200
    assert client.get("/api/exercises/m02-ex01").status_code == 200


def test_next_recommended_holds_advancement_on_recurring_failures(
    client: TestClient,
) -> None:
    """Dificuldades recorrentes (>= 2 falhas) impedem avanço automático na recomendação."""
    loader = _loader()
    with transaction() as conn:
        _record_real_pass(conn, loader, "m00-ex01")
        _record_real_fail(conn, loader, "m00-ex02")
        _record_real_fail(conn, loader, "m00-ex02")

    dash = client.get("/api/dashboard").json()
    rec = dash["next_recommended"]
    assert rec is not None
    assert rec["exercise_id"] == "m00-ex02"
    assert "Reforço" in rec["reason"]


def test_module_unlock_requires_7_regular_exercises_not_project(
    client: TestClient,
) -> None:
    loader = _loader()

    # Primeiro desbloqueia M1 aprovando 28 exercícios do M0
    with transaction() as conn:
        for i in range(1, 29):
            _record_real_pass(conn, loader, f"m00-ex{i:02d}")

    # Aprova 6 exercícios regulares de M1 + o projeto m01-proj: M2 deve continuar trancado
    with transaction() as conn:
        for i in range(1, 7):
            res = _record_real_pass(conn, loader, f"m01-ex0{i}")
            assert res["newly_unlocked_modules"] == []

        proj_res = _record_real_pass(conn, loader, "m01-proj")
        assert proj_res["newly_unlocked_modules"] == []

    assert client.get("/api/exercises/m02-ex01").status_code == 403
    modules_before = {m["id"]: m for m in client.get("/api/modules").json()}
    assert modules_before["mod-02-oop"]["is_unlocked"] is False
    assert modules_before["mod-01-python-fundamentals"]["is_mastered"] is False

    # Aprova o 7º exercício regular: M2 deve desbloquear exatamente agora
    with transaction() as conn:
        res7 = _record_real_pass(conn, loader, "m01-ex07")
        assert res7["newly_unlocked_modules"] == ["mod-02-oop"]

    assert client.get("/api/exercises/m02-ex01").status_code == 200
    modules_after7 = {m["id"]: m for m in client.get("/api/modules").json()}
    assert modules_after7["mod-02-oop"]["is_unlocked"] is True
    assert modules_after7["mod-01-python-fundamentals"]["is_mastered"] is False

    # Aprova o 8º exercício regular: M1 atinge maestria (>=8/10 + m01-proj)
    with transaction() as conn:
        res8 = _record_real_pass(conn, loader, "m01-ex08")
        ach_ids = {a.id for a in res8["newly_unlocked_achievements"]}
        assert "mod1-complete" in ach_ids

    modules_after8 = {m["id"]: m for m in client.get("/api/modules").json()}
    assert modules_after8["mod-01-python-fundamentals"]["is_mastered"] is True


def test_all_12_levels_progression() -> None:
    loader = _loader()
    levels = loader.get_levels()
    assert len(levels) == 12

    for idx, min_xp in enumerate(EXPECTED_LEVEL_MIN_XP):
        expected_lv = idx + 1
        at_min = gamification.compute_level_progress(min_xp, levels)
        assert at_min.current_level == expected_lv
        assert at_min.level_title == levels[idx].title

        if idx + 1 < len(EXPECTED_LEVEL_MIN_XP):
            next_min = EXPECTED_LEVEL_MIN_XP[idx + 1]
            assert at_min.next_level_xp == next_min
            just_below = gamification.compute_level_progress(next_min - 1, levels)
            assert just_below.current_level == expected_lv
        else:
            assert at_min.next_level_xp is None
            above = gamification.compute_level_progress(min_xp + 1000, levels)
            assert above.current_level == 12


def test_real_achievement_unlocks_and_full_curriculum_progression(isolated_db) -> None:
    loader = _loader()
    bundles = loader.list_modules()

    unlocked_order: list[str] = []

    with transaction() as conn:
        # 1. m01-ex01 com 3 falhas antes de aprovar + 1 dica -> testa first-blood e resilient-researcher
        unlock_hint(conn, "m01-ex01", max_hints=3)
        for _ in range(3):
            _record_real_fail(conn, loader, "m01-ex01")
        res_ex01 = _record_real_pass(conn, loader, "m01-ex01")
        ids_ex01 = {a.id for a in res_ex01["newly_unlocked_achievements"]}
        assert {"first-blood", "resilient-researcher"}.issubset(ids_ex01)
        unlocked_order.extend(ids_ex01)

        # 2. Aprova todos os restantes do módulo 1 (m01-ex02..m01-ex10 + m01-proj) sem hints na 1ª tentativa
        for i in range(2, 11):
            r = _record_real_pass(conn, loader, f"m01-ex{i:02d}")
            unlocked_order.extend(a.id for a in r["newly_unlocked_achievements"])
        r_p1 = _record_real_pass(conn, loader, "m01-proj")
        unlocked_order.extend(a.id for a in r_p1["newly_unlocked_achievements"])

        unlocked_set = {row["achievement_id"] for row in list_user_achievements(conn)}
        assert "no-hints-hero" in unlocked_set
        assert "first-try-precision" in unlocked_set
        assert "mod1-complete" in unlocked_set

        # 3. Completa módulos 0..8 inteiros para validar todas as 18 conquistas e total XP
        for ex in bundles[0].exercises:
            r = _record_real_pass(conn, loader, ex.id)
            unlocked_order.extend(a.id for a in r["newly_unlocked_achievements"])
        rp0 = _record_real_pass(conn, loader, bundles[0].project.id)
        unlocked_order.extend(a.id for a in rp0["newly_unlocked_achievements"])

        for bundle in bundles[1:]:
            for ex in bundle.exercises:
                r = _record_real_pass(conn, loader, ex.id)
                unlocked_order.extend(a.id for a in r["newly_unlocked_achievements"])
            rp = _record_real_pass(conn, loader, bundle.project.id)
            unlocked_order.extend(a.id for a in rp["newly_unlocked_achievements"])

        final_unlocked = {row["achievement_id"] for row in list_user_achievements(conn)}
        expected_all = {ach.id for ach in loader.get_achievements()}
        assert len(expected_all) == 18
        assert final_unlocked == expected_all

        # Verifica soma determinística: 5975 base XP + soma dos bônus das 18 conquistas
        expected_bonus = sum(ach.xp_bonus for ach in loader.get_achievements())
        assert get_total_xp(conn) == 5975 + expected_bonus

        # Nível máximo 12 alcançado
        lv_res = gamification.compute_level_progress(get_total_xp(conn), loader.get_levels())
        assert lv_res.current_level == 12
