"""Testes de integração da API REST, ciclo pedagógico no Docker, backup/restore e HTTP frontend."""

from __future__ import annotations

import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time

from fastapi.testclient import TestClient
import httpx

from app.config import PROJECT_ROOT, settings
from app.services.content_loader import ContentLoader

CONTENT_DIR = (PROJECT_ROOT / "content").resolve()


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_health_endpoint(client: TestClient) -> None:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()

    assert data["status"] == "ok"
    assert data["database"]["status"] == "ok"
    assert data["database"]["journal_mode"] == "wal"
    assert data["sandbox"]["active_engine"] == "docker"
    assert data["sandbox"]["docker_available"] is True
    assert data["content"] == {"modules": 9, "exercises": 120, "projects": 9}


def test_http_server_serving_compiled_frontend_and_spa_fallback(tmp_path: Path) -> None:
    dist_dir = (PROJECT_ROOT / "frontend" / "dist").resolve()
    assert (dist_dir / "index.html").is_file(), "frontend/dist/index.html ausente"

    port = _find_free_port()
    env = dict(os.environ)
    env["PRA_DATA_DIR"] = str(tmp_path)
    env["PRA_DATABASE_PATH"] = str(tmp_path / "http_test.db")
    env["PRA_BACKUPS_DIR"] = str(tmp_path / "backups")

    log_path = tmp_path / "uvicorn.log"
    log_file = log_path.open("w", encoding="utf-8")
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--app-dir",
            str((PROJECT_ROOT / "backend").resolve()),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
        text=True,
    )

    try:
        base_url = f"http://127.0.0.1:{port}"
        with httpx.Client(trust_env=False) as http_client:
            ready = False
            deadline = time.monotonic() + 15.0
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    break
                try:
                    r = http_client.get(f"{base_url}/api/health", timeout=1.0)
                    if r.status_code == 200:
                        ready = True
                        break
                except httpx.HTTPError:
                    time.sleep(0.2)

            assert ready, (
                f"Servidor HTTP não respondeu a tempo (rc={proc.poll()}): "
                f"{log_path.read_text(encoding='utf-8', errors='replace')}"
            )

            root_resp = http_client.get(f"{base_url}/", timeout=5.0)
            assert root_resp.status_code == 200
            assert "text/html" in root_resp.headers.get("content-type", "")
            assert '<div id="root"></div>' in root_resp.text

            asset_matches = re.findall(r'(?:src|href)="(/assets/[^"]+)"', root_resp.text)
            assert asset_matches, "Nenhum bundle /assets/ referenciado no index.html"
            for asset_path in asset_matches:
                asset_resp = http_client.get(f"{base_url}{asset_path}", timeout=5.0)
                assert asset_resp.status_code == 200
                assert len(asset_resp.content) > 0

            spa_resp = http_client.get(
                f"{base_url}/modules/mod-01-python-fundamentals", timeout=5.0
            )
            assert spa_resp.status_code == 200
            assert '<div id="root"></div>' in spa_resp.text

            api_404 = http_client.get(f"{base_url}/api/does-not-exist", timeout=5.0)
            assert api_404.status_code == 404
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
        log_file.close()


