# Python Research Academy

Plataforma local-first interativa para formação científica e pesquisa aplicada em Python, cobrindo desde fundamentos sólidos e computação científica até Machine Learning, Deep Learning, Reinforcement Learning e aplicações em **5G/6G, Open RAN e NS-3**.

Toda submissão de código é executada em sandbox isolado não-root (**Docker efêmero** com fallback **Bubblewrap/`bwrap`**), com avaliação automatizada por testes públicos e ocultos, motor de gamificação idempotente em **SQLite WAL**, renderização matemática via **KaTeX** e editor **CodeMirror 6**.

---

## Visão Geral e Trilha Acadêmica

A grade curricular é composta por **8 módulos sequenciais**, totalizando **40 lições teóricas** (5 por módulo), **80 exercícios práticos** (10 por módulo), **8 projetos finais** e **4.815 XP base** (além de **16 conquistas** distribuídas ao longo de **12 níveis**).

| Módulo | ID Oficial | Título | Foco Técnico | Lições | Exercícios | Projeto (`m0X-proj`) |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: |
| **M1** | `mod-01-python-fundamentals` | Programação Python | Tipos, coleções, funções, arquivos, exceções, tipagem estática e modularidade | 5 | 10 (`380 XP`) | `m01-proj` (`150 XP`) |
| **M2** | `mod-02-oop` | Programação Orientada a Objetos | Classes, encapsulamento, MRO, composição, `ABC`/`Protocol`, dunder methods e dataclasses | 5 | 10 (`380 XP`) | `m02-proj` (`175 XP`) |
| **M3** | `mod-03-scientific-computing` | Computação Científica | NumPy, SciPy, álgebra linear, broadcasting, integração e otimização numérica | 5 | 10 (`380 XP`) | `m03-proj` (`200 XP`) |
| **M4** | `mod-04-statistics-data-analysis` | Estatística e Análise de Dados | Pandas, distribuições, testes de hipótese, intervalos de confiança e QoS/KPMs | 5 | 10 (`380 XP`) | `m04-proj` (`200 XP`) |
| **M5** | `mod-05-machine-learning` | Machine Learning | Scikit-Learn, validação cruzada, prevenção de data leakage, tabular e séries | 5 | 10 (`380 XP`) | `m05-proj` (`225 XP`) |
| **M6** | `mod-06-deep-learning` | Deep Learning | PyTorch, autograd, MLP, `Conv1d`, LSTM e mecanismos de Attention | 5 | 10 (`380 XP`) | `m06-proj` (`250 XP`) |
| **M7** | `mod-07-reinforcement-learning` | Reinforcement Learning | MDP, equações de Bellman, UCB1, Q-Learning, SARSA, DQN e REINFORCE | 5 | 10 (`380 XP`) | `m07-proj` (`275 XP`) |
| **M8** | `mod-08-oran-5g-6g-ns3` | Aplicações em 5G/6G, Open RAN e NS-3 | Near-RT/Non-RT RIC, xApps/rApps, E2SM-KPM, traces NS-3 5G-LENA e network slicing | 5 | 10 (`380 XP`) | `m08-proj` (`300 XP`) |
| **Total** | **8 Módulos** | **Trilha Completa** | **88 desafios executáveis + 59 conceitos** | **40** | **80 (`3.040 XP`)** | **8 (`1.775 XP`)** |

---

## Pré-requisitos de Ambiente

