# ARCHITECTURE — Python Research Academy

Documento de referência arquitetural da plataforma **Python Research Academy**, uma academia interativa local-first para formação em Python científico, computação numérica, estatística, Machine Learning, Deep Learning, Reinforcement Learning e aplicações em **5G/6G, Open RAN e NS-3**, com execução isolada de código em sandbox efêmero.

---

## 1. Visão Geral Arquitetural

A plataforma adota uma arquitetura desacoplada em quatro camadas locais de baixa latência:

| Camada | Stack Principal | Responsabilidades |
| :--- | :--- | :--- |
| **Frontend (SPA)** | React 19 + TypeScript + Vite + pnpm + CodeMirror 6 + KaTeX | Workspace interativo de estudos, roadmap dos 8 módulos, editor Python com CodeMirror 6, renderização de lições Markdown + equações KaTeX, painel de gamificação (12 níveis e 16 conquistas) e gerenciamento de snapshots/backups. |
| **Backend (API & Engine)** | Python 3.12 + FastAPI + Uvicorn + Pydantic v2 | Orquestração REST, carregamento e validação estrita dos arquivos JSON em `content/`, motor de gamificação idempotente, persistência SQLite WAL, backup/restore e execução isolada via `sandbox_runner.py`. |
| **Persistência Local** | SQLite 3 em modo WAL (`journal_mode=WAL`) | Armazenamento ACID de perfil (`users`), progresso (`exercise_progress`), submissões (`submissions`), razão de XP (`xp_ledger`), conquistas (`user_achievements`), leituras (`lesson_reads`), proficiência conceitual (`concept_mastery`) e auditoria de backups (`backups_log`). |
| **Sandbox de Execução** | Docker efêmero não-root (`pra-python-sandbox:latest`) + fallback `bwrap` | Execução isolada de código submetido pelo usuário sem acesso à rede, sistema de arquivos somente leitura, sem capabilities Linux, com payload de testes via `stdin` e autenticação por `nonce` criptográfico. |

### Princípios Arquiteturais

1. **Aprendizagem Demonstrada**: Leitura de lições (`lesson_reads`) registra progresso didático de leitura, mas **NÃO concede XP nem desbloqueia módulos (`0 XP`)**. XP, níveis, conquistas e desbloqueio de módulos são obtidos exclusivamente por código aprovado em testes automatizados (`exercise`, `project`) e conquistas derivadas (`achievement`).
2. **Isolamento por Padrão (Zero Trust)**: Código Python submetido nunca é executado via `exec()` no processo FastAPI. Toda execução ocorre em container Docker descartável (`pra-python-sandbox:latest`) ou fallback `bwrap` com `runner_harness.py`.
3. **Sigilo e Liberação Condicional de Gabarito**: `reference_solution` e `hidden_tests` nunca são enviados no payload padrão de `GET /api/exercises/{exercise_id}`. O endpoint `GET /api/exercises/{exercise_id}/solution` libera a solução de referência somente quando `status == "passed"` ou `failed_attempts_count >= 3` (retornando `403 Forbidden` caso contrário).
4. **Fonte Única de Verdade Contábil**: O XP total do pesquisador é a soma determinística da tabela `xp_ledger`, protegida por constraint `UNIQUE (user_id, source_type, source_id)`.

---

## 2. Diagrama de Componentes e Fluxo de Execução Isolada

```mermaid
flowchart TD
    UI["Frontend SPA (React 19 + TypeScript + CodeMirror 6 + KaTeX)"]
    API["Backend FastAPI (Uvicorn + Pydantic v2 + serve frontend/dist em producao)"]
    Content["Content Engine (levels.json, achievements.json, concepts.json, mod_01..mod_08)"]
    DB["SQLite WAL Database (data/academy.db - 8 tabelas)"]
    BackupDir["Backups & Snapshots (data/backups/*.db + export/restore JSON + SHA-256)"]
    Runner["sandbox_runner.py (gera nonce 256-bit, grava solution.py 0444, monta :ro)"]
    DockerCheck{"Docker Daemon disponivel?"}
    DockerBox["Docker Container Efemero pra-python-sandbox:latest (network=none, read-only, cap-drop=ALL, uid=10001, pids=64, /workspace/solution.py:ro, THREADS=1)"]
    BwrapBox["Bubblewrap Fallback bwrap (unshare-all, unshare-net, --ro-bind /workspace, rlimits, THREADS=1)"]
    Supervisor["Harness Supervisor (runner_harness.py: prctl PR_SET_DUMPABLE=0, retem nonce, os.pipe + selectors)"]
    Worker["Harness Worker (--worker write_fd: sem nonce, le /workspace/solution.py:ro, exec + SIGALRM)"]
    Verify["Validador de Nonce e Parser JSON (detecta spoofing de marcadores ou timeout)"]
    Gamify["Gamification Engine (xp_ledger UNIQUE, 12 niveis, 16 conquistas, concept_mastery, unlock >=7/10)"]

    UI -->|"REST JSON /api/*"| API
    API -->|"Carrega e valida JSON"| Content
    API -->|"Transacoes ACID"| DB
    API -->|"Export DB/JSON, Restore, Snapshots"| BackupDir
    API -->|"Run ou Submit"| Runner
    Runner --> DockerCheck
    DockerCheck -->|"Sim (Padrao)"| DockerBox
    DockerCheck -->|"Nao (Fallback)"| BwrapBox
    DockerBox -->|"stdin JSON (nonce + tests + timeout)"| Supervisor
    BwrapBox -->|"stdin JSON (nonce + tests + timeout)"| Supervisor
    Supervisor -->|"pipe write_fd + stdin tests (SEM nonce)"| Worker
    Worker -->|"JSON resultado via pipe exclusivo"| Supervisor
    Supervisor -->|"stdout delimitado por __PRA_RESULT_NONCE__"| Verify
    Verify -->|"Resultado validado"| API
    API -->|"Atualiza progresso e XP se passed"| Gamify
    Gamify -->|"Persiste xp_ledger e conquistas"| DB
    API -->|"SubmissionResponse + estado atualizado"| UI
```

