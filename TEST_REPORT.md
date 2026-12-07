# TEST_REPORT — Evidências de Verificação e QA

Relatório estruturado com evidências reais de testes da **Python Research Academy** (FASE 6 + Revalidação Pós-Hardening + Etapa 4: Melhorias & Execução Paralela `pytest-xdist`).

> **Regra de Integridade**: Todos os resultados marcados como `PASS` abaixo foram obtidos por execução real após a última edição dos arquivos de código e testes, com timestamp UTC, comando exato e saída observada registrados nesta sessão.

---

## Sumário Executivo

| Suíte / Gate de Qualidade | Status Atual | Última Execução (UTC) | Total | Aprovados | Falhos |
| :--- | :---: | :---: | :---: | :---: | :---: |
| 1. Validação de Schemas & Conteúdo (`test_content_schema.py`) | `PASS` | `2026-12-07T13:21:50Z` | 4 | 4 | 0 |
| 2. Segurança do Sandbox (`test_sandbox_security.py`) | `PASS` | `2026-12-07T13:21:50Z` | 10 | 10 | 0 |
| 3. Gamificação & SQLite WAL (`test_gamification.py`) | `PASS` | `2026-12-07T13:21:50Z` | 7 | 7 | 0 |
| 4. Integração API REST & HTTP Frontend (`test_api_integration.py`) | `PASS` | `2026-12-07T13:21:50Z` | 8 | 8 | 0 |
| 5. Melhorias: Multi-Perfil, Playground, Tutor & Ollama (`test_enhancements.py`) | `PASS` | `2026-12-07T13:21:50Z` | 5 | 5 | 0 |
| 6. E2E Paralelo das 88 Soluções (`test_all_solutions_e2e.py -n auto`) | `PASS` | `2026-12-07T13:22:18Z` | 89 (`88` itens + descoberta) | 89 | 0 |
| 7. Frontend Typecheck & Build (`pnpm`) | `PASS` | `2026-12-07T13:21:28Z` | 2 etapas | 2 | 0 |
| 8. Pipeline Global (`/none/EstudosPython/scripts/verify_all.sh`) | `PASS` | `2026-12-07T13:22:18Z` | 123 testes pytest (`34` + `89`) + Docker + Frontend | 123 | 0 |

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
- **Execução mais recente**: incluído na suíte não-E2E de `./scripts/verify_all.sh` (`2026-12-07T13:21:50Z`, `4/4 PASSED`).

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
- **Execução mais recente**: incluído na suíte não-E2E de `./scripts/verify_all.sh` (`2026-12-07T13:21:50Z`, `10/10 PASSED`).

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
- **Execução mais recente**: incluído na suíte não-E2E de `./scripts/verify_all.sh` (`2026-12-07T13:21:50Z`, `7/7 PASSED`).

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
- **Execução mais recente**: incluído na suíte não-E2E de `./scripts/verify_all.sh` (`2026-12-07T13:21:50Z`, `8/8 PASSED`).

---

## 5. Melhorias: Multi-Perfil, Playground NS-3/5G-LENA, Tutor Socrático & Ollama Health