- **Linux** (com suporte a containers Docker e/ou namespaces Bubblewrap).
- **Python 3.12** (recomendado gerenciar via [`uv`](https://docs.astral.sh/uv/)).
- **Node.js** (v20+) e **`pnpm`** (para o frontend React 19 + TypeScript + Vite).
- **Docker Engine** ativo (recomendado para o sandbox primário `pra-python-sandbox:latest`).
- **Bubblewrap (`bwrap`)** *(opcional)*: utilizado automaticamente como fallback isolado se o daemon Docker não estiver acessível.

---

## Instalação e Setup

1. **Configurar dependências do backend, frontend e diretórios de dados (`data/backups/`)**:

```bash
make setup
```

Este alvo cria o ambiente virtual Python 3.12 em `backend/.venv`, instala o pacote backend com extras de desenvolvimento (`-e backend[dev]`) e instala as dependências do frontend via `pnpm`.

2. **Construir a imagem Docker do sandbox científico (`pra-python-sandbox:latest`)**:

```bash
make sandbox-build
```

A imagem é construída a partir de [sandbox/Dockerfile](sandbox/Dockerfile) (`python:3.12-slim`), configurando o usuário não-root `10001:10001`, bibliotecas científicas (`numpy`, `scipy`, `pandas`, `scikit-learn` e `torch` CPU) e o harness imutável em `/opt/sandbox/runner_harness.py`.

---

## Execução (Desenvolvimento e Produção)

### Modo Desenvolvimento (Hot Reload)

Para iniciar simultaneamente a API FastAPI (porta `8000`) e o Vite Dev Server (porta `5173`) com encerramento limpo via `trap`:

```bash
./scripts/dev.sh
```

Ou em terminais separados:

```bash
# Terminal 1 — Backend FastAPI em http://127.0.0.1:8000
make dev-backend

# Terminal 2 — Frontend Vite em http://127.0.0.1:5173 (com proxy /api -> :8000)
make dev-frontend
```

Acesse a aplicação em **http://127.0.0.1:5173**.

### Modo Produção Local (FastAPI servindo `frontend/dist`)

O FastAPI ([backend/app/main.py](backend/app/main.py)) monta automaticamente `/assets` e serve o fallback SPA de `frontend/dist` para qualquer rota fora de `/api/*`.

1. **Validar tipos TypeScript e gerar o bundle de produção**:

```bash
make build-frontend
```

2. **Subir o servidor único Uvicorn em produção local**:

```bash
backend/.venv/bin/uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Acesse a aplicação completa em **http://127.0.0.1:8000**.

---

## Arquitetura de Segurança do Sandbox

Cada execução (`POST /api/exercises/{id}/run` e `POST /api/exercises/{id}/submit`) utiliza `backend/app/services/sandbox_runner.py` com **Zero Trust** no código submetido:

- **Endurecimento Docker (`pra-python-sandbox:latest`)**:
  - `--network none` (sem rede/sockets externos)
  - `--read-only` + `--tmpfs /tmp:rw,noexec,nosuid,size=64m`
  - `--cap-drop ALL` e `--security-opt no-new-privileges:true`
  - `--user 10001:10001` (usuário não-root)
  - `--pids-limit 64`, `--cpus 1.0`, `--memory <limit>m --memory-swap <limit>m`
  - `--ulimit` de CPU, tamanho máximo de arquivo (`10 MiB`) e descritores (`64`)
  - `solution.py` montado em `/workspace/solution.py:ro` e threads matemáticas travadas em `1` (`OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `MKL_NUM_THREADS=1`, `NUMEXPR_NUM_THREADS=1`, `VECLIB_MAXIMUM_THREADS=1`, `TORCH_NUM_THREADS=1`).
- **Isolamento Supervisor–Worker em [sandbox/runner_harness.py](sandbox/runner_harness.py)**:
  - O processo supervisor confiável executa `prctl(PR_SET_DUMPABLE, 0)` para impedir leitura de `/proc/<ppid>/mem` ou `ptrace` pelo código do aluno, retém o `nonce` criptográfico de 256 bits exclusivamente em sua memória e lança um processo filho `--worker` sem jamais repassar o `nonce`.
  - A comunicação entre supervisor e worker ocorre por um pipe anônimo exclusivo (`os.pipe` + `selectors`) com watchdog de timeout; no host, um timeout excedido aciona `docker rm -f`.
  - O resultado estruturado é autenticado com delimitadores `__PRA_RESULT_<NONCE>__ ... __PRA_END_<NONCE>__`, bloqueando spoofing via `print()`.
- **Fallback Bubblewrap (`bwrap`)**:
  - Quando o daemon Docker não está acessível (`PRA_SANDBOX_BACKEND=auto` ou `bwrap`), `BwrapSandboxRunner` aplica `--unshare-all --unshare-net --uid 10001 --gid 10001 --cap-drop ALL --die-with-parent --new-session --clearenv`, monta `/workspace` estritamente com `--ro-bind`, isola `/tmp` com `--tmpfs`, impõe `resource.setrlimit` e mantém o mesmo protocolo supervisor–worker + `nonce`.

---

## Regras Pedagógicas, Gamificação e Backup

- **Pontuação por Dificuldade**:
  - `very_easy`: `10 XP` | `easy`: `20 XP` | `intermediate`: `35 XP` | `hard`: `50 XP` | `advanced`: `75 XP` | `project`: `150–300 XP`.
  - Cada módulo tem distribuição fixa de 10 exercícios (`2 × very_easy`, `2 × easy`, `2 × intermediate`, `2 × hard`, `2 × advanced`) + 1 projeto (`m0X-proj`).
- **0 XP por Navegação/Leitura de Lições**: Marcar uma lição como lida (`POST /api/modules/{module_id}/lessons/{lesson_id}/read`) grava apenas acompanhamento em `lesson_reads`, concede **`0 XP`** e não desbloqueia módulos.
- **Anti-duplicação Contábil**: A tabela `xp_ledger` possui `UNIQUE (user_id, source_type, source_id)` aceitando somente `source_type IN ('exercise', 'project', 'achievement')`. Reenvios de exercícios já aprovados nunca multiplicam XP.
- **Níveis e Conquistas**: **12 níveis** progressivos (`Lv.1 = 0 XP` até `Lv.12 = 4.700 XP`) definidos em [content/levels.json](content/levels.json) e **16 conquistas** definidas em [content/achievements.json](content/achievements.json).
- **Desbloqueio e Maestria**:
  - `mod_01` começa desbloqueado; `mod_02`..`mod_08` são liberados ao atingir **`>= 7/10`** exercícios regulares aprovados no módulo anterior.
  - Maestria do módulo exige **`>= 8/10`** exercícios aprovados **e** aprovação do projeto prático.
- **Dicas e Gabarito Condicional**: Cada desafio oferece até **3 níveis de dicas** (`POST /api/exercises/{id}/hints/unlock`). A solução de referência (`GET /api/exercises/{id}/solution`) só é liberada após aprovação (`status == "passed"`) ou após **`>= 3` tentativas falhas** (`403 Forbidden` antes disso).
- **Backup, Snapshots e Restauração**:
  - Exportação/restauração SQLite binária consistente (`GET /api/backup/export`, `POST /api/backup/restore`).
  - Exportação/restauração portátil em **JSON** com verificação `checksum_sha256` canônico das 8 tabelas (`GET /api/backup/export/json`, `POST /api/backup/restore/json`).
  - Snapshots locais versionados em `data/backups/` (`GET/POST /api/backup/snapshots`, `POST /api/backup/snapshots/{snapshot_id}/restore`).

---

## Testes e Verificação

| Comando | Escopo |
| :--- | :--- |
| `make test` | Executa testes de schema, segurança do sandbox, gamificação e integração REST (exclui E2E completo de soluções). |
| `make test-e2e` | Executa `backend/tests/test_all_solutions_e2e.py`, validando todas as **88 soluções de referência** no sandbox real. |
| `./scripts/verify_all.sh` | Gate completo (`make verify-all`): testa a imagem `pra-python-sandbox:latest`, executa `pnpm exec tsc --noEmit && pnpm build` e roda toda a suíte `pytest`. |

---

## Guia de Manutenção (Conteúdo e Currículo)

Todo o currículo é carregado e validado na inicialização por [backend/app/services/content_loader.py](backend/app/services/content_loader.py) utilizando os modelos Pydantic v2 de [backend/app/models/content.py](backend/app/models/content.py):

1. **Adicionar ou atualizar conceitos**:
   - Edite [content/concepts.json](content/concepts.json) incluindo `id`, `name`, `domain`, `description`, `katex_formula` e `module_ids`. Todos os conceitos referenciados por lições, exercícios e projetos devem existir neste arquivo (`validate_concept_references`).
2. **Editar ou adicionar exercícios em um módulo existente**:
   - Edite `content/modules/mod_0X/exercises.json` mantendo exatamente 10 exercícios (`order` `1..10`, IDs `m0X-ex01..m0X-ex10`), distribuição `2/2/2/2/2` de dificuldades, XP correspondente (`10/20/35/50/75`), `>= 2` `public_tests`, `>= 3` `hidden_tests`, `3` níveis de `hints` e `reference_solution`.
   - Para projetos (`project.json`), mantenha `id: "m0X-proj"`, `difficulty: "project"`, `>= 3` `public_tests` e `>= 4` `hidden_tests`.
3. **Adicionar um novo módulo (expansão além de M8)**:
   - Crie `content/modules/mod_09/{module.json, exercises.json, project.json}` com pelo menos 4 lições em `lessons[]` e `completion_criteria` padronizado.
   - Atualize as validações de faixa de ordem (`1..N`), prefixos e mapa de XP de projeto em [backend/app/models/content.py](backend/app/models/content.py).
4. **Validar alterações**:
   - Execute `backend/.venv/bin/pytest backend/tests/test_content_schema.py backend/tests/test_all_solutions_e2e.py -v` para garantir integridade de schema, referências de conceitos e aprovação de 100% das soluções no sandbox.

---

## Documentação Relacionada

- [ARCHITECTURE.md](ARCHITECTURE.md) — Arquitetura, DDL das 8 tabelas SQLite WAL, schemas JSON, contratos REST e modelo de segurança do sandbox.
- [DECISIONS.md](DECISIONS.md) — Registros de Decisão Arquitetural (`ADR-001` a `ADR-007`).
- [TASKS.md](TASKS.md) — Plano de execução por fases e agentes.
- [CONTENT_STATUS.md](CONTENT_STATUS.md) — Matriz de conteúdo dos 8 módulos.
- [PROJECT_STATUS.md](PROJECT_STATUS.md) — Estado consolidado do projeto e ambiente verificado.
- [TEST_REPORT.md](TEST_REPORT.md) — Evidências de testes e execução E2E.