---

## 3. Estrutura de Diretórios

```text
EstudosPython/
├── README.md                       # Guia completo de setup, execução, segurança, testes e manutenção
├── ARCHITECTURE.md                 # Arquitetura, DDL SQLite, contratos REST e schemas JSON
├── DECISIONS.md                    # Architectural Decision Records (ADR-001 .. ADR-007)
├── TASKS.md                        # Plano mestre das Fases 1..7 com os 9 agentes atribuídos
├── PROJECT_STATUS.md               # Estado do projeto, ambiente verificado e handoff de fase
├── CONTENT_STATUS.md               # Matriz dos 8 módulos (80 exercícios + 8 projetos = 88 itens)
├── TEST_REPORT.md                  # Relatório estruturado de evidências de QA e E2E
├── Makefile                        # Alvos: setup, sandbox-build, dev-*, build-frontend, test, test-e2e, verify-all
├── .gitignore
├── scripts/
│   ├── dev.sh                      # Sobe backend uvicorn (8000) e frontend vite (5173) com trap limpo
│   └── verify_all.sh               # Verifica pra-python-sandbox:latest, pnpm typecheck+build e pytest
├── sandbox/
│   ├── Dockerfile                  # Imagem python:3.12-slim não-root (10001:10001) + stack científica/ML/DL
│   └── runner_harness.py           # Isolamento supervisor-worker (PR_SET_DUMPABLE=0, pipe + selectors, nonce)
├── content/
│   ├── levels.json                 # 12 níveis progressivos (Lv.1=0 .. Lv.12=4700 XP)
│   ├── achievements.json           # 16 conquistas oficiais
│   ├── concepts.json               # Taxonomia de 59 conceitos científicos e fórmulas KaTeX
│   └── modules/
│       ├── mod_01/                 # mod-01-python-fundamentals: Programação Python (5 lições)
│       │   ├── module.json
│       │   ├── exercises.json
│       │   └── project.json
│       ├── mod_02/                 # mod-02-oop: Programação Orientada a Objetos
│       ├── mod_03/                 # mod-03-scientific-computing: Computação Científica
│       ├── mod_04/                 # mod-04-statistics-data-analysis: Estatística e Análise de Dados
│       ├── mod_05/                 # mod-05-machine-learning: Machine Learning
│       ├── mod_06/                 # mod-06-deep-learning: Deep Learning
│       ├── mod_07/                 # mod-07-reinforcement-learning: Reinforcement Learning
│       └── mod_08/                 # mod-08-oran-5g-6g-ns3: Aplicações em 5G/6G, Open RAN e NS-3
├── backend/
│   ├── pyproject.toml
│   ├── app/
│   │   ├── main.py                 # App FastAPI, lifespan, CORS localhost, routers, SPA fallback frontend/dist
│   │   ├── config.py               # Settings Pydantic (variáveis PRA_*, paths, limites, imagem Docker)
│   │   ├── db/
│   │   │   ├── database.py         # SQLite WAL, init DDL idempotente das 8 tabelas, seed usuário padrão
│   │   │   └── repositories.py     # Queries parametrizadas e helpers transacionais
│   │   ├── models/
│   │   │   ├── api.py              # Contratos Pydantic v2 de Request/Response da API REST
│   │   │   └── content.py          # Validadores Pydantic v2 dos schemas JSON em content/
│   │   ├── routers/                # health, dashboard, modules, exercises, gamification, backup
│   │   └── services/
│   │       ├── content_loader.py   # Carregamento, indexação e validação de schemas em content/
│   │       ├── sandbox_runner.py   # Docker (pra-python-sandbox:latest) + fallback bwrap + parser nonce
│   │       ├── submission_service.py # Orquestração de dry-run e submit no sandbox + persistência
│   │       ├── pedagogy.py         # Feedback pedagógico contextualizado por falhas/conceitos
│   │       ├── gamification.py     # xp_ledger UNIQUE, 12 níveis, 16 conquistas, concept_mastery, unlock >=7/10
│   │       └── backup_service.py   # Export/restore DB e JSON, snapshots via sqlite3.Connection.backup() + SHA-256
│   └── tests/
│       ├── conftest.py
│       ├── test_content_schema.py
│       ├── test_sandbox_security.py
│       ├── test_gamification.py
│       ├── test_api_integration.py
│       └── test_all_solutions_e2e.py
├── frontend/
│   ├── package.json
│   ├── pnpm-lock.yaml
│   ├── pnpm-workspace.yaml
│   ├── tsconfig.json
│   ├── vite.config.ts              # Proxy /api -> http://127.0.0.1:8000
│   └── src/
│       ├── api/                    # Cliente TypeScript e tipos para todos os endpoints REST
│       ├── components/             # Layout, CodeEditor (CodeMirror 6), MarkdownView (KaTeX), Feedback, Dialogs
│       ├── pages/                  # Dashboard, Roadmap, ModuleDetail, ExerciseWorkspace, Achievements, HistoryBackup
│       ├── styles/                 # tokens.css, global.css, components.css
│       └── utils/                  # formatters.ts, useDocumentTitle.ts
└── data/
    ├── academy.db                  # Banco SQLite WAL (ignorado no git)
    └── backups/                    # Snapshots .db locais (ignorado no git)
```

