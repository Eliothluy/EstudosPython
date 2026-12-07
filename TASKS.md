# TASKS — Plano Mestre de Execução (Fases 1 a 7)

Coordenação de entregas do projeto **Python Research Academy** distribuída entre os **9 agentes oficiais**.

> Legenda de status: `[x] Concluído` | `[~] Em andamento` | `[ ] Pendente`

---

## Mapa Oficial dos 9 Agentes

| # | Agente | Escopo Principal |
| :-: | :--- | :--- |
| **1** | **Arquiteto de Software** | Arquitetura geral, DDL SQLite WAL, contratos REST/JSON, ADRs, documentos de status, `Makefile`, scripts base |
| **2** | **Especialista em UX/UI** | Design system acadêmico dark/light, layout SPA React 19 + TypeScript + Vite + pnpm, Dashboard, Roadmap, CodeMirror 6 e KaTeX |
| **3** | **Especialista em Conteúdo Python** | `content/concepts.json`, estrutura didática e lições (`lessons[]`, mínimo 4 por módulo) para `mod_01`..`mod_07` |
| **4** | **Especialista em Exercícios e Avaliação** | `exercises.json` e `project.json` (`m0X-ex01..10`, `m0X-proj`), casos `public_tests[]`, `hidden_tests[]`, 3 níveis de dicas e `reference_solution` |
| **5** | **Engenheiro Backend** | `backend/pyproject.toml`, `config.py`, `database.py` (8 tabelas SQLite WAL), `content_loader.py`, `backup_service.py` e routers REST `/api/*` |
| **6** | **Engenheiro de Execução Python** | `sandbox/Dockerfile` (`pra-python-sandbox:latest`), `sandbox/runner_harness.py` e `backend/app/services/sandbox_runner.py` (Docker + `bwrap` + `nonce`) |
| **7** | **Especialista em Gamificação** | `content/levels.json` (12 níveis), `content/achievements.json` (16 conquistas) e `backend/app/services/gamification.py` |
| **8** | **QA e Testes** | Suíte `backend/tests/` (`conftest.py`, `test_content_schema.py`, `test_sandbox_security.py`, `test_gamification.py`, `test_api_integration.py`, `test_all_solutions_e2e.py`) e `TEST_REPORT.md` |
| **9** | **Especialista em Pesquisa e Open RAN** | Conteúdo avançado e realismo científico de `mod_07` (RL) e `mod_08` (5G/6G, Open RAN, Near-RT/Non-RT RIC, xApps/rApps, E2SM-KPM, traces NS-3 5G-LENA, slicing) |

---

## FASE 1 — Planejamento e Fundação Documental `[x] Concluído`

**Agente atribuído**: Agente 1 (Arquiteto de Software)

- [x] Atualizar `.gitignore` preservando regras Python e ignorando `.venv/`, `backend/.venv/`, `frontend/node_modules/`, `frontend/dist/`, `data/*.db*`, `data/backups/`, `.pytest_cache/`, `.DS_Store`, `*.log`.
- [x] Criar `ARCHITECTURE.md` (visão geral, diagrama Mermaid `flowchart TD`, estrutura de diretórios, currículo oficial `mod_01`..`mod_08`, DDL das 8 tabelas SQLite WAL, contratos JSON, contratos REST e regras Docker/Bwrap).
- [x] Criar `DECISIONS.md` com ADRs `ADR-001` a `ADR-006`.
- [x] Criar `TASKS.md`, `PROJECT_STATUS.md`, `CONTENT_STATUS.md` e `TEST_REPORT.md` alinhados ao contrato oficial.
- [x] Criar `Makefile` com alvos `setup`, `sandbox-build`, `dev-backend`, `dev-frontend`, `build-frontend`, `test`, `test-e2e`, `verify-all` (usando `pra-python-sandbox:latest`, `pnpm` e `test_all_solutions_e2e.py`).
- [x] Criar `scripts/dev.sh` e `scripts/verify_all.sh` executáveis (`chmod +x`) e validar sintaxe (`bash -n`, `make -n`).

**Critérios de Conclusão (Fase 1)**:
1. Todos os 10 artefatos da Fase 1 validados e consistentes com o currículo, XP, banco e contratos REST travados.
2. Scripts aprovados em `bash -n` e `Makefile` aprovado em `make -n`.
3. `PROJECT_STATUS.md` atualizado e pronto para iniciar a Fase 2.

---

## FASE 2 — Infraestrutura Backend, Banco SQLite WAL e Sandbox Docker/Bwrap `[x] Concluído`

**Agentes atribuídos**: Agente 5 (Engenheiro Backend) + Agente 6 (Engenheiro de Execução Python) + Agente 7 + Agente 2