- **Arquivo de teste**: [`backend/tests/test_enhancements.py`](file:///none/EstudosPython/backend/tests/test_enhancements.py)
- **Critérios verificados**:
  - [x] **Multi-perfil (`X-User-Id` & `/api/profiles`)**: `GET /api/profiles` lista `'default'`; `POST /api/profiles` cria perfil (`201`), rejeita duplicado (`409`); `DELETE /api/profiles/default` retorna `400`; `X-User-Id` inexistente retorna `404`; submissão `m01-ex01` no Docker real concede XP (`25 XP`) e histórico isolados ao novo perfil sem afetar `'default'` (`0 XP`); `DELETE /api/profiles/{id}` limpa em cascata todas as tabelas relacionadas e retorna `404` após remoção
  - [x] **Playground NS-3 / 5G-LENA (`DockerSandboxRunner` real)**: `GET /api/playground/templates` retorna os 4 templates (`ns3-rx-packet-trace`, `ns3-dl-rlc-latency`, `pytorch-rl-curves`, `oran-pareto-frontier`); execução real dos 4 templates via `POST /api/playground/run` retorna `ok=True`, `mounted_files` corretos, `len(charts) >= 1` e `stdout` sem marcadores `__PRA_CHART_JSON__`/`__PRA_CHART_END__`; upload customizado de `RxPacketTrace.txt` lido em `/workspace/traces/RxPacketTrace.txt`; escrita em `/workspace/traces/hack.txt` falha com `ok=False`, `error_type='OSError'`; path traversal (`../etc/passwd`, `sub/file.txt`, `.hidden`) e >5 arquivos retornam `422`
  - [x] **Orientador Socrático Híbrido (`POST /api/exercises/{id}/tutor`)**: com `ollama_enabled=False` retorna `200`, `source="deterministic"`, `fallback_reason="disabled"`, `socratic_questions` preenchidas sem vazar `reference_solution`; módulo bloqueado (`m02-ex01`) retorna `403`; com servidor HTTP local efêmero (`/api/generate`), valida ausência de `reference_solution`, `solution_explanation` e `hidden_tests` no prompt enviado, retorna `source="ollama"` quando válido e realiza fallback automático para `source="deterministic"` em HTTP `500` (`fallback_reason="http_500"`) e timeout (`fallback_reason="timeout"`)
  - [x] **Health endpoint com Ollama**: `GET /api/health` inclui objeto `ollama` (`enabled=False`, `available=False` por padrão; `enabled=True`, `available=True` quando `/api/tags` responde `200`)
- **Comando executado (`2026-12-07T13:20:56Z`)**:
  ```bash
  /none/EstudosPython/backend/.venv/bin/pytest /none/EstudosPython/backend/tests/test_enhancements.py -v
  ```
- **Saída observada**:
  ```text
  collected 5 items

  backend/tests/test_enhancements.py::test_multi_profile_crud_isolation_and_cascade_delete PASSED [ 20%]
  backend/tests/test_enhancements.py::test_playground_all_4_templates_real_docker PASSED [ 40%]
  backend/tests/test_enhancements.py::test_playground_custom_trace_readonly_and_path_traversal_validation PASSED [ 60%]
  backend/tests/test_enhancements.py::test_socratic_tutor_deterministic_locked_and_ollama_hybrid PASSED [ 80%]
  backend/tests/test_enhancements.py::test_health_includes_ollama_status PASSED [100%]

  ========================= 5 passed, 1 warning in 9.97s =========================
  ```

---

## 6. E2E Paralelo das 88 Soluções (`pytest-xdist -n auto`) & Comparativo de Performance

- **Arquivo de teste**: [`backend/tests/test_all_solutions_e2e.py`](file:///none/EstudosPython/backend/tests/test_all_solutions_e2e.py)
- **Cobertura por módulo (`DockerSandboxRunner` real: `reference_solution` passa 100% em todos os testes públicos e ocultos e `starter_code` falha)**:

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

- **Comparativo de Desempenho (Execução Sequencial vs. Paralela `pytest-xdist 3.8.0`)**:
  - **Sequencial (pré-`xdist`)**:
    - Fase 6 inicial (`116` itens completos em série): **`169.00s (0:02:49)`**
    - Pós-hardening (`118` itens completos em série): **`194.47s (0:03:14)`**
  - **Paralela (`pytest-xdist -n auto`, `16` vCPUs / `16` workers `gw0..gw15`) em `2026-12-07T13:22:18Z`**:
    - Suíte não-E2E em série (`34 passed`, inclui `test_enhancements.py`): **`22.03s`**
    - Suíte E2E das 88 soluções (`89 passed`, 176 execuções Docker): **`29.53s`** (~**5.7x–6.5x** de ganho de velocidade no E2E!)
    - Pipeline completo `./scripts/verify_all.sh` (Docker check + Frontend build + `34` não-E2E + `89` E2E): **~58s** (`13:21:20Z` → `13:22:18Z`)
- **Containers residuais `docker ps -a --filter name=pra-run-`**: **`0`** (limpeza 100%).

---

## 7. Build e Typecheck Frontend (`pnpm`)

- **Critérios verificados**:
  - [x] `pnpm exec tsc --noEmit` (zero erros TypeScript)
  - [x] `pnpm build` (gera `frontend/dist/` com `dist/index.html` e assets)
- **Saída observada em `./scripts/verify_all.sh` (`2026-12-07T13:21:28Z`)**:
  ```text
  $ vite build
  vite v6.4.6 building for production...
  ✓ 1834 modules transformed.
  dist/index.html                                         0.71 kB │ gzip:   0.37 kB
  dist/assets/index-DSZEV5y0.css                         83.72 kB │ gzip:  16.70 kB
  dist/assets/react-vendor-0sAQ2qd7.js                   51.49 kB │ gzip:  18.11 kB
  dist/assets/markdown-katex-CJLiLAw5.js                397.81 kB │ gzip: 120.12 kB
  dist/assets/codemirror-KgZQIQEJ.js                    423.88 kB │ gzip: 143.03 kB
  dist/assets/index-DU5C-DYX.js                         440.00 kB │ gzip: 121.90 kB
  ✓ built in 2.38s
  ```

---

## 8. Registro de Verificação Global (`/none/EstudosPython/scripts/verify_all.sh`)

- **Data / Commit**: `2026-12-07T13:21:20Z` -> `2026-12-07T13:22:18Z` | Commit `e172eac` | Host `16` vCPUs (`nproc=16`)
- **Comando executado**:
  ```bash
  /none/EstudosPython/scripts/verify_all.sh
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
  ✓ 1834 modules transformed.
  ✓ built in 2.38s
  [PASS] Frontend typecheck e build concluídos sem erros.

  ============================================================
  [verify_all] 3/3 Executando suíte pytest completa do Backend
  ============================================================
  collected 34 items
  ...
  ======================== 34 passed, 1 warning in 22.03s ========================
  created: 16/16 workers
  16 workers [89 items]
  ...
  ======================= 89 passed, 17 warnings in 29.53s =======================
  [PASS] Suíte pytest completa aprovada.

  [verify_all] TODAS AS VERIFICAÇÕES CONCLUÍDAS COM SUCESSO.
  ```

---

## 9. Auditoria QA & Status de Resolução

1. **Vazamento de `nonce` via introspecção de stack frame (`sandbox/runner_harness.py`) — `Resolvido e Validado`**:
   - **Correção aplicada**: `sandbox/runner_harness.py` passou a separar o Processo Pai Confiável (com `prctl(PR_SET_DUMPABLE, 0)` e `nonce` exclusivo) do Processo Filho `--worker` (comunicação via `os.pipe()` + `selectors`), com reconstrução da imagem `pra-python-sandbox:latest`.
   - **Validação**: [`test_nonce_unreadable_via_frames_gc_and_proc_mem_in_docker_and_bwrap`](file:///none/EstudosPython/backend/tests/test_sandbox_security.py#L291-L360) (`PASSED` em `DockerSandboxRunner` e `BwrapSandboxRunner` — `sys._getframe()`, `gc.get_objects()`, `/proc/<ppid>/mem` e `/proc/<ppid>/environ` todos bloqueados/limpos) + revalidação completa das 88 soluções E2E em paralelo (`89 passed in 29.53s`).
2. **Permissão do diretório `/workspace` no fallback `BwrapSandboxRunner` (`backend/app/services/sandbox_runner.py`) — `Resolvido e Validado`**:
   - **Correção aplicada**: `BwrapSandboxRunner` passou a montar `/workspace` com `--ro-bind` sobre diretório `0o555`.
   - **Validação**: [`test_bwrap_workspace_readonly_blocks_hack_file`](file:///none/EstudosPython/backend/tests/test_sandbox_security.py#L363-L398) (`PASSED` — tentativa de escrita em `/workspace/hack.txt` bloqueada com `PermissionError`/`OSError`).
3. **Aviso informativo (`httpx` / `starlette.testclient`)**:
   - `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead.` (informativo apenas, sem impacto funcional).