---

## 4. Currículo Oficial dos 8 Módulos e Regras de XP/Progressão

### 4.1 Grade Curricular Oficial (80 Exercícios + 8 Projetos = 88 Soluções)

| Pasta | `module.json` `id` | `order` | Título Oficial | Escopo Técnico | Exercícios | Projeto (`m0X-proj`) |
| :--- | :--- | :---: | :--- | :--- | :---: | :---: |
| `mod_01` | `mod-01-python-fundamentals` | 1 | **Programação Python** | Sintaxe, tipos, coleções, funções, arquivos, exceções, tipagem e modularidade | 10 | `m01-proj` (`150 XP`) |
| `mod_02` | `mod-02-oop` | 2 | **Programação Orientada a Objetos** | Classes, encapsulamento, herança, composição, protocolos/ABC, dunder methods, dataclasses | 10 | `m02-proj` (`175 XP`) |
| `mod_03` | `mod-03-scientific-computing` | 3 | **Computação Científica** | NumPy, SciPy, álgebra linear, broadcasting, integração e otimização numérica | 10 | `m03-proj` (`200 XP`) |
| `mod_04` | `mod-04-statistics-data-analysis` | 4 | **Estatística e Análise de Dados** | Pandas, distribuições, testes de hipótese, intervalos de confiança, métricas QoS/KPMs | 10 | `m04-proj` (`200 XP`) |
| `mod_05` | `mod-05-machine-learning` | 5 | **Machine Learning** | Scikit-Learn, validação cruzada, prevenção de data leakage, dados tabulares e séries | 10 | `m05-proj` (`225 XP`) |
| `mod_06` | `mod-06-deep-learning` | 6 | **Deep Learning** | PyTorch, autograd, MLP, Conv1d, LSTM e mecanismos de Attention | 10 | `m06-proj` (`250 XP`) |
| `mod_07` | `mod-07-reinforcement-learning` | 7 | **Reinforcement Learning** | MDP, equações de Bellman, UCB1, Q-Learning, SARSA, DQN e REINFORCE | 10 | `m07-proj` (`275 XP`) |
| `mod_08` | `mod-08-oran-5g-6g-ns3` | 8 | **Aplicações em 5G/6G, Open RAN e NS-3** | Near-RT/Non-RT RIC, xApps/rApps, E2SM-KPM, traces NS-3 5G-LENA e network slicing | 10 | `m08-proj` (`300 XP`) |

### 4.2 Tabela de XP, Níveis e Conquistas

- **Distribuição obrigatória por módulo** (`10` exercícios + `1` projeto):
  - `2 × very_easy`: `10 XP` cada (`20 XP`)
  - `2 × easy`: `20 XP` cada (`40 XP`)
  - `2 × intermediate`: `35 XP` cada (`70 XP`)
  - `2 × hard`: `50 XP` cada (`100 XP`)
  - `2 × advanced`: `75 XP` cada (`150 XP`)
  - `1 × project`: `150` a `300 XP` conforme módulo (`150, 175, 200, 200, 225, 250, 275, 300`)
  - Total por exercícios: `380 XP/módulo × 8 = 3040 XP`. Total por projetos: `1775 XP`. Soma base: `4815 XP`.
- **Leitura de lições (`lesson_reads`)**: concede **`0 XP`** e **NÃO** contribui para desbloqueio de módulo.
- **12 Níveis Progressivos (`content/levels.json`)**:
  - `Lv.1 = 0 XP`, `Lv.2 = 100 XP`, `Lv.3 = 250 XP`, `Lv.4 = 450 XP`, `Lv.5 = 750 XP`, `Lv.6 = 1150 XP`, `Lv.7 = 1650 XP`, `Lv.8 = 2250 XP`, `Lv.9 = 2950 XP`, `Lv.10 = 3650 XP`, `Lv.11 = 4250 XP`, `Lv.12 = 4700 XP`.
- **16 Conquistas (`content/achievements.json`)**: desbloqueadas por marcos práticos (exercícios concluídos, projetos, módulos dominados, conceitos, streaks de submissão e marcos de 5G/Open RAN).
- **Regras de Progressão do Módulo**:
  - `mod_01` inicia desbloqueado.
  - `mod_0k` (`k >= 2`) desbloqueia quando o aluno atinge **`>= 7` de `10`** exercícios regulares aprovados no `mod_0(k-1)` (`unlock_next_min_exercises: 7`).
  - Maestria completa do módulo exige **`>= 8` de `10`** exercícios aprovados **e** aprovação do projeto prático (`mastery_min_exercises: 8`, `require_project_for_mastery: true`).