- [x] **Agente 5**: Criar `backend/pyproject.toml` (Python 3.12, FastAPI, Uvicorn, Pydantic v2, pytest, httpx) e configurar `backend/.venv`.
- [x] **Agente 5**: Implementar `backend/app/config.py` e `backend/app/db/database.py` com pragmas WAL (`WAL`, `foreign_keys=ON`, `busy_timeout=5000`), criação idempotente das 8 tabelas exatas e seed do usuário padrão.
- [x] **Agente 5**: Definir schemas Pydantic v2 em `backend/app/models/` espelhando os contratos de `ARCHITECTURE.md`.
- [x] **Agente 6**: Criar `sandbox/Dockerfile` (`python:3.12-slim`, usuário não-root `10001:10001`, stack científica NumPy/SciPy/Pandas/Scikit-Learn/PyTorch CPU).
- [x] **Agente 6**: Implementar `sandbox/runner_harness.py` (leitura única de `stdin`, isolamento de `nonce`, captura de `stdout`/`stderr`, execução de `public_tests` e `hidden_tests`, `SIGALRM`).
- [x] **Agente 6**: Implementar `backend/app/services/sandbox_runner.py` com `pra-python-sandbox:latest`, flags obrigatórias (`--network none --read-only --cap-drop ALL --security-opt no-new-privileges:true --user 10001:10001 --pids-limit 64`, `THREADS=1`), `docker rm -f` no timeout e fallback `bwrap`.
- [x] **Agente 6**: Construir e validar a imagem `pra-python-sandbox:latest`.
- [x] **Agente 7**: Criar `content/levels.json` (12 níveis) e `content/achievements.json` (16 conquistas).
- [x] **Agente 2**: Criar Design System, cliente REST e shell SPA em `frontend/`.

**Critérios de Conclusão (Fase 2)**:
1. `data/academy.db` inicializado em modo `wal` com as 8 tabelas e constraints ativas.
2. Imagem `pra-python-sandbox:latest` construída e executando código científico não-root com validação por `nonce`.
3. Fallback `bwrap` funcional quando Docker estiver indisponível.

---

## FASE 3 — Primeiro Ciclo Educacional (M1–M2, Submissão, Pedagogia, Gamificação e Workspace) `[x] Concluído`

**Agentes atribuídos**: Agente 3, Agente 4, Agente 5, Agente 7, Agente 2, Agente 9

- [x] **Agente 5 & 7**: Implementar `content_loader.py`, `gamification.py`, `pedagogy.py`, `submission_service.py`, `backup_service.py` e todos os 22 endpoints REST (`/api/health`, `/api/profile`, `/api/dashboard`, `/api/roadmap`, `/api/modules/*`, `/api/exercises/*`, `/api/gamification/overview`, `/api/submissions*`, `/api/backup/*`).
- [x] **Agente 3 & 4**: Produzir integralmente `mod_01` (`mod-01-python-fundamentals`) e `mod_02` (`mod-02-oop`) com 5 lições cada, 20 exercícios (2/2/2/2/2) e 2 projetos (`m01-proj` 150 XP, `m02-proj` 175 XP).
- [x] **Agente 9**: Auditar cientificamente `mod_01` e `mod_02` (corrigindo escapes KaTeX, limites O-RAN Near-RT RIC e trace 5G-LENA `RxPacketTrace.txt`).
- [x] **Agente 2**: Alinhar `types.ts`/`client.ts` e implementar `PedagogicalFeedback.tsx`, `ModuleDetailPage.tsx` e `ExerciseWorkspacePage.tsx`.
- [x] **Verificação Real**: 22/22 `reference_solution` PASS e 22/22 `starter_code` FAIL no `DockerSandboxRunner`, fluxo API completo aprovado (`PHASE_3_E2E_API_DOCKER_OK`).

---

## FASE 4 — Expansão Educacional (`mod_03` a `mod_08` + Auditoria Open RAN) `[x] Concluído`

**Agentes atribuídos**: Agente 3 (Conteúdo Python) + Agente 4 (Exercícios e Avaliação) + Agente 9 (Pesquisa e Open RAN)

- [x] **Agente 5 & 9**: `content/concepts.json` com 59 conceitos científicos e Open RAN/RL + fórmulas KaTeX.
- [x] **Agente 3 & 4**: Produzidos **`mod_03`–`mod_08`** (5 lições cada, 60 exercícios 2/2/2/2/2, 6 projetos `200–300 XP`), totalizando **8 módulos, 40 lições, 80 exercícios e 8 projetos (4815 XP base)**.
- [x] **Agente 9**: Auditoria científica, 3GPP/O-RAN e AST KaTeX em `mod_03..mod_08` (1985 expressões matemáticas KaTeX validadas com 0 erros e 44/44 soluções revalidadas no Docker).

---

## FASE 5 — Gamificação Completa e Frontend SPA Completo `[x] Concluído`

**Agentes atribuídos**: Agente 7 (Gamificação) + Agente 2 (UX/UI)

