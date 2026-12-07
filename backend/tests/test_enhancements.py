"""Testes das melhorias: multi-perfil, playground NS-3/5G-LENA, tutor socrático e health."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import time
from typing import Any

from fastapi.testclient import TestClient
import pytest

from app.config import PROJECT_ROOT, settings
from app.db.database import get_connection
from app.services.content_loader import ContentLoader

CONTENT_DIR = (PROJECT_ROOT / "content").resolve()


def _load_exercise(exercise_id: str):
    loader = ContentLoader(CONTENT_DIR)
    loader.reload(strict_concepts=True)
    item = loader.get_exercise(exercise_id)
    assert item is not None
    return item


@contextmanager
def _ephemeral_ollama_server() -> Iterator[dict[str, Any]]:
    """Servidor HTTP local real simulando /api/tags e /api/generate do Ollama."""
    state: dict[str, Any] = {
        "mode": "ok",
        "prompts": [],
        "response_payload": {},
        "sleep_seconds": 1.6,
    }

    class _Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return None

        def _send_json(self, code: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/api/tags":
                self._send_json(200, {"models": [{"name": settings.ollama_model}]})
                return
            self._send_json(404, {"error": "not found"})

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/api/generate":
                self._send_json(404, {"error": "not found"})
                return

            length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(length) if length > 0 else b"{}"
            parsed = json.loads(raw_body.decode("utf-8"))
            state["prompts"].append(str(parsed.get("prompt") or ""))

            mode = state["mode"]
            if mode == "http_500":
                self._send_json(500, {"error": "simulated internal server error"})
                return
            if mode == "timeout":
                time.sleep(float(state["sleep_seconds"]))
                try:
                    self._send_json(200, {"response": "{}"})
                except OSError:
                    pass
                return

            self._send_json(200, {"response": json.dumps(state["response_payload"])})

    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    state["base_url"] = f"http://127.0.0.1:{port}"
    try:
        yield state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3.0)


def test_multi_profile_crud_isolation_and_cascade_delete(client: TestClient) -> None:
    ex1 = _load_exercise("m00-ex01")

    # 1. GET /api/profiles lista 'default'
    list_resp = client.get("/api/profiles")
    assert list_resp.status_code == 200
    profiles = list_resp.json()["profiles"]
    assert any(p["id"] == "default" for p in profiles)

    # 2. POST /api/profiles cria novo perfil (201), rejeita duplicado (409)
    create_resp = client.post(
        "/api/profiles",
        json={
            "id": "pesquisadora-ran",
            "name": "Dra. Clara OpenRAN",
            "research_track": "6G E2SM-KPM",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["id"] == "pesquisadora-ran"
    assert created["total_xp"] == 0

    dup_resp = client.post(
        "/api/profiles",
        json={"id": "pesquisadora-ran", "name": "Duplicada"},
    )
    assert dup_resp.status_code == 409

    # 3. Rejeita exclusão de 'default' (400)
    del_default = client.delete("/api/profiles/default")
    assert del_default.status_code == 400

    # 4. X-User-Id inexistente retorna 404
    missing_header = client.get("/api/profile", headers={"X-User-Id": "perfil-inexistente"})
    assert missing_header.status_code == 404

    # 5. Isolamento real: aprovar m00-ex01 no novo perfil via Docker real
    sub_resp = client.post(
        "/api/exercises/m00-ex01/submit",
        headers={"X-User-Id": "pesquisadora-ran"},
        json={"code": ex1.reference_solution},
    )
    assert sub_resp.status_code == 200
    sub_data = sub_resp.json()
    assert sub_data["passed"] is True
    assert sub_data["xp_awarded"] == ex1.xp
    assert sub_data["total_xp"] == ex1.xp + 15  # m01-ex01 (10) + first-blood (15)

    # Verifica perfil 'pesquisadora-ran' vs perfil 'default'
    p_new = client.get("/api/profile", headers={"X-User-Id": "pesquisadora-ran"}).json()
    p_def = client.get("/api/profile").json()
    assert p_new["total_xp"] == 25
    assert p_def["total_xp"] == 0

    subs_new = client.get("/api/submissions", headers={"X-User-Id": "pesquisadora-ran"}).json()
    subs_def = client.get("/api/submissions").json()
    assert subs_new["total"] == 1
    assert subs_def["total"] == 0

    dash_new = client.get("/api/dashboard", headers={"X-User-Id": "pesquisadora-ran"}).json()
    dash_def = client.get("/api/dashboard").json()
    assert dash_new["stats"]["exercises_passed"] == 1
    assert dash_def["stats"]["exercises_passed"] == 0

    # 6. DELETE /api/profiles/{id} remove perfil e registros em cascata, retornando 404 depois
    del_resp = client.delete("/api/profiles/pesquisadora-ran")
    assert del_resp.status_code == 200
    assert del_resp.json() == {"deleted": True, "id": "pesquisadora-ran"}

    assert client.delete("/api/profiles/pesquisadora-ran").status_code == 404
    assert (
        client.get("/api/profile", headers={"X-User-Id": "pesquisadora-ran"}).status_code
        == 404
    )

    conn = get_connection()
    try:
        for table in (
            "users",
            "exercise_progress",
            "submissions",
            "xp_ledger",
            "user_achievements",
            "concept_mastery",
        ):
            id_col = "id" if table == "users" else "user_id"
            row = conn.execute(
                f"SELECT COUNT(*) AS cnt FROM {table} WHERE {id_col} = ?",
                ("pesquisadora-ran",),
            ).fetchone()
            assert row is not None and int(row["cnt"]) == 0
    finally:
        conn.close()


def test_playground_all_4_templates_real_docker(client: TestClient) -> None:
    tpl_resp = client.get("/api/playground/templates")
    assert tpl_resp.status_code == 200
    templates = tpl_resp.json()["templates"]
    expected_ids = [
        "ns3-rx-packet-trace",
        "ns3-dl-rlc-latency",
        "pytorch-rl-curves",
        "oran-pareto-frontier",
    ]
    assert [t["id"] for t in templates] == expected_ids

    for tpl in templates:
        run_resp = client.post(
            "/api/playground/run",
            json={
                "code": tpl["code"],
                "timeout_seconds": tpl["timeout_seconds"],
                "memory_limit_mb": tpl["memory_limit_mb"],
                "files": tpl["sample_files"],
            },
        )
        assert run_resp.status_code == 200, f"Template {tpl['id']} falhou HTTP: {run_resp.text}"
        data = run_resp.json()
        assert data["ok"] is True, f"Template {tpl['id']} erro: {data['error_type']} {data['stderr']}"
        assert data["sandbox_engine"] == "docker"
        assert data["timed_out"] is False
        assert data["mounted_files"] == sorted(f["name"] for f in tpl["sample_files"])
        assert len(data["charts"]) >= 1
        assert "__PRA_CHART_JSON__" not in data["stdout"]
        assert "__PRA_CHART_END__" not in data["stdout"]


def test_playground_custom_trace_readonly_and_path_traversal_validation(
    client: TestClient,
) -> None:
    # 1. Upload de RxPacketTrace.txt customizado lido de /workspace/traces/RxPacketTrace.txt
    custom_trace = (
        "% time cellId bwpId rnti tbSize mcs rv SINRdB corrupted\n"
        "0.050 9 0 42 1500 25 0 24.50 0\n"
        "0.052 9 0 42 1500 24 0 21.50 0\n"
    )
    read_code = (
        'from pathlib import Path\n'
        'txt = Path("/workspace/traces/RxPacketTrace.txt").read_text(encoding="utf-8")\n'
        'rows = [ln.split() for ln in txt.splitlines() if ln.strip() and not ln.startswith("%")]\n'
        'print(f"ROWS={len(rows)} CELL={rows[0][1]} RNTI={rows[0][3]}")\n'
    )
    custom_resp = client.post(
        "/api/playground/run",
        json={
            "code": read_code,
            "files": [{"name": "RxPacketTrace.txt", "content": custom_trace}],
        },
    )
    assert custom_resp.status_code == 200
    cdata = custom_resp.json()
    assert cdata["ok"] is True
    assert cdata["mounted_files"] == ["RxPacketTrace.txt"]
    assert "ROWS=2 CELL=9 RNTI=42" in cdata["stdout"]

    # 2. Escrita em /workspace/traces/hack.txt falha dentro do container
    write_hack_resp = client.post(
        "/api/playground/run",
        json={
            "code": 'with open("/workspace/traces/hack.txt", "w", encoding="utf-8") as fh:\n    fh.write("x")\n',
            "files": [{"name": "RxPacketTrace.txt", "content": custom_trace}],
        },
    )
    assert write_hack_resp.status_code == 200
    wdata = write_hack_resp.json()
    assert wdata["ok"] is False
    assert wdata["error_type"] == "OSError"

    # 3. Path traversal e nomes/limites inválidos retornam HTTP 422
    for bad_name in ("../etc/passwd", "sub/file.txt", ".hidden"):
        bad_resp = client.post(
            "/api/playground/run",
            json={
                "code": "print('hi')",
                "files": [{"name": bad_name, "content": "x"}],
            },
        )
        assert bad_resp.status_code == 422, f"Esperado 422 para {bad_name!r}, obtido {bad_resp.status_code}"

    too_many_files = [{"name": f"trace_{i}.txt", "content": "x"} for i in range(6)]
    too_many_resp = client.post(
        "/api/playground/run",
        json={"code": "print('hi')", "files": too_many_files},
    )
    assert too_many_resp.status_code == 422


def test_socratic_tutor_deterministic_locked_and_ollama_hybrid(
    client: TestClient,
) -> None:
    ex1 = _load_exercise("m00-ex01")

    orig_enabled = settings.ollama_enabled
    orig_base_url = settings.ollama_base_url
    orig_timeout = settings.ollama_timeout_seconds

    try:
        # 1. Com ollama_enabled=False -> deterministic sem vazar reference_solution
        settings.ollama_enabled = False
        det_resp = client.post(
            "/api/exercises/m00-ex01/tutor",
            json={
                "code": ex1.starter_code,
                "question": "Como usar aspas dentro do print?",
                "error_type": "SyntaxError",
                "stderr": "SyntaxError: unterminated string literal",
            },
        )
        assert det_resp.status_code == 200
        det = det_resp.json()
        assert det["exercise_id"] == "m00-ex01"
        assert det["source"] == "deterministic"
        assert det["fallback_reason"] == "disabled"
        assert len(det["socratic_questions"]) >= 1
        assert ex1.reference_solution.strip() not in json.dumps(det)

        # 2. Módulo bloqueado (m01-ex01 para estudante novo) -> 403 Forbidden
        locked_resp = client.post(
            "/api/exercises/m01-ex01/tutor",
            json={"code": "def dbm_to_mw(x): return 0.0", "question": "Ajuda"},
        )
        assert locked_resp.status_code == 403

        # 3. Servidor HTTP local efêmero simulando Ollama
        with _ephemeral_ollama_server() as ollama:
            settings.ollama_enabled = True
            settings.ollama_base_url = ollama["base_url"]
            settings.ollama_timeout_seconds = 1.0

            # 3a. Sucesso Ollama + verificação estrita de ausência de vazamento no prompt
            ollama["mode"] = "ok"
            ollama["response_payload"] = {
                "socratic_questions": [
                    "O texto que deseja imprimir está cercado pelo mesmo tipo de aspas dos dois lados?",
                    "Os parênteses após print estão fechados corretamente?",
                ],
                "conceptual_explanation": (
                    "Erro de Sintaxe ocorre quando falta fechar aspas ou parênteses no comando print."
                ),
                "next_step": "Revise a linha 1 e execute Testar Públicos.",
            }
            ok_resp = client.post(
                "/api/exercises/m00-ex01/tutor",
                json={
                    "code": 'print("Olá',
                    "question": "Por que deu erro de sintaxe?",
                    "error_type": "SyntaxError",
                    "stderr": "SyntaxError: unterminated string literal",
                },
            )
            assert ok_resp.status_code == 200
            ok_data = ok_resp.json()
            assert ok_data["source"] == "ollama"
            assert ok_data["fallback_reason"] is None
            assert ok_data["beginner_mode"] is True
            assert len(ok_data["socratic_questions"]) == 2

            assert len(ollama["prompts"]) == 1
            sent_prompt = ollama["prompts"][0]
            assert ex1.reference_solution.strip() not in sent_prompt
            assert ex1.solution_explanation.strip() not in sent_prompt
            for ht in ex1.hidden_tests:
                assert ht.test_code.strip() not in sent_prompt

            # 3b. Ollama HTTP 500 -> fallback automático para deterministic
            ollama["mode"] = "http_500"
            err_resp = client.post(
                "/api/exercises/m00-ex01/tutor",
                json={"code": ex1.starter_code, "question": "Travou"},
            )
            assert err_resp.status_code == 200
            err_data = err_resp.json()
            assert err_data["source"] == "deterministic"
            assert err_data["fallback_reason"] == "http_500"
            assert len(err_data["socratic_questions"]) >= 1

            # 3c. Ollama timeout -> fallback automático para deterministic
            ollama["mode"] = "timeout"
            to_resp = client.post(
                "/api/exercises/m00-ex01/tutor",
                json={"code": ex1.starter_code, "question": "Demorou"},
            )
            assert to_resp.status_code == 200
            to_data = to_resp.json()
            assert to_data["source"] == "deterministic"
            assert to_data["fallback_reason"] == "timeout"
            assert len(to_data["socratic_questions"]) >= 1
    finally:
        settings.ollama_enabled = orig_enabled
        settings.ollama_base_url = orig_base_url
        settings.ollama_timeout_seconds = orig_timeout


def test_module0_beginner_tutor_syntax_logic_mini_example_and_reinforcement(
    client: TestClient,
) -> None:
    ex15 = _load_exercise("m00-ex15")
    orig_enabled = settings.ollama_enabled
    settings.ollama_enabled = False
    try:
        # 1. Erro de sintaxe detectado e mini_example linha a linha incluído
        syn = client.post(
            "/api/exercises/m00-ex15/tutor",
            json={
                "code": "preco = float(input()\nprint(preco)",
                "question": "Por que não compila?",
            },
        )
        assert syn.status_code == 200
        syn_data = syn.json()
        assert syn_data["beginner_mode"] is True
        assert syn_data["error_category"] == "syntax"
        assert syn_data["error_category_label"] == "Erro de Sintaxe"
        assert syn_data["mini_example"] is not None
        assert len(syn_data["mini_example"]["line_explanations"]) >= 2
        assert ex15.reference_solution.strip() not in json.dumps(syn_data)

        # 2. Erro de lógica (AssertionError + uso de input() sem int/float em conta)
        logic = client.post(
            "/api/exercises/m00-ex15/tutor",
            json={
                "code": "preco = input()\nqtd = input()\nprint(preco * 2)",
                "question": "O cálculo saiu repetido",
                "error_type": "AssertionError",
                "stderr": "AssertionError",
            },
        )
        assert logic.status_code == 200
        logic_data = logic.json()
        assert logic_data["error_category"] == "logic"
        assert logic_data["error_category_label"] == "Erro de Lógica"
        assert "input()" in logic_data["conceptual_explanation"]

        # 3. Dificuldade recorrente (>= 2 falhas) ativa hold_advancement e reforços
        client.post("/api/exercises/m00-ex15/submit", json={"code": "print(0)"})
        client.post("/api/exercises/m00-ex15/submit", json={"code": "print(0)"})
        hold = client.post(
            "/api/exercises/m00-ex15/tutor",
            json={"code": "print(0)", "error_type": "AssertionError"},
        )
        assert hold.status_code == 200
        hold_data = hold.json()
        assert hold_data["hold_advancement"] is True
        assert len(hold_data["reinforcement_exercises"]) >= 1
    finally:
        settings.ollama_enabled = orig_enabled


def test_health_includes_ollama_status(client: TestClient) -> None:
    orig_enabled = settings.ollama_enabled
    orig_base_url = settings.ollama_base_url
    try:
        settings.ollama_enabled = False
        resp_default = client.get("/api/health")
        assert resp_default.status_code == 200
        body = resp_default.json()
        assert "ollama" in body
        assert body["ollama"]["enabled"] is False
        assert body["ollama"]["available"] is False
        assert body["ollama"]["model"] == settings.ollama_model

        with _ephemeral_ollama_server() as ollama:
            settings.ollama_enabled = True
            settings.ollama_base_url = ollama["base_url"]
            resp_up = client.get("/api/health")
            assert resp_up.status_code == 200
            body_up = resp_up.json()
            assert body_up["ollama"]["enabled"] is True
            assert body_up["ollama"]["available"] is True
    finally:
        settings.ollama_enabled = orig_enabled
        settings.ollama_base_url = orig_base_url