---

## 5. Modelo de Dados SQLite WAL (8 Tabelas)

Toda conexão SQLite aberta pelo backend executa os pragmas:

```sql
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA foreign_keys = ON;
PRAGMA busy_timeout = 5000;
```

### DDL Completo

```sql
-- 1. Perfil do pesquisador
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    research_track TEXT NOT NULL DEFAULT '5G/6G & Open RAN Research',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- 2. Progresso por exercício/projeto e usuário
CREATE TABLE IF NOT EXISTS exercise_progress (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    exercise_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'not_started' CHECK (status IN ('not_started', 'in_progress', 'passed')),
    attempts_count INTEGER NOT NULL DEFAULT 0 CHECK (attempts_count >= 0),
    failed_attempts_count INTEGER NOT NULL DEFAULT 0 CHECK (failed_attempts_count >= 0),
    hints_unlocked INTEGER NOT NULL DEFAULT 0 CHECK (hints_unlocked >= 0 AND hints_unlocked <= 3),
    best_score REAL NOT NULL DEFAULT 0.0 CHECK (best_score >= 0.0 AND best_score <= 1.0),
    first_passed_at TEXT,
    last_code TEXT,
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (user_id, exercise_id)
);

-- 3. Histórico completo de submissões executadas no sandbox
CREATE TABLE IF NOT EXISTS submissions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    exercise_id TEXT NOT NULL,
    code TEXT NOT NULL,
    passed INTEGER NOT NULL CHECK (passed IN (0, 1)),
    score REAL NOT NULL DEFAULT 0.0 CHECK (score >= 0.0 AND score <= 1.0),
    public_passed INTEGER NOT NULL DEFAULT 0 CHECK (public_passed >= 0),
    public_total INTEGER NOT NULL DEFAULT 0 CHECK (public_total >= 0),
    hidden_passed INTEGER NOT NULL DEFAULT 0 CHECK (hidden_passed >= 0),
    hidden_total INTEGER NOT NULL DEFAULT 0 CHECK (hidden_total >= 0),
    stdout TEXT NOT NULL DEFAULT '',
    stderr TEXT NOT NULL DEFAULT '',
    error_type TEXT,
    execution_time_ms REAL NOT NULL DEFAULT 0.0 CHECK (execution_time_ms >= 0),
    timed_out INTEGER NOT NULL DEFAULT 0 CHECK (timed_out IN (0, 1)),
    sandbox_engine TEXT NOT NULL CHECK (sandbox_engine IN ('docker', 'bwrap')),
    feedback_json TEXT NOT NULL DEFAULT '{}',
    test_results_json TEXT NOT NULL DEFAULT '[]',
    xp_awarded INTEGER NOT NULL DEFAULT 0 CHECK (xp_awarded >= 0),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- 4. Razão contábil de XP com garantia física anti-duplicação
-- Nota: leitura de lições NÃO concede XP e NÃO entra nesta tabela.
CREATE TABLE IF NOT EXISTS xp_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    source_type TEXT NOT NULL CHECK (source_type IN ('exercise', 'project', 'achievement')),
    source_id TEXT NOT NULL,
    xp_amount INTEGER NOT NULL CHECK (xp_amount > 0),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (user_id, source_type, source_id)
);

-- 5. Conquistas desbloqueadas (dentre as 16 definidas)
CREATE TABLE IF NOT EXISTS user_achievements (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    achievement_id TEXT NOT NULL,
    unlocked_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (user_id, achievement_id)
);

-- 6. Registro informativo de lições lidas (0 XP, não desbloqueia módulo)
CREATE TABLE IF NOT EXISTS lesson_reads (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    module_id TEXT NOT NULL,
    lesson_id TEXT NOT NULL,
    read_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (user_id, module_id, lesson_id)
);

-- 7. Proficiência acumulada por conceito científico
CREATE TABLE IF NOT EXISTS concept_mastery (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    concept TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    failures INTEGER NOT NULL DEFAULT 0 CHECK (failures >= 0),
    passes INTEGER NOT NULL DEFAULT 0 CHECK (passes >= 0),
    last_attempt_at TEXT,
    PRIMARY KEY (user_id, concept)
);

-- 8. Registro de snapshots e backups locais
CREATE TABLE IF NOT EXISTS backups_log (
    id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    checksum_sha256 TEXT NOT NULL,
    size_bytes INTEGER NOT NULL CHECK (size_bytes >= 0),
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- Índices operacionais
CREATE INDEX IF NOT EXISTS idx_exercise_progress_user_status
    ON exercise_progress (user_id, status);
CREATE INDEX IF NOT EXISTS idx_submissions_user_exercise_created
    ON submissions (user_id, exercise_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_submissions_created
    ON submissions (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_xp_ledger_user
    ON xp_ledger (user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_lesson_reads_user_module
    ON lesson_reads (user_id, module_id);
```

---

## 6. Contratos de Schema JSON de Conteúdo

### 6.1 `module.json` (`content/modules/mod_01..mod_08/module.json`)

