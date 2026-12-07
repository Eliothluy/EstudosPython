# PROJECT_STATUS — Python Research Academy

## Estado Atual

- **Fase Atual**: **Fases 1 a 7 + Melhorias v1.1 (Playground NS-3, Multi-Perfil, `pytest-xdist`, Tutor Híbrido Ollama, Gráficos SVG)** (`[x] Concluído`)
- **Próxima Etapa**: **Operação / Evolução Contínua** (Pronto para uso acadêmico em pesquisa)
- **Diretório do Workspace**: `/none/EstudosPython`
- **Branch Git**: `main` (commit baseline `e172eac` + melhorias em curso para commit final)

---

## Ambiente Verificado

Resultados coletados diretamente no ambiente Linux em `2026-12-06`:

| Ferramenta / Runtime | Status | Versão / Caminho Verificado |
| :--- | :--- | :--- |
| **Python (Sistema)** | Disponível | `Python 3.14.4` (`/usr/bin/python3`) |
| **Python 3.12 (Alvo Backend/Sandbox)** | Disponível via `uv` | `cpython-3.12.13` (`/home/eliothluy/.local/share/uv/python/cpython-3.12.13-linux-x86_64-gnu/bin/python3.12`) |
| **uv** | Disponível | `uv 0.10.10` (`/home/eliothluy/.local/bin/uv`) |
| **Node.js** | Disponível | `v24.12.0` |
| **pnpm** | Disponível | `11.21.0` (`/home/eliothluy/.nvm/versions/node/v24.12.0/bin/pnpm`) |
| **npm** | Disponível | `11.7.0` (`/home/eliothluy/.nvm/versions/node/v24.12.0/bin/npm`) |
| **Docker Engine** | Disponível e ativo | `Docker version 29.8.2` (daemon ativo, ServerVersion `29.8.2`) |
| **Bubblewrap (`bwrap`)** | Disponível (fallback) | `bubblewrap 0.11.1` (`/usr/bin/bwrap`) |
| **SQLite CLI** | Disponível | `3.46.1` (`/usr/bin/sqlite3`) |

---

## Resumo das Entregas por Fase

| Fase | Descrição | Status |
| :--- | :--- | :--- |
| **Fase 1** | Planejamento e Fundação Documental (`.gitignore`, `ARCHITECTURE.md`, `DECISIONS.md`, `TASKS.md`, status docs, `Makefile`, `scripts/`) | `[x] Concluído` |
| **Fase 2** | Backend Core + SQLite WAL (8 tabelas) + Docker Sandbox (`pra-python-sandbox:latest`) + `runner_harness.py` + Fallback `bwrap` + Design System Frontend | `[x] Concluído` |
| **Fase 3** | Primeiro Ciclo Educacional (M1–M2 completos, Serviços de Submissão/Pedagogia/Gamificação, Endpoints REST e Workspace Frontend) | `[x] Concluído` |
| **Fase 4** | Conteúdo Educacional `mod_03`–`mod_08` (40 lições, 80 exercícios + 8 projetos + Auditoria Open RAN + KaTeX AST) | `[x] Concluído` |
| **Fase 5** | Frontend SPA Completo (`Dashboard`, `Roadmap`, `Achievements`, `HistoryBackup`, `ModuleDetail`, `ExerciseWorkspace`) | `[x] Concluído` |
| **Fase 6** | QA, Hardening (`runner_harness` pai/worker + `PR_SET_DUMPABLE=0` + `bwrap` RO), Suíte Pytest (`118` testes) e Smoke Test HTTP | `[x] Concluído` |
| **Fase 7** | Documentação (`README.md`, `ARCHITECTURE.md`, `DECISIONS.md` ADR-007/008, `TEST_REPORT.md`) e Verificação Global (`verify_all.sh`) | `[x] Concluído` |
| **Melhorias v1.1** | Laboratório NS-3/5G-LENA (`/playground` + `/workspace/traces:ro`), Multi-Perfil (`X-User-Id`), `pytest-xdist` (`-n auto`), Tutor Socrático Híbrido (Ollama opcional + offline) e Gráficos SVG Acessíveis (`ResearchCharts.tsx`) | `[x] Concluído` |
| **Expansão Módulo 0** | **Módulo 0 — Python para Iniciantes** (`mod_00`: 10 unidades, 40 exercícios + `m00-proj`, `execution_mode="script"` com `print()`/`input()`, 10 conceitos `py0_*`, Tutor Iniciante linha a linha, UI `Desafio`/unidades e regra de *grandfathering*) | `[x] Concluído` |

---

## Métricas Finais Verificadas

- **Módulos / Lições**: `9` módulos (`mod_00`–`mod_08`), `50` lições (`10` unidades em M0 + `5` por módulo em M1–M8), `139` exemplos executáveis (`19` em M0 + `120` em M1–M8), `69` conceitos em `content/concepts.json`, `4` templates científicos no Playground.
- **Exercícios e Projetos**: `120` exercícios (`40` em M0 + `10/módulo` em M1–M8) + `9` projetos práticos finais = **`129` avaliações práticas** (`5.975 XP` base + `1.025 XP` bônus de conquistas).
- **Gamificação**: `12` níveis progressivos, `18` conquistas, multi-perfil isolado via `X-User-Id`, anti-duplicação via `UNIQUE` em `xp_ledger`, `0 XP` por leitura de lição, desbloqueio por mérito (`>= 28/40` M0→M1 com *grandfathering* + `>= 7/10` M1→M8), solução protegida (`>= 3` falhas ou aprovação).
- **Qualidade & Segurança**: `169/169` testes `pytest` aprovados (`39` suíte não-E2E em `24.17s` + `130` E2E paralelos em `31.90s` via `pytest-xdist`), `tsc --noEmit` e `vite build` com `0` erros (`1834` módulos em `2.32s`), `0` containers `pra-run-*` residuais.
