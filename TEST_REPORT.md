# TEST_REPORT — Evidências de Verificação e QA

Relatório estruturado com evidências reais de testes da **Python Research Academy** (FASE 6 + Revalidação Pós-Hardening).

> **Regra de Integridade**: Todos os resultados marcados como `PASS` abaixo foram obtidos por execução real após a última edição dos arquivos de código e testes, com timestamp UTC, comando exato e saída observada registrados nesta sessão.

---

## Sumário Executivo

| Suíte / Gate de Qualidade | Status Atual | Última Execução (UTC) | Total | Aprovados | Falhos |
| :--- | :---: | :---: | :---: | :---: | :---: |
| 1. Validação de Schemas & Conteúdo (`test_content_schema.py`) | `PASS` | `2026-12-07T04:08:03Z` | 4 | 4 | 0 |
| 2. Segurança do Sandbox (`test_sandbox_security.py`) | `PASS` | `2026-12-07T04:08:03Z` | 10 | 10 | 0 |
| 3. Gamificação & SQLite WAL (`test_gamification.py`) | `PASS` | `2026-12-07T04:08:03Z` | 7 | 7 | 0 |
| 4. Integração API REST & HTTP Frontend (`test_api_integration.py`) | `PASS` | `2026-12-07T04:08:03Z` | 8 | 8 | 0 |
| 5. E2E das 88 Soluções (`test_all_solutions_e2e.py`) | `PASS` | `2026-12-07T04:08:03Z` | 89 (`88` itens + descoberta) | 89 | 0 |
| 6. Suíte Pytest Completa Pós-Hardening (`backend/tests`) | `PASS` | `2026-12-07T04:08:03Z` | 118 | 118 | 0 |
| 7. Frontend Typecheck & Build (`pnpm`) | `PASS` | `2026-12-07T03:49:18Z` | 2 etapas | 2 | 0 |
| 8. Pipeline Global (`./scripts/verify_all.sh` — pré-regressão) | `PASS` | `2026-12-07T03:52:09Z` | 116 testes pytest + Docker + Frontend | 116 | 0 |

---

## 1. Validação de Schemas JSON & Integridade de Conteúdo