```json
{
  "id": "mod-01-python-fundamentals",
  "order": 1,
  "tier": "foundation",
  "title": "Programação Python",
  "subtitle": "Fundamentos sólidos, estruturas nativas e engenharia científica reprodutível",
  "description": "Descrição detalhada dos objetivos e escopo do módulo.",
  "learning_objectives": [
    "Dominar tipos primitivos, coleções, compreensão de listas/dicionários e funções",
    "Aplicar tipagem estática, manipulação segura de arquivos e tratamento de exceções"
  ],
  "prerequisites": [],
  "completion_criteria": {
    "unlock_next_min_exercises": 7,
    "mastery_min_exercises": 8,
    "require_project_for_mastery": true
  },
  "sandbox_profile": {
    "timeout_seconds": 5,
    "memory_limit_mb": 256
  },
  "lessons": [
    {
      "id": "mod-01-lesson-01",
      "order": 1,
      "title": "Tipos, Coleções e Expressividade Pythônica",
      "summary": "Visão essencial de estruturas imutáveis/mutáveis e slicing.",
      "concepts": ["python_collections", "type_annotations"],
      "content_markdown": "## Estruturas de Dados Nativas\n\nConteúdo completo com suporte a equações KaTeX como $O(1)$ e $$\\mu = \\frac{1}{N}\\sum_{i=1}^N x_i$$.",
      "code_examples": [
        {
          "title": "Contagem de KPMs com dict comprehension",
          "code": "samples = [('cell_1', 98.4), ('cell_2', 91.2)]\navg_map = {k: round(v, 1) for k, v in samples}"
        }
      ]
    }
  ]
}
```

**Regras**:
- `id`: slug canônico (`mod-01-python-fundamentals` .. `mod-08-oran-5g-6g-ns3`), `order`: `1..8`.
- `completion_criteria`: obrigatoriamente `unlock_next_min_exercises: 7`, `mastery_min_exercises: 8`, `require_project_for_mastery: true`.
- `lessons`: mínimo **4 lições** por módulo (`len(lessons) >= 4`), cada uma com `id`, `order`, `title`, `summary`, `concepts[]`, `content_markdown`, `code_examples[]`.

### 6.2 `exercises.json` (`content/modules/mod_01..mod_08/exercises.json`)

Pode ser estruturado como lista de 10 objetos (ou objeto com `exercises: [...]` — o `content_loader.py` e `test_content_schema.py` devem seguir o formato padronizado de lista/wrapper documentado; padroniza-se objeto raiz `{ "module_id": "mod-01-...", "exercises": [ ... ] }`):

```json
{
  "module_id": "mod-01-python-fundamentals",
  "exercises": [
    {
      "id": "m01-ex01",
      "module_id": "mod-01-python-fundamentals",
      "order": 1,
      "title": "Normalização de Leituras de Throughput",
      "statement": "Implemente `normalize_throughput(values: list[float]) -> list[float]`...",
      "context": "Em medições de enlace sem fio, normalizar séries facilita comparação entre células.",
      "difficulty": "very_easy",
      "xp": 10,
      "concepts": ["python_collections", "numerical_stability"],
      "requirements": [
        "Retornar lista vazia se a entrada for vazia",
        "Evitar divisão por zero quando max == min"
      ],
      "starter_code": "def normalize_throughput(values: list[float]) -> list[float]:\n    raise NotImplementedError\n",
      "examples": [
        {
          "input": "[10.0, 20.0, 30.0]",
          "output": "[0.0, 0.5, 1.0]",
          "explanation": "Escala min-max linear no intervalo [0, 1]."
        }
      ],
      "public_tests": [
        {
          "id": "pub-1",
          "name": "Escala linear simples",
          "test_code": "assert normalize_throughput([10.0, 20.0, 30.0]) == [0.0, 0.5, 1.0]",
          "hint_on_fail": "Calcule min(values) e max(values) antes do mapeamento."
        },
        {
          "id": "pub-2",
          "name": "Lista vazia",
          "test_code": "assert normalize_throughput([]) == []",
          "hint_on_fail": "Trate explicitamente len(values) == 0."
        }
      ],
      "hidden_tests": [
        {
          "id": "hid-1",
          "name": "Valores idênticos",
          "test_code": "assert normalize_throughput([5.0, 5.0, 5.0]) == [0.0, 0.0, 0.0]",
          "hint_on_fail": "Se max == min, retorne zeros para evitar ZeroDivisionError."
        },
        {
          "id": "hid-2",
          "name": "Valores negativos",
          "test_code": "assert normalize_throughput([-10.0, 0.0, 10.0]) == [0.0, 0.5, 1.0]",
          "hint_on_fail": "Não assuma que os valores são positivos."
        },
        {
          "id": "hid-3",
          "name": "Elemento único",
          "test_code": "assert normalize_throughput([42.0]) == [0.0]",
          "hint_on_fail": "Lista unitária possui amplitude nula."
        }
      ],
      "evaluation_criteria": [
        "Precisão numérica com ponto flutuante",
        "Tratamento seguro de casos de borda"
      ],
      "hints": [
        { "level": 1, "text": "Use a fórmula (x - xmin) / (xmax - xmin)." },
        { "level": 2, "text": "Verifique se (xmax - xmin) == 0 antes de dividir." },
        { "level": 3, "text": "Retorne [0.0 for _ in values] quando todos os elementos forem iguais." }
      ],
      "reference_solution": "def normalize_throughput(values: list[float]) -> list[float]:\n    if not values:\n        return []\n    lo, hi = min(values), max(values)\n    span = hi - lo\n    if span == 0:\n        return [0.0 for _ in values]\n    return [(x - lo) / span for x in values]\n",
      "solution_explanation": "A solução calcula mínimo e máximo em O(n) e protege contra amplitude nula.",
      "timeout_seconds": 5,
      "memory_limit_mb": 256
    }
  ]
}
```