def test_profile_get_and_patch_persistence(client: TestClient) -> None:
    initial = client.get("/api/profile")
    assert initial.status_code == 200
    assert initial.json()["total_xp"] == 0
    assert initial.json()["level"] == 1

    bad = client.patch("/api/profile", json={"name": "   "})
    assert bad.status_code == 422

    updated = client.patch(
        "/api/profile",
        json={"name": "Dra. Ada Lovelace", "research_track": "Near-RT RIC & 6G AI"},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Dra. Ada Lovelace"
    assert updated.json()["research_track"] == "Near-RT RIC & 6G AI"

    persisted = client.get("/api/profile")
    assert persisted.status_code == 200
    assert persisted.json()["name"] == "Dra. Ada Lovelace"
    assert persisted.json()["research_track"] == "Near-RT RIC & 6G AI"


def test_modules_roadmap_and_lesson_read(client: TestClient) -> None:
    mods_resp = client.get("/api/modules")
    assert mods_resp.status_code == 200
    mods = mods_resp.json()
    assert len(mods) == 9
    assert [m["order"] for m in mods] == list(range(0, 9))
    assert mods[0]["id"] == "mod-00-python-beginners"
    assert mods[0]["is_unlocked"] is True
    assert all(m["is_unlocked"] is False for m in mods[1:])

    roadmap_resp = client.get("/api/roadmap")
    assert roadmap_resp.status_code == 200
    assert len(roadmap_resp.json()["modules"]) == 9

    m0_resp = client.get("/api/modules/mod-00-python-beginners")
    assert m0_resp.status_code == 200
    m0_data = m0_resp.json()
    assert len(m0_data["lessons"]) == 10
    assert len(m0_data["exercises"]) == 40
    assert m0_data["project"]["id"] == "m00-proj"

    first_lesson_id = m0_data["lessons"][0]["id"]
    read_resp = client.post(
        f"/api/modules/mod-00-python-beginners/lessons/{first_lesson_id}/read"
    )
    assert read_resp.status_code == 200
    assert read_resp.json() == {
        "module_id": "mod-00-python-beginners",
        "lesson_id": first_lesson_id,
        "read": True,
        "xp_awarded": 0,
    }

    m0_after = client.get("/api/modules/mod-00-python-beginners").json()
    assert m0_after["lessons"][0]["read"] is True

    m1_resp = client.get("/api/modules/mod-01-python-fundamentals")
    assert m1_resp.status_code == 200
    m1_data = m1_resp.json()
    assert m1_data["is_unlocked"] is False
    assert m1_data["unlock_requirement_min"] == 28
    assert m1_data["unlock_requirement_total"] == 40
    assert len(m1_data["exercises"]) == 10
    assert m1_data["project"]["id"] == "m01-proj"


def test_full_pedagogical_cycle_with_real_docker_and_submissions(
    client: TestClient,
) -> None:
    loader = ContentLoader(CONTENT_DIR)
    loader.reload(strict_concepts=True)
    ex1 = loader.get_exercise("m00-ex01")
    ex15 = loader.get_exercise("m00-ex15")
    assert ex1 is not None and ex15 is not None

    # 1. Detalhe nunca expõe reference_solution nem hidden_tests
    detail_resp = client.get("/api/exercises/m00-ex01")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert "reference_solution" not in detail
    assert "hidden_tests" not in detail
    assert detail["execution_mode"] == "script"
    assert detail["learning_objective"]
    assert detail["hidden_tests_count"] == len(ex1.hidden_tests)
    assert detail["solution_available"] is False
    assert detail["hints_unlocked"] == 0
    assert detail["unlocked_hints"] == []
    assert detail["total_hints"] == 3

    # 2. Draft persiste código sem incrementar attempts_count
    draft_code = '# rascunho em andamento\nprint("Quase lá")\n'
    draft_resp = client.put("/api/exercises/m00-ex01/draft", json={"code": draft_code})
    assert draft_resp.status_code == 200
    assert draft_resp.json()["last_code"] == draft_code
    assert draft_resp.json()["status"] == "in_progress"

    after_draft = client.get("/api/exercises/m00-ex01").json()
    assert after_draft["last_code"] == draft_code
    assert after_draft["attempts_count"] == 0

    # 3. Run dry-run executa apenas public_tests no Docker sem gravar submissão nem dar XP
    run_fail = client.post(
        "/api/exercises/m00-ex01/run", json={"code": ex1.starter_code}
    )
    assert run_fail.status_code == 200
    assert run_fail.json()["sandbox_engine"] == "docker"
    assert run_fail.json()["passed"] is False
    assert run_fail.json()["public_total"] == len(ex1.public_tests)

    run_pass = client.post(
        "/api/exercises/m00-ex01/run", json={"code": ex1.reference_solution}
    )
    assert run_pass.status_code == 200
    assert run_pass.json()["sandbox_engine"] == "docker"
    assert run_pass.json()["passed"] is True
    assert "Olá, Python!" in run_pass.json()["stdout"]
    assert run_pass.json()["public_passed"] == len(ex1.public_tests)

    assert client.get("/api/exercises/m00-ex01").json()["attempts_count"] == 0
    assert client.get("/api/submissions").json()["total"] == 0
    assert client.get("/api/profile").json()["total_xp"] == 0

    # 4. Hints progressivas: 1, 2, 3
    for expected_level in (1, 2, 3):
        hint_resp = client.post("/api/exercises/m00-ex01/hints/unlock")
        assert hint_resp.status_code == 200
        hdata = hint_resp.json()
        assert hdata["hints_unlocked"] == expected_level
        assert [h["level"] for h in hdata["hints"]] == list(range(1, expected_level + 1))

    # Não passa de 3
    hint_cap = client.post("/api/exercises/m00-ex01/hints/unlock")
    assert hint_cap.status_code == 200
    assert hint_cap.json()["hints_unlocked"] == 3

    # 5. Separação erro de sintaxe vs lógica e solução liberada na 3ª falha
    assert client.get("/api/exercises/m00-ex01/solution").status_code == 403

    sub1 = client.post(
        "/api/exercises/m00-ex01/submit",
        json={"code": 'print("Olá, Python!"\n'},  # SyntaxError proposital
    )
    assert sub1.status_code == 200
    assert sub1.json()["passed"] is False
    assert sub1.json()["error_type"] == "SyntaxError"
    assert sub1.json()["feedback"]["error_category"] == "syntax"
    assert sub1.json()["failed_attempts_count"] == 1
    assert sub1.json()["solution_available"] is False
    assert client.get("/api/exercises/m00-ex01/solution").status_code == 403

    sub2 = client.post(
        "/api/exercises/m00-ex01/submit",
        json={"code": 'print("Errado")\n'},  # Erro de lógica (AssertionError)
    )
    assert sub2.status_code == 200
    assert sub2.json()["feedback"]["error_category"] == "logic"
    assert sub2.json()["feedback"]["hold_advancement"] is True
    assert len(sub2.json()["feedback"]["reinforcement_exercises"]) >= 1
    assert sub2.json()["failed_attempts_count"] == 2
    assert sub2.json()["solution_available"] is False
    assert client.get("/api/exercises/m00-ex01/solution").status_code == 403

    sub3 = client.post("/api/exercises/m00-ex01/submit", json={"code": ex1.starter_code})
    assert sub3.status_code == 200
    assert sub3.json()["failed_attempts_count"] == 3
    assert sub3.json()["solution_available"] is True

    sol_after_3_fails = client.get("/api/exercises/m00-ex01/solution")
    assert sol_after_3_fails.status_code == 200
    assert sol_after_3_fails.json()["reference_solution"] == ex1.reference_solution
    assert sol_after_3_fails.json()["solution_explanation"] == ex1.solution_explanation

    # 6. Reforço pedagógico: weak_concepts e concept_mastery registram falhas
    dash = client.get("/api/dashboard").json()
    weak_map = {wc["concept"]: wc for wc in dash["weak_concepts"]}
    for c_id in ex1.concepts:
        assert c_id in weak_map
        assert weak_map[c_id]["attempts"] == 3
        assert weak_map[c_id]["failures"] == 3
        assert weak_map[c_id]["accuracy"] == 0.0

    overview = client.get("/api/gamification/overview").json()
    mastery_map = {cm["concept"]: cm for cm in overview["concept_mastery"]}
    for c_id in ex1.concepts:
        assert mastery_map[c_id]["failures"] == 3

    # 7. Aprovação com input() + float/int no Docker (m00-ex15)
    assert client.get("/api/exercises/m00-ex15/solution").status_code == 403
    sub_pass = client.post(
        "/api/exercises/m00-ex15/submit", json={"code": ex15.reference_solution}
    )
    assert sub_pass.status_code == 200
    pass_data = sub_pass.json()
    assert pass_data["passed"] is True
    assert pass_data["sandbox_engine"] == "docker"
    assert pass_data["xp_awarded"] == ex15.xp
    assert pass_data["solution_available"] is True
    assert any(a["id"] == "first-blood" for a in pass_data["newly_unlocked_achievements"])
    assert pass_data["total_xp"] == ex15.xp + 15

    sol_after_pass = client.get("/api/exercises/m00-ex15/solution")
    assert sol_after_pass.status_code == 200
    assert sol_after_pass.json()["reference_solution"] == ex15.reference_solution

    # 8. Histórico de submissões e detalhes sem vazamento de hidden test_code
    subs_list = client.get("/api/submissions?module_id=mod-00-python-beginners").json()
    assert subs_list["total"] == 4
    assert len(subs_list["items"]) == 4

    sub_detail = client.get(f"/api/submissions/{pass_data['id']}").json()
    assert sub_detail["id"] == pass_data["id"]
    assert sub_detail["code"] == ex15.reference_solution
    for tr in sub_detail["test_results"]:
        assert "test_code" not in tr


def test_backup_json_export_restore_and_checksum_tamper(client: TestClient) -> None:
    loader = ContentLoader(CONTENT_DIR)
    loader.reload(strict_concepts=True)
    ex1 = loader.get_exercise("m00-ex01")
    assert ex1 is not None

    # Cria estado significativo antes do export
    client.patch(
        "/api/profile",
        json={"name": "Pesquisador Original", "research_track": "6G Slicing"},
    )
    sub = client.post(
        "/api/exercises/m00-ex01/submit", json={"code": ex1.reference_solution}
    )
    assert sub.status_code == 200 and sub.json()["passed"] is True
    expected_xp = client.get("/api/profile").json()["total_xp"]
    assert expected_xp > 0

    exported_resp = client.get("/api/backup/export/json")
    assert exported_resp.status_code == 200
    payload = exported_resp.json()
    assert len(payload["checksum_sha256"]) == 64
    assert len(payload["tables"]) == 8

    # Adulteração no payload sem atualizar checksum -> 422
    tampered_data = {
        **payload,
        "tables": {
            **payload["tables"],
            "users": [
                {**payload["tables"]["users"][0], "name": "Invasor"},
                *payload["tables"]["users"][1:],
            ],
        },
    }
    assert client.post("/api/backup/restore/json", json=tampered_data).status_code == 422

    # Adulteração direta no checksum -> 422
    tampered_hash = {**payload, "checksum_sha256": "0" * 64}
    assert client.post("/api/backup/restore/json", json=tampered_hash).status_code == 422

    # Modifica o banco atual (simula perda/alteração)
    client.patch("/api/profile", json={"name": "Estado Modificado"})
    assert client.get("/api/profile").json()["name"] == "Estado Modificado"

    # Restaura JSON válido
    restore_resp = client.post("/api/backup/restore/json", json=payload)
    assert restore_resp.status_code == 200
    rdata = restore_resp.json()
    assert rdata["restored"] is True
    assert rdata["source"] == "json"
    assert rdata["safety_snapshot_id"]

    restored_profile = client.get("/api/profile").json()
    assert restored_profile["name"] == "Pesquisador Original"
    assert restored_profile["research_track"] == "6G Slicing"
    assert restored_profile["total_xp"] == expected_xp


def test_backup_db_export_upload_restore_and_invalid_rejection(
    client: TestClient,
) -> None:
    client.patch("/api/profile", json={"name": "Antes DB Export"})
    export_resp = client.get("/api/backup/export")
    assert export_resp.status_code == 200
    db_bytes = export_resp.content
    assert db_bytes.startswith(b"SQLite format 3\x00")

    # Rejeição 422 para arquivo inválido
    bad_upload = client.post(
        "/api/backup/restore",
        files={"file": ("corrupt.db", b"not-a-sqlite-database", "application/octet-stream")},
    )
    assert bad_upload.status_code == 422

    # Altera estado e restaura o arquivo .db válido
    client.patch("/api/profile", json={"name": "Depois DB Export"})
    assert client.get("/api/profile").json()["name"] == "Depois DB Export"

    ok_upload = client.post(
        "/api/backup/restore",
        files={"file": ("backup.db", db_bytes, "application/octet-stream")},
    )
    assert ok_upload.status_code == 200
    assert ok_upload.json()["restored"] is True
    assert ok_upload.json()["source"] == "upload_db"
    assert client.get("/api/profile").json()["name"] == "Antes DB Export"


def test_snapshots_lifecycle_and_disk_tamper_rejection(client: TestClient) -> None:
    client.patch("/api/profile", json={"name": "Estado Snapshot 1"})

    snap_resp = client.post("/api/backup/snapshots", json={"notes": "Checkpoint QA"})
    assert snap_resp.status_code == 201
    snap = snap_resp.json()
    assert snap["exists_on_disk"] is True
    assert snap["notes"] == "Checkpoint QA"

    list_resp = client.get("/api/backup/snapshots")
    assert list_resp.status_code == 200
    assert any(s["id"] == snap["id"] for s in list_resp.json()["snapshots"])

    # Altera perfil e restaura snapshot
    client.patch("/api/profile", json={"name": "Estado Alterado"})
    restore_resp = client.post(f"/api/backup/snapshots/{snap['id']}/restore")
    assert restore_resp.status_code == 200
    assert restore_resp.json()["restored"] is True
    assert restore_resp.json()["source"] == "snapshot"
    assert client.get("/api/profile").json()["name"] == "Estado Snapshot 1"

    # Cria novo snapshot e adultera o arquivo .db em disco -> deve retornar 422
    snap2 = client.post("/api/backup/snapshots", json={"notes": "Para adulterar"}).json()
    snap_file = settings.backups_dir / snap2["filename"]
    assert snap_file.is_file()
    raw_bytes = bytearray(snap_file.read_bytes())
    raw_bytes[-1] ^= 0xFF
    snap_file.write_bytes(bytes(raw_bytes))

    tampered_restore = client.post(f"/api/backup/snapshots/{snap2['id']}/restore")
    assert tampered_restore.status_code == 422