- [x] **Agente 7**: `content/levels.json` (12 níveis), `content/achievements.json` (16 conquistas) e `gamification.py` com dados 100% SQLite.
- [x] **Agente 2**: `DashboardPage.tsx`, `RoadmapPage.tsx`, `AchievementsPage.tsx`, `HistoryBackupPage.tsx`, `ModuleDetailPage.tsx` e `ExerciseWorkspacePage.tsx` consumindo 100% API REST real, com `tsc --noEmit` e `pnpm build` aprovados (`0` erros).

---

## FASE 6 — QA, Segurança, Testes E2E das 88 Soluções e Smoke Test HTTP `[x] Concluído`

**Agentes atribuídos**: Agente 8 (QA e Testes) + Agente 6 (Execução Python)

- [x] Implementar suíte completa em `backend/tests/`:
  - `conftest.py` (fixtures de banco WAL temporário, app FastAPI e cliente HTTP).
  - `test_content_schema.py` (validação dos JSONs globais e dos 8 módulos, `88` itens, distribuição 2/2/2/2/2, conceitos, `lessons >= 4`).
  - `test_sandbox_security.py` (bloqueio de rede, read-only Docker e bwrap, UID `10001`, `--pids-limit 64`, fork bomb, spoof de nonce no stdout, isolamento de `nonce` via processo pai/worker + `PR_SET_DUMPABLE=0`, timeout com `docker rm -f`, `THREADS=1`, fallback `bwrap`).
  - `test_gamification.py` (`lesson_reads` dá `0 XP`, anti-duplicação `xp_ledger`, 12 níveis, 16 conquistas, desbloqueio `7/10`, maestria `8/10 + projeto`, trava de gabarito `< 3` falhas).
  - `test_api_integration.py` (todos endpoints REST, export/restore JSON/DB, rejeição `422` de checksum adulterado e snapshots).
  - `test_all_solutions_e2e.py` (execução real das **88** `reference_solution` PASS e **88** `starter_code` FAIL contra o sandbox Docker).
- [x] Executar smoke test HTTP real servindo `frontend/dist` (`SMOKE_HTTP_DIST_OK`).
- [x] Preencher `TEST_REPORT.md` com evidências reais observadas (`118 passed, 0 failed, 0 skipped`).

---

## FASE 7 — Documentação e Entrega Final `[x] Concluído`

**Agentes atribuídos**: Agente 1 (Arquiteto de Software) + Orquestrador

- [x] Atualizar `README.md` com instruções completas de instalação, build do sandbox, execução, testes, arquitetura e manutenção.
- [x] Atualizar `README.md`, `ARCHITECTURE.md` e `DECISIONS.md` (`ADR-007`, `ADR-008`) refletindo arquitetura final, hardening e as 5 melhorias v1.1.
- [x] Atualizar `PROJECT_STATUS.md`, `CONTENT_STATUS.md`, `TASKS.md` e `TEST_REPORT.md`.
- [x] Executar `./scripts/verify_all.sh` com exit code `0`.

---

## MELHORIAS v1.1 — Laboratório NS-3, Multi-Perfil, `pytest-xdist`, Tutor Híbrido e Gráficos `[x] Concluído`

**Agentes atribuídos**: Agente 6, Agente 5, Agente 2, Agente 8, Agente 1

- [x] **Agente 6**: Estender `sandbox_runner.py` com `extra_ro_files` (`/workspace/traces:ro` no Docker e `--ro-bind` no `bwrap`), implementar `playground_service.py` (4 templates + extração `__PRA_CHART_JSON__`) e `routers/playground.py`.
- [x] **Agente 5**: Adicionar `pytest-xdist`, paralelizar `test_all_solutions_e2e.py -n auto` em `Makefile` e `scripts/verify_all.sh`, implementar CRUD multi-perfil (`GET/POST/DELETE /api/profiles` + `deps.py` `X-User-Id`), e `generate_socratic_guidance` híbrido (Ollama local opcional `PRA_OLLAMA_ENABLED` + fallback determinístico offline) em `POST /api/exercises/{id}/tutor`.
- [x] **Agente 2**: Criar `ResearchCharts.tsx` (ECDF, TrainingCurve, Pareto, MetricBar + tabela semântica toggle), `PlaygroundPage.tsx` (`/playground`), gerenciador multi-perfil `<dialog>` em `Layout.tsx`, painel `SocraticTutorPanel` em `PedagogicalFeedback.tsx`/`ExerciseWorkspacePage.tsx`, e gráficos reais em `DashboardPage.tsx` e `AchievementsPage.tsx`.
- [x] **Agente 8**: Criar `test_enhancements.py` (`5 passed`), executar `./scripts/verify_all.sh` completo (`123 passed` com E2E em `29.53s`) e atualizar `TEST_REPORT.md`.