**Regras**:
- Exatamente `10` exercícios por módulo (`id` no formato `m0X-ex01` .. `m0X-ex10`, `order` `1..10`).
- Distribuição obrigatória: `2` `very_easy` (`10 XP`), `2` `easy` (`20 XP`), `2` `intermediate` (`35 XP`), `2` `hard` (`50 XP`), `2` `advanced` (`75 XP`).
- `public_tests`: mínimo **2** testes; `hidden_tests`: mínimo **3** testes.
- `hints`: exatamente **3** níveis (`level: 1`, `level: 2`, `level: 3`).

### 6.3 `project.json` (`content/modules/mod_01..mod_08/project.json`)

Mesmo conjunto de campos estruturais de um exercício, com:
- `id`: `m0X-proj` (`m01-proj` .. `m08-proj`)
- `order`: `11`
- `difficulty`: `"project"`
- `xp`: valor exato do módulo (`150`, `175`, `200`, `200`, `225`, `250`, `275`, `300`)
- `public_tests`: mínimo **3** testes
- `hidden_tests`: mínimo **4** testes
- `hints`: **3** níveis (`level: 1 | 2 | 3`)
- `reference_solution` e `solution_explanation` obrigatórios.

### 6.4 `content/levels.json`, `content/achievements.json` e `content/concepts.json`

- **`content/levels.json`**: exatamente **12** níveis (`level: 1..12`, `title`, `min_xp`: `0, 100, 250, 450, 750, 1150, 1650, 2250, 2950, 3650, 4250, 4700`, `badge`).
- **`content/achievements.json`**: exatamente **16** conquistas (`id`, `title`, `description`, `category`, `icon`, `xp_bonus`, `criteria`).
- **`content/concepts.json`**: taxonomia mestre de conceitos (`id`, `name`, `domain`, `description`, `katex_formula?`). Todo conceito referenciado em `lessons[].concepts`, `exercises[].concepts` ou `project.concepts` deve existir em `concepts.json`.

---

## 7. Contratos Exatos da API REST

Base URL: `http://127.0.0.1:8000` (proxy Vite em `/api/*`). Todos os endpoints retornam/aceitam `application/json` (exceto download de exportação `.db`).

### 7.1 Saúde, Perfil, Dashboard e Roadmap

- **`GET /api/health`** → `200 OK`: `{ status, version, database: { status, journal_mode }, sandbox: { active_engine, docker_available, bwrap_available, image }, content: { modules: 8, exercises: 80, projects: 8 } }`.
- **`GET /api/profile`** → `200 OK`: `{ id, name, research_track, created_at, total_xp, level, level_title, next_level_xp, current_streak, longest_streak }`.
- **`PATCH /api/profile`** → Body: `{ name?, research_track? }` → `200 OK`: perfil atualizado.
- **`GET /api/dashboard`** → `200 OK`: `{ profile, stats: { modules_unlocked, modules_mastered, exercises_passed, exercises_total, projects_passed, projects_total, lessons_read, total_submissions }, next_recommended, recent_submissions, recent_achievements, weak_concepts }`.
- **`GET /api/roadmap`** → `200 OK`: `{ modules: [ { id, order, tier, title, subtitle, is_unlocked, is_mastered, exercises_passed, exercises_total, unlock_next_min_exercises, mastery_min_exercises, project_passed, lessons_read_count, lessons_total, xp_earned, xp_possible } ] }`.

### 7.2 Módulos e Lições

- **`GET /api/modules`** → `200 OK`: lista resumida dos 8 módulos ordenados por `order`.
- **`GET /api/modules/{module_id}`** → `200 OK`: metadados do módulo, `is_unlocked`, `is_mastered`, `lessons` (com estado `read: bool`), lista resumida dos `10` exercícios (`id, order, title, difficulty, xp, status, attempts_count, failed_attempts_count, best_score`) e resumo do `project` (`m0X-proj`).
- **`POST /api/modules/{module_id}/lessons/{lesson_id}/read`** → `200 OK`: registra leitura idempotente em `lesson_reads` (`INSERT OR IGNORE`), **concede `0 XP`** (`xp_awarded: 0`), retorna `{ module_id, lesson_id, read: true, xp_awarded: 0 }`. (`403` se módulo bloqueado, `404` se inexistente).

### 7.3 Exercícios, Projetos, Execução e Gabarito Condicional

*(Nota: projetos `m0X-proj` utilizam os mesmos endpoints abaixo via `exercise_id = "m0X-proj"`.)*