- **Arquivo de teste**: [`backend/tests/test_content_schema.py`](file:///none/EstudosPython/backend/tests/test_content_schema.py)
- **Critérios verificados**:
  - [x] `content/levels.json` com exatos **12 níveis** (`0, 100, 250, 450, 750, 1150, 1650, 2250, 2950, 3650, 4250, 4700`)
  - [x] `content/achievements.json` com exatas **16 conquistas** e IDs únicos
  - [x] `content/concepts.json` válido e `ContentLoader(settings.content_dir).reload(strict_concepts=True)` sem referências ausentes
  - [x] `mod_01`..`mod_08` válidos (`completion_criteria.unlock_next_min_exercises == 7`, `mastery_min_exercises == 8`, `require_project_for_mastery == true`, `>= 4` lições por módulo)
  - [x] `exercises.json` com exatos `10` exercícios por módulo (`m0X-ex01..m0X-ex10`, `2×10`, `2×20`, `2×35`, `2×50`, `2×75`, `>=2 public_tests`, `>=3 hidden_tests`, `3` hints níveis `1,2,3`, `starter_code` e `reference_solution` válidos)
  - [x] `project.json` (`m0X-proj`, `difficulty == "project"`, XP `150..300`, `>=3 public_tests`, `>=4 hidden_tests`)
  - [x] Total curricular verificado: `8` módulos, `80` exercícios, `8` projetos (`88` itens), **`4815 XP`** base total
- **Comando executado**:
  ```bash
  /none/EstudosPython/backend/.venv/bin/pytest /none/EstudosPython/backend/tests/test_content_schema.py -v
  ```
- **Saída observada (`2026-12-07T03:48:58Z`, revalidada na suíte completa em `2026-12-07T04:08:03Z`)**:
  ```text
  collected 4 items

  backend/tests/test_content_schema.py::test_levels_json_schema_and_exact_thresholds PASSED [ 25%]
  backend/tests/test_content_schema.py::test_achievements_json_schema_and_unique_ids PASSED [ 50%]
  backend/tests/test_content_schema.py::test_concepts_json_and_strict_concept_references PASSED [ 75%]
  backend/tests/test_content_schema.py::test_modules_curriculum_structure_and_totals PASSED [100%]

  ========================= 4 passed, 1 warning in 0.15s =========================
  ```

---

## 2. Segurança do Sandbox (`docker` + `bwrap` fallback + Regressão Pós-Hardening)

- **Arquivo de teste**: [`backend/tests/test_sandbox_security.py`](file:///none/EstudosPython/backend/tests/test_sandbox_security.py)
- **Vetores de ataque e políticas testadas**:
  - [x] Imagem `pra-python-sandbox:latest` + `sandbox/runner_harness.py` (processo pai confiável com `PR_SET_DUMPABLE=0` + processo filho `--worker` via pipe/`selectors`)
  - [x] Execução não-root e isolamento de PID: `os.getuid() == 10001`, `os.geteuid() == 10001`, `os.getgid() == 10001`, `os.getegid() == 10001` e `os.getpid()` isolado do processo pai
  - [x] Isolamento de rede (`--network none`): `socket.create_connection(("1.1.1.1", 80), 1.0)` falha com `OSError`
  - [x] Sistema de arquivos somente leitura (`--read-only`): escrita em `/workspace/hack.txt` e `/etc/hack` falha (`OSError`), leitura de `/etc/shadow` falha (`OSError`), e `os.environ`, `globals()`, `sys.stdin` e `__main__` não vazam `nonce`
  - [x] **Regressão Hardening `nonce` (Docker & `bwrap`)**: varredura via `sys._getframe()`, `gc.get_objects()`, `/proc/<ppid>/mem` e `/proc/<ppid>/environ` falha em extrair `nonce` ou qualquer token 64-hex (`frame_hits=[]`, `gc_hits=[]`, `proc_mem_blocked=True`, `proc_env_clean=True`)
  - [x] Threads limitadas (`OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `MKL_NUM_THREADS=1`, `TORCH_NUM_THREADS=1`)
  - [x] Timeout rígido (`timeout_seconds=2`) com `while True: pass` retorna `timed_out == True`, `error_type == 'TimeoutError'` e zero containers residuais `pra-run-*`
  - [x] Limite de memória (OOM): `bytearray(350 * 1024 * 1024)` com `memory_limit_mb=128` falha com `passed == False`, `error_type == 'MemoryError'`
  - [x] Proteção contra Fork Bomb (`--pids-limit 64`): spawn de 100 processos via `os.fork()` é bloqueado (`BlockingIOError` / `OSError`) sem derrubar o host nem deixar containers residuais
  - [x] Anti-spoofing via `nonce` criptográfico: escrita de marcador falso `__PRA_RESULT_` em `sys.__stdout__` é rejeitada com `error_type == 'SecurityViolationError'`
  - [x] Fallback `BwrapSandboxRunner` (`--unshare-all --unshare-net`): `uid == 10001`, `euid == 10001`, rede bloqueada, `/workspace/solution.py` somente leitura, `/etc/shadow` inacessível e timeout funcional (`TimeoutError`)
  - [x] **Regressão `/workspace` somente leitura no `bwrap`**: tentativa de escrever `/workspace/hack.txt` dentro do `BwrapSandboxRunner` falha com `PermissionError`/`OSError` (`--ro-bind` sobre diretório `0o555`)
- **Comando executado (`2026-12-07T04:04:33Z`)**:
  ```bash
  /none/EstudosPython/backend/.venv/bin/pytest /none/EstudosPython/backend/tests/test_sandbox_security.py -v
  ```
- **Saída observada**:
  ```text
  collected 10 items

  backend/tests/test_sandbox_security.py::test_docker_non_root_uid_gid_and_pid_namespace PASSED [ 10%]
  backend/tests/test_sandbox_security.py::test_docker_network_disabled PASSED [ 20%]
  backend/tests/test_sandbox_security.py::test_docker_readonly_filesystem_and_host_isolation PASSED [ 30%]
  backend/tests/test_sandbox_security.py::test_docker_timeout_and_container_cleanup PASSED [ 40%]
  backend/tests/test_sandbox_security.py::test_docker_memory_limit_oom PASSED [ 50%]
  backend/tests/test_sandbox_security.py::test_docker_fork_bomb_and_pids_limit PASSED [ 60%]
  backend/tests/test_sandbox_security.py::test_docker_anti_spoofing_nonce_rejection PASSED [ 70%]
  backend/tests/test_sandbox_security.py::test_bwrap_fallback_isolation PASSED [ 80%]
  backend/tests/test_sandbox_security.py::test_nonce_unreadable_via_frames_gc_and_proc_mem_in_docker_and_bwrap PASSED [ 90%]
  backend/tests/test_sandbox_security.py::test_bwrap_workspace_readonly_blocks_hack_file PASSED [100%]

  ======================== 10 passed, 1 warning in 6.96s =========================
  ```

---

## 3. Banco de Dados SQLite WAL & Motor de Gamificação

- **Arquivo de teste**: [`backend/tests/test_gamification.py`](file:///none/EstudosPython/backend/tests/test_gamification.py)
- **Critérios verificados**:
  - [x] `PRAGMA journal_mode` retorna `wal`, `PRAGMA foreign_keys = 1` e todas as 8 tabelas existem
  - [x] XP por dificuldade: `very_easy=10`, `easy=20`, `intermediate=35`, `hard=50`, `advanced=75`, `project=150..300`; falha concede `0 XP`
  - [x] Leitura de lição (`lesson_reads`) concede **`0 XP`** e não desbloqueia próximo módulo
  - [x] Anti-duplicação de XP: re-aprovar exercício retorna `xp_awarded == 0`, `xp_ledger` aceita apenas `'exercise'`, `'project'`, `'achievement'` e bloqueia duplicidade via `UNIQUE (user_id, source_type, source_id)`
  - [x] Bloqueio `403` de módulo trancado (`mod-02-oop` / `m02-ex01`) em `GET /exercise`, `PUT /draft`, `POST /run`, `POST /submit`, `POST /hints/unlock`, `GET /solution` e `POST /lessons/.../read`
  - [x] Desbloqueio do Módulo 2 ocorre exatamente na 7ª aprovação de exercício regular em M1 (`m01-proj` com 6 regulares não desbloqueia M2); maestria de M1 ocorre ao atingir `>= 8/10` + `m01-proj`
  - [x] Progressão exata dos **12 níveis** (incluindo limites inferior/superior e nível 12 com `next_level_xp=None`)
  - [x] Desbloqueio real de todas as **16 conquistas** (incluindo `first-blood`, `no-hints-hero`, `first-try-precision`, `resilient-researcher`, `mod1-complete`, `project-builder`, `advanced-conqueror`, `halfway-scholar`, `academy-fellow`) e soma determinística final `4815 + 955 = 5770 XP`
- **Comando executado**:
  ```bash
  /none/EstudosPython/backend/.venv/bin/pytest /none/EstudosPython/backend/tests/test_gamification.py -v
  ```
- **Saída observada (`2026-12-07T03:49:02Z`, revalidada na suíte completa em `2026-12-07T04:08:03Z`)**:
  ```text
  collected 7 items

  backend/tests/test_gamification.py::test_sqlite_wal_mode_and_required_tables PASSED [ 14%]
  backend/tests/test_gamification.py::test_xp_by_difficulty_failure_zero_and_anti_duplication PASSED [ 28%]
  backend/tests/test_gamification.py::test_lesson_reads_give_zero_xp_and_do_not_unlock_next_module PASSED [ 42%]
  backend/tests/test_gamification.py::test_locked_module_403_on_all_endpoints PASSED [ 57%]
  backend/tests/test_gamification.py::test_module_unlock_requires_7_regular_exercises_not_project PASSED [ 71%]
  backend/tests/test_gamification.py::test_all_12_levels_progression PASSED [ 85%]
  backend/tests/test_gamification.py::test_real_achievement_unlocks_and_full_curriculum_progression PASSED [100%]

  ========================= 7 passed, 1 warning in 0.42s =========================
  ```

---

## 4. Integração API REST & Servidor HTTP (Frontend Compilado)

- **Arquivo de teste**: [`backend/tests/test_api_integration.py`](file:///none/EstudosPython/backend/tests/test_api_integration.py)
- **Endpoints e fluxos cobertos**:
  - [x] `GET /api/health` (`wal`, `docker`, `modules=8, exercises=80, projects=8`)
  - [x] Servidor HTTP `uvicorn` servindo `frontend/dist/index.html`, bundles `/assets/*`, fallback SPA e `404` em `/api/does-not-exist`
  - [x] `GET /api/profile` e `PATCH /api/profile` (persistência e validação `422`)
  - [x] `GET /api/dashboard`, `GET /api/roadmap`, `GET /api/modules`, `GET /api/modules/{id}`, `POST /api/modules/{id}/lessons/{lid}/read` (`xp_awarded == 0`)
  - [x] `GET /api/exercises/{id}` (sem `reference_solution` nem `hidden_tests`), `PUT /api/exercises/{id}/draft` (`attempts_count == 0`)
  - [x] `POST /api/exercises/{id}/run` (dry-run no Docker apenas em `public_tests`, sem gravar submissão nem dar XP)
  - [x] `POST /api/exercises/{id}/hints/unlock` (liberação progressiva 1, 2, 3)
  - [x] `GET /api/exercises/{id}/solution` (`403` com 0, 1, 2 falhas; `200` na 3ª falha ou após aprovação)
  - [x] `POST /api/exercises/{id}/submit` no Docker real + reforço pedagógico em `concept_mastery` e `/api/dashboard -> weak_concepts`
  - [x] `GET /api/gamification/overview`, `GET /api/submissions` e `GET /api/submissions/{id}` (sem `test_code`)
  - [x] Backup/Restauração: `GET /api/backup/export/json`, `POST /api/backup/restore/json` (rejeição `422` de checksum adulterado + restauração real), `GET /api/backup/export` (`.db`), `POST /api/backup/restore` (upload `.db` + rejeição `422` de arquivo inválido), `POST/GET /api/backup/snapshots` e `POST /api/backup/snapshots/{id}/restore` (incluindo rejeição `422` por adulteração em disco)
- **Comando executado**:
  ```bash
  /none/EstudosPython/backend/.venv/bin/pytest /none/EstudosPython/backend/tests/test_api_integration.py -v
  ```
- **Saída observada (`2026-12-07T03:49:02Z`, revalidada na suíte completa em `2026-12-07T04:08:03Z`)**:
  ```text
  collected 8 items

  backend/tests/test_api_integration.py::test_health_endpoint PASSED       [ 12%]
  backend/tests/test_api_integration.py::test_http_server_serving_compiled_frontend_and_spa_fallback PASSED [ 25%]
  backend/tests/test_api_integration.py::test_profile_get_and_patch_persistence PASSED [ 37%]
  backend/tests/test_api_integration.py::test_modules_roadmap_and_lesson_read PASSED [ 50%]
  backend/tests/test_api_integration.py::test_full_pedagogical_cycle_with_real_docker_and_submissions PASSED [ 62%]
  backend/tests/test_api_integration.py::test_backup_json_export_restore_and_checksum_tamper PASSED [ 75%]
  backend/tests/test_api_integration.py::test_backup_db_export_upload_restore_and_invalid_rejection PASSED [ 87%]
  backend/tests/test_api_integration.py::test_snapshots_lifecycle_and_disk_tamper_rejection PASSED [100%]

  ========================= 8 passed, 1 warning in 3.52s =========================
  ```

---

## 5. E2E das 88 Soluções de Referência & Starter Codes no Sandbox (Pós-Hardening)

- **Arquivo de teste**: [`backend/tests/test_all_solutions_e2e.py`](file:///none/EstudosPython/backend/tests/test_all_solutions_e2e.py)
- **Cobertura por módulo (`DockerSandboxRunner` real com o novo `runner_harness.py` pai/worker: `reference_solution` passa 100% em todos os testes públicos e ocultos e `starter_code` falha)**:

| Módulo | Título | Exercícios (`10`) | Projeto (`1`) | Status E2E |
| :--- | :--- | :---: | :---: | :---: |
| `mod_01` | Programação Python | 10/10 | 1/1 | `PASS` |
| `mod_02` | Programação Orientada a Objetos | 10/10 | 1/1 | `PASS` |
| `mod_03` | Computação Científica | 10/10 | 1/1 | `PASS` |
| `mod_04` | Estatística e Análise de Dados | 10/10 | 1/1 | `PASS` |
| `mod_05` | Machine Learning | 10/10 | 1/1 | `PASS` |
| `mod_06` | Deep Learning | 10/10 | 1/1 | `PASS` |
| `mod_07` | Reinforcement Learning | 10/10 | 1/1 | `PASS` |
| `mod_08` | Aplicações em 5G/6G, Open RAN e NS-3 | 10/10 | 1/1 | `PASS` |
| **Total** | **8 Módulos** | **80/80** | **8/8** | **`88/88 PASS`** |

- **Execução completa pós-hardening (`2026-12-07T04:04:48Z` -> `2026-12-07T04:08:03Z` | Commit `b3c2955`)**:
  ```bash
  /none/EstudosPython/backend/.venv/bin/pytest /none/EstudosPython/backend/tests -v
  ```
- **Saída observada**:
  ```text
  collected 118 items
  backend/tests/test_all_solutions_e2e.py::test_e2e_discovers_all_88_items PASSED [  0%]
  backend/tests/test_all_solutions_e2e.py::test_item_reference_passes_and_starter_fails[m01-ex01] PASSED [  1%]
  ...
  backend/tests/test_all_solutions_e2e.py::test_item_reference_passes_and_starter_fails[m08-proj] PASSED [ 75%]
  ...
  backend/tests/test_sandbox_security.py::test_nonce_unreadable_via_frames_gc_and_proc_mem_in_docker_and_bwrap PASSED [ 99%]
  backend/tests/test_sandbox_security.py::test_bwrap_workspace_readonly_blocks_hack_file PASSED [100%]
  ================== 118 passed, 1 warning in 194.47s (0:03:14) ==================
  ```
- **Containers residuais `docker ps -a --filter name=pra-run-`**: `0` (limpeza 100%).

---

## 6. Build e Typecheck Frontend (`pnpm`)

- **Critérios verificados**:
  - [x] `pnpm exec tsc --noEmit` (zero erros TypeScript)
  - [x] `pnpm build` (gera `frontend/dist/` com `dist/index.html` e assets)
- **Comando executado**:
  ```bash
  cd /none/EstudosPython/frontend && pnpm exec tsc --noEmit && pnpm build
  ```
- **Saída observada (`2026-12-07T03:49:18Z`)**:
  ```text
  $ vite build
  vite v6.4.6 building for production...
  ✓ 1832 modules transformed.
  dist/index.html                                         0.71 kB │ gzip:   0.37 kB
  dist/assets/index-Ci0GFWo4.css                         77.80 kB │ gzip:  16.06 kB
  dist/assets/react-vendor-0sAQ2qd7.js                   51.49 kB │ gzip:  18.11 kB
  dist/assets/index-vgsiPLfV.js                         379.19 kB │ gzip: 106.13 kB
  dist/assets/markdown-katex-CJLiLAw5.js                397.81 kB │ gzip: 120.12 kB
  dist/assets/codemirror-KgZQIQEJ.js                    423.88 kB │ gzip: 143.03 kB
  ✓ built in 2.38s
  ```

---

## 7. Registro de Verificação Global (`./scripts/verify_all.sh`)

- **Data / Commit**: `2026-12-07T03:49:14Z` -> `2026-12-07T03:52:09Z` | Commit `b3c2955` *(execução anterior à adição dos 2 testes de regressão; após a edição, a suíte pytest completa de 118 testes foi reexecutada e aprovada integralmente em `2026-12-07T04:08:03Z`)*
- **Comando executado**:
  ```bash
  ./scripts/verify_all.sh
  ```
- **Saída observada**:
  ```text
  ============================================================
  [verify_all] 1/3 Verificando imagem Docker sandbox (pra-python-sandbox:latest)
  ============================================================
  Sandbox OK: Python 3.12 UID=10001
  [PASS] Imagem Docker sandbox verificada com flags de segurança.

  ============================================================
  [verify_all] 2/3 Executando typecheck e build do Frontend (pnpm)
  ============================================================
  ✓ 1832 modules transformed.
  ✓ built in 2.38s
  [PASS] Frontend typecheck e build concluídos sem erros.

  ============================================================
  [verify_all] 3/3 Executando suíte pytest completa do Backend
  ============================================================
  collected 116 items
  ...
  ================== 116 passed, 1 warning in 169.31s (0:02:49) ==================
  [PASS] Suíte pytest completa aprovada.

  [verify_all] TODAS AS VERIFICAÇÕES CONCLUÍDAS COM SUCESSO.
  ```

---

## 8. Auditoria QA & Status de Resolução

1. **Vazamento de `nonce` via introspecção de stack frame (`sandbox/runner_harness.py`) — `Resolvido e Validado`**:
   - **Correção aplicada**: `sandbox/runner_harness.py` passou a separar o Processo Pai Confiável (com `prctl(PR_SET_DUMPABLE, 0)` e `nonce` exclusivo) do Processo Filho `--worker` (comunicação via `os.pipe()` + `selectors`), com reconstrução da imagem `pra-python-sandbox:latest`.
   - **Validação**: [`test_nonce_unreadable_via_frames_gc_and_proc_mem_in_docker_and_bwrap`](file:///none/EstudosPython/backend/tests/test_sandbox_security.py#L291-L361) (`PASSED` em `DockerSandboxRunner` e `BwrapSandboxRunner` — `sys._getframe()`, `gc.get_objects()`, `/proc/<ppid>/mem` e `/proc/<ppid>/environ` todos bloqueados/limpos) + revalidação completa das 88 soluções E2E (`118 passed`).
2. **Permissão do diretório `/workspace` no fallback `BwrapSandboxRunner` (`backend/app/services/sandbox_runner.py`) — `Resolvido e Validado`**:
   - **Correção aplicada**: `BwrapSandboxRunner` passou a montar `/workspace` com `--ro-bind` sobre diretório `0o555`.
   - **Validação**: [`test_bwrap_workspace_readonly_blocks_hack_file`](file:///none/EstudosPython/backend/tests/test_sandbox_security.py#L363-L398) (`PASSED` — tentativa de escrita em `/workspace/hack.txt` bloqueada com `PermissionError`/`OSError`).
3. **Aviso informativo (`httpx` / `starlette.testclient`)**:
   - `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead.` (informativo apenas, sem impacto funcional).