- **`GET /api/exercises/{exercise_id}`** → `200 OK`: detalhes do exercício/projeto (`id, module_id, order, title, statement, context, difficulty, xp, concepts, requirements, starter_code, examples, public_tests, hidden_tests_count, evaluation_criteria, unlocked_hints, total_hints, status, attempts_count, failed_attempts_count, hints_unlocked, best_score, last_code, solution_available`). Nunca expõe `reference_solution` nem `hidden_tests[].test_code`. (`403` se módulo bloqueado; `404` se inexistente).
- **`PUT /api/exercises/{exercise_id}/draft`** → Body: `{ code: string }` → `200 OK`: salva rascunho em `exercise_progress.last_code` sem contar tentativa.
- **`POST /api/exercises/{exercise_id}/run`** → Body: `{ code: string }` → `200 OK`: executa no sandbox **apenas** contra `public_tests` (dry-run sem alterar `xp_ledger`, `attempts_count` ou `status`), retornando `{ passed, score, public_passed, public_total, stdout, stderr, error_type, execution_time_ms, timed_out, sandbox_engine, test_results }`.
- **`POST /api/exercises/{exercise_id}/submit`** → Body: `{ code: string }` → `200 OK`: executa no sandbox contra `public_tests` + `hidden_tests`, grava linha em `submissions`, atualiza `exercise_progress` (`attempts_count`, `failed_attempts_count`, `best_score`, `status`, `first_passed_at`) e `concept_mastery`. Se `passed == true`, registra XP idempotentemente em `xp_ledger` (`source_type = 'exercise'` ou `'project'`), avalia as 16 conquistas, recalcula nível (1..12) e desbloqueio do próximo módulo (`>= 7/10`). Retorna `SubmissionResponse` completo (omitindo `test_code` dos testes ocultos).
- **`POST /api/exercises/{exercise_id}/hints/unlock`** → `200 OK`: incrementa `hints_unlocked` (até nível 3) e retorna as dicas desbloqueadas `{ hints_unlocked, hints: [{ level, text }] }`.
- **`GET /api/exercises/{exercise_id}/solution`** → `200 OK` ou `403 Forbidden`:
  - Regra estrita: retorna `{ exercise_id, reference_solution, solution_explanation }` **somente se** `exercise_progress.status == "passed"` **OR** `exercise_progress.failed_attempts_count >= 3`. Caso contrário retorna HTTP `403 Forbidden` com detalhe explicando quantas tentativas falhas restam para liberar.

### 7.4 Gamificação, Submissões e Backup/Snapshots

- **`GET /api/gamification/overview`** → `200 OK`: `{ total_xp, current_level, levels: [...12], achievements: [...16 com unlocked e unlocked_at], xp_ledger: [...], concept_mastery: [...], streak: { current, longest } }`.
- **`GET /api/submissions`** → Query: `module_id?, exercise_id?, limit=20, offset=0` → `200 OK`: lista paginada.
- **`GET /api/submissions/{submission_id}`** → `200 OK`: detalhes da submissão (`404` se inexistente).
- **`GET /api/backup/export`** → `200 OK`: gera snapshot consistente via `sqlite3.Connection.backup()` e retorna o arquivo `.db` para download (`application/octet-stream`).
- **`GET /api/backup/export/json`** → `200 OK`: exporta todas as 8 tabelas em `JsonBackupPayload` com `checksum_sha256` canônico determinístico (`json.dumps(..., sort_keys=True)`).
- **`POST /api/backup/restore`** → Body multipart `.db` (campo `file`) **ou** `application/json` assinado → `200 OK`: cria snapshot de segurança antes, valida integridade (`PRAGMA integrity_check`, schema das 8 tabelas ou `checksum_sha256`), substitui o banco e retorna `RestoreSummaryResponse`.
- **`POST /api/backup/restore/json`** → Body `JsonBackupPayload` (`application/json`) → `200 OK`: restaura explicitamente todas as 8 tabelas a partir de payload JSON validando `checksum_sha256`.
- **`GET /api/backup/snapshots`** → `200 OK`: lista snapshots registrados em `backups_log` com `checksum_sha256`, `size_bytes`, `notes`, `created_at` e verificação de existência em disco.
- **`POST /api/backup/snapshots`** → Body: `{ notes?: string }` → `201 Created`: cria snapshot em `data/backups/`, calcula SHA-256 e grava em `backups_log`.
- **`POST /api/backup/snapshots/{snapshot_id}/restore`** → `200 OK`: valida existência e `checksum_sha256` do snapshot, cria snapshot de segurança pré-restauração, restaura o banco e retorna `RestoreSummaryResponse` (`404` / `422` se ausente ou corrompido).

---

## 8. Regras de Segurança do Sandbox Docker, Isolamento Supervisor-Worker e Fallback `bwrap`

### 8.1 Flags Obrigatórias de Execução Docker

Toda execução via `DockerSandboxRunner` em `backend/app/services/sandbox_runner.py` utiliza a imagem **`pra-python-sandbox:latest`**, grava o código do aluno em arquivo temporário `0o444` montado como somente leitura em `/workspace/solution.py:ro` e aplica estas flags obrigatórias:

```bash
docker run \
  --rm \
  -i \
  --name pra-run-<uuid> \
  --network none \
  --read-only \
  --cap-drop ALL \
  --security-opt no-new-privileges:true \
  --user 10001:10001 \
  --cpus 1.0 \
  --memory <memory_limit_mb>m \
  --memory-swap <memory_limit_mb>m \
  --pids-limit 64 \
  --tmpfs /tmp:rw,noexec,nosuid,size=64m \
  --ulimit cpu=<timeout+5>:<timeout+5> \
  --ulimit fsize=10485760 \
  --ulimit nofile=64:64 \
  -e PYTHONDONTWRITEBYTECODE=1 \
  -e PYTHONNOUSERSITE=1 \
  -e HOME=/tmp \
  -e OPENBLAS_NUM_THREADS=1 \
  -e OMP_NUM_THREADS=1 \
  -e MKL_NUM_THREADS=1 \
  -e NUMEXPR_NUM_THREADS=1 \
  -e VECLIB_MAXIMUM_THREADS=1 \
  -e TORCH_NUM_THREADS=1 \
  -v <tmp_dir>/solution.py:/workspace/solution.py:ro \
  pra-python-sandbox:latest \
  python3 -B /opt/sandbox/runner_harness.py
```

### 8.2 Isolamento Supervisor–Worker e Protocolo `stdin` + `nonce`

Para impedir que código malicioso inspecione o `nonce` em memória, na pilha ou via `/proc/<ppid>/mem`, ou adultere o canal de resultado com `print()`:

1. **Geração de Nonce e Envio via `stdin`**:
   - `sandbox_runner.py` gera `nonce = secrets.token_hex(32)` por execução e envia JSON via `stdin` (fechando o pipe em seguida):
     `{ "nonce": "<64-hex>", "tests": [...], "timeout_seconds": N }`.
2. **Supervisor Confiável (`sandbox/runner_harness.py` `main()`)**:
   - Invoca `_harden_parent_process()`, executando `libc.prctl(PR_SET_DUMPABLE, 0)` (`PR_SET_DUMPABLE = 4`) para impedir que o processo filho anexe via `ptrace` ou leia `/proc/<ppid>/mem`.
   - Lê `stdin` uma única vez, extrai e remove `nonce` (`payload.pop("nonce")`) — garantindo que o **`nonce` nunca entra no processo `--worker`**.
   - Cria um pipe anônimo exclusivo (`read_fd, write_fd = os.pipe()`) e inicia o processo filho `[sys.executable, "-B", __file__, "--worker", str(write_fd)]` com `pass_fds=(write_fd,)`.
   - Multiplexa escrita de payload no `stdin` do worker e leitura não-bloqueante de `read_fd` (cap `1 MiB`), `stdout` e `stderr` (cap `64 KiB` cada) via `selectors.DefaultSelector()` com watchdog (`timeout_seconds + 2.0`s).
   - Ao término, valida o JSON recebido via pipe exclusivo e emite no `stdout` real o bloco autenticado:
     ```text
     __PRA_RESULT_<NONCE>__
     <JSON_VALIDADO>
     __PRA_END_<NONCE>__
     ```
3. **Worker Não Confiável (`sandbox/runner_harness.py` `--worker`)**:
   - Nunca recebe ou armazena o `nonce`.
   - Carrega `/workspace/solution.py` (ou `code` inline) em módulo isolado `types.ModuleType("solution")`, redireciona `sys.stdout`/`sys.stderr` para `_BoundedTextBuffer` (`64 KiB`), executa os testes sob `signal.SIGALRM` + `signal.setitimer(signal.ITIMER_REAL, ...)` e envia o resultado exclusivamente pelo `write_fd`.
4. **Validação no Host (`sandbox_runner.py`)**:
   - Aplica timeout rígido no host (`timeout_seconds + 4s`) executando `docker rm -f <container_name>` se excedido (`timed_out = True`).
   - Exige ocorrência única de `__PRA_RESULT_<NONCE>__ ... __PRA_END_<NONCE>__` e verifica ausência de marcadores `__PRA_RESULT_` / `__PRA_END_` fora do bloco autenticado; qualquer violação é classificada como `SecurityViolationError`.

### 8.3 Fallback `bwrap` (Bubblewrap)

Quando o daemon Docker não estiver acessível (`PRA_SANDBOX_BACKEND=auto` ou `bwrap`), `BwrapSandboxRunner` preserva exatamente o mesmo protocolo supervisor–worker + `stdin` + `nonce`, aplicando:
- Namespaces e identidade: `--unshare-all --unshare-net --uid 10001 --gid 10001 --cap-drop ALL --die-with-parent --new-session --clearenv`.
- Sistema de arquivos estritamente somente leitura: `/usr`, árvores Python e `/opt/sandbox/runner_harness.py` via `--ro-bind`; diretório temporário do exercício montado como `/workspace` **estritamente com `--ro-bind`** (`dir_mode=0o555`, `solution.py` `0o444`), além de `--proc /proc`, `--dev /dev` e `--tmpfs /tmp`.
- Limites de processo (`preexec_fn`): `resource.setrlimit` para `RLIMIT_CPU`, `RLIMIT_FSIZE` (`10 MiB`), `RLIMIT_NOFILE` (`64`) e `RLIMIT_DATA`, somados às variáveis `THREAD_LIMIT_ENV` (`=1`) e registro `sandbox_engine = "bwrap"` na tabela `submissions`.
