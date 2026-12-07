# Python Research Academy

Plataforma local-first interativa para formação científica e pesquisa aplicada em Python, cobrindo desde fundamentos sólidos e computação científica até Machine Learning, Deep Learning, Reinforcement Learning e aplicações em **5G/6G, Open RAN e NS-3**.

Toda submissão de código é executada em sandbox isolado não-root (**Docker efêmero** com fallback **Bubblewrap/`bwrap`**), com avaliação automatizada por testes públicos e ocultos, motor de gamificação idempotente em **SQLite WAL**, suporte **multi-perfil local (`X-User-Id`)**, **Laboratório Científico NS-3 / 5G-LENA (`/playground`)**, **Orientador Socrático Híbrido** (motor determinístico offline + **Ollama local opcional**), gráficos científicos interativos em **SVG acessível**, renderização matemática via **KaTeX** e editor **CodeMirror 6**.

---

## Visão Geral e Trilha Acadêmica

A grade curricular é composta por **9 módulos sequenciais** (`Módulo 0 — Python para Iniciantes` + 8 módulos de especialização), totalizando **50 lições teóricas** (10 unidades em M0 + 5 por módulo em M1–M8), **120 exercícios práticos** (40 em M0 + 10 por módulo em M1–M8), **9 projetos finais** e **5.975 XP base** (além de **18 conquistas** com `1.025 XP` bônus distribuídas ao longo de **12 níveis**).

| Módulo | ID Oficial | Título | Foco Técnico | Lições | Exercícios | Projeto (`m0X-proj`) |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: |
| **M0** | `mod-00-python-beginners` | Python para Iniciantes | `print()`, comentários, variáveis, tipos (`int`/`float`/`str`/`bool`), `input()`, operadores, comparações, `if`/`elif`/`else` | 10 | 40 (`1.010 XP`) | `m00-proj` (`150 XP`) |
| **M1** | `mod-01-python-fundamentals` | Programação Python | Tipos, coleções, funções, arquivos, exceções, tipagem estática e modularidade | 5 | 10 (`380 XP`) | `m01-proj` (`150 XP`) |
| **M2** | `mod-02-oop` | Programação Orientada a Objetos | Classes, encapsulamento, MRO, composição, `ABC`/`Protocol`, dunder methods e dataclasses | 5 | 10 (`380 XP`) | `m02-proj` (`175 XP`) |
| **M3** | `mod-03-scientific-computing` | Computação Científica | NumPy, SciPy, álgebra linear, broadcasting, integração e otimização numérica | 5 | 10 (`380 XP`) | `m03-proj` (`200 XP`) |
| **M4** | `mod-04-statistics-data-analysis` | Estatística e Análise de Dados | Pandas, distribuições, testes de hipótese, intervalos de confiança e QoS/KPMs | 5 | 10 (`380 XP`) | `m04-proj` (`200 XP`) |
| **M5** | `mod-05-machine-learning` | Machine Learning | Scikit-Learn, validação cruzada, prevenção de data leakage, tabular e séries | 5 | 10 (`380 XP`) | `m05-proj` (`225 XP`) |
| **M6** | `mod-06-deep-learning` | Deep Learning | PyTorch, autograd, MLP, `Conv1d`, LSTM e mecanismos de Attention | 5 | 10 (`380 XP`) | `m06-proj` (`250 XP`) |
| **M7** | `mod-07-reinforcement-learning` | Reinforcement Learning | MDP, equações de Bellman, UCB1, Q-Learning, SARSA, DQN e REINFORCE | 5 | 10 (`380 XP`) | `m07-proj` (`275 XP`) |
| **M8** | `mod-08-oran-5g-6g-ns3` | Aplicações em 5G/6G, Open RAN e NS-3 | Near-RT/Non-RT RIC, xApps/rApps, E2SM-KPM, traces NS-3 5G-LENA e network slicing | 5 | 10 (`380 XP`) | `m08-proj` (`300 XP`) |
| **Total** | **9 Módulos** | **Trilha Completa** | **129 desafios executáveis + 69 conceitos** | **50** | **120 (`4.050 XP`)** | **9 (`1.925 XP`)** |

---

## Pré-requisitos de Ambiente

- **Linux** (com suporte a containers Docker e/ou namespaces Bubblewrap).
- **Python 3.12** (gerenciado via [`uv`](https://docs.astral.sh/uv/)).
- **Node.js** (v20+) e **`pnpm`** (para o frontend React 19 + TypeScript + Vite).
- **Docker Engine** ativo (recomendado para o sandbox primário `pra-python-sandbox:latest`).
- **Bubblewrap (`bwrap`)** *(opcional)*: utilizado automaticamente como fallback isolado se o daemon Docker não estiver acessível.
- **Ollama** *(opcional)*: servidor local de LLM para o modo híbrido do Orientador Socrático (`PRA_OLLAMA_ENABLED=true`). Desabilitado por padrão.

---

## Instalação e Setup

1. **Configurar dependências do backend, frontend e diretórios de dados (`data/backups/`)**:

```bash
make setup
```

Este alvo cria o ambiente virtual Python 3.12 em `backend/.venv`, instala o pacote backend com extras de desenvolvimento (`-e backend[dev]`, incluindo `pytest` e `pytest-xdist>=3.6`) e instala as dependências do frontend via `pnpm`.

2. **Construir a imagem Docker do sandbox científico (`pra-python-sandbox:latest`)**:

```bash
make sandbox-build
```

A imagem é construída a partir de [sandbox/Dockerfile](sandbox/Dockerfile) (`python:3.12-slim`), configurando o usuário não-root `10001:10001`, bibliotecas científicas (`numpy`, `scipy`, `pandas`, `scikit-learn` e `torch` CPU) e o harness imutável em `/opt/sandbox/runner_harness.py`.

---

## Execução (Desenvolvimento e Produção)

### Modo Desenvolvimento (Hot Reload e Portas Parametrizáveis)

Para iniciar simultaneamente a API FastAPI (padrão `8000`) e o Vite Dev Server (padrão `5173`) com encerramento limpo via `trap`:

```bash
./scripts/dev.sh
```

- **Seleção automática e parametrização de portas**: o script [scripts/dev.sh](scripts/dev.sh) aceita `PRA_BACKEND_PORT` e `PRA_FRONTEND_PORT`. Se `PRA_BACKEND_PORT` não for definida explicitamente e a porta `8000` já estiver em uso, seleciona automaticamente uma porta livre no intervalo `8010..8099` e repassa `PRA_BACKEND_PORT` ao proxy `/api` em [frontend/vite.config.ts](frontend/vite.config.ts).
- Exemplo customizado:

```bash
PRA_BACKEND_PORT=8010 PRA_FRONTEND_PORT=5174 ./scripts/dev.sh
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

## Laboratório Científico NS-3 / 5G-LENA, Gráficos SVG e Multi-Perfil

### Laboratório Científico (`/playground`)

Disponível na rota `/playground` ([PlaygroundPage.tsx](frontend/src/pages/PlaygroundPage.tsx)), permite experimentar análises e simulações livres em Python dentro do mesmo sandbox isolado:

- **4 templates pré-configurados** via `GET /api/playground/templates` ([playground_service.py](backend/app/services/playground_service.py)):
  1. `ns3-rx-packet-trace`: parsing de `RxPacketTrace.txt` com conversão linear de SINR antes da média e BLER por `(CellId, RNTI)`.
  2. `ns3-dl-rlc-latency`: cálculo de latência RLC P50/P95/P99 e violação de SLA URLLC a partir de `DlRlcStats.txt`.
  3. `pytorch-rl-curves`: simulação REINFORCE (PyTorch/NumPy) parametrizada por `rl_env_config.json` para slicing 5G.
  4. `oran-pareto-frontier`: extração da fronteira de Pareto Open RAN (Throughput vs. Latência P95 vs. Energia) via `oran_policies.csv`.
- **Upload seguro de traces em `/workspace/traces:ro`**: `POST /api/playground/run` aceita até **5 arquivos**, limite de **2 MiB/arquivo** e **5 MiB totais**, com nome validado estritamente por `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$` (sem `..`, `/`, `\` ou `\x00`), montados somente leitura em `/workspace/traces:ro` (Docker) e `--ro-bind` (`bwrap`).
- **Gráficos Científicos Acessíveis ([ResearchCharts.tsx](frontend/src/components/ResearchCharts.tsx))**: códigos no playground emitem séries JSON delimitadas por `__PRA_CHART_JSON__ ... __PRA_CHART_END__`, convertidas pelo backend e renderizadas em SVG nativo acessível (`EcdfChart`, `TrainingCurveChart`, `ParetoScatterChart`, `MetricBarChart` e `DynamicResearchChart`) com navegação por teclado, readout `aria-live` e botão para alternar para tabela semântica (`<table>`, `<caption>`, `<th scope="col">`). Esses componentes também exibem métricas reais em [DashboardPage.tsx](frontend/src/pages/DashboardPage.tsx) e [AchievementsPage.tsx](frontend/src/pages/AchievementsPage.tsx).

### Multi-Perfil Local (`X-User-Id`)

- O gerenciador de perfis no cabeçalho ([Layout.tsx](frontend/src/components/Layout.tsx), modal `<dialog>`) consome `GET /api/profiles`, `POST /api/profiles` e `DELETE /api/profiles/{profile_id}` (impedindo remoção do perfil `'default'`).
- O cliente HTTP envia o header `X-User-Id` resolvido por [backend/app/routers/deps.py](backend/app/routers/deps.py) (`get_current_user_id`), isolando por usuário todo o XP, níveis, submissões, leituras de lição, conquistas, domínio conceitual e desbloqueios de módulo no SQLite WAL.

---

## Orientador Socrático Híbrido + Ollama Local Opcional

Disponível em `POST /api/exercises/{exercise_id}/tutor` e integrado ao workspace ([ExerciseWorkspacePage.tsx](frontend/src/pages/ExerciseWorkspacePage.tsx)):

- **Modo padrão offline (`PRA_OLLAMA_ENABLED=false`)**: utiliza o motor socrático determinístico em [backend/app/services/pedagogy.py](backend/app/services/pedagogy.py), gerando perguntas reflexivas, diagnóstico conceitual e próximo passo de depuração com base no erro observado, código atual e conceitos do exercício.
- **Modo híbrido opcional com Ollama local**: configurável pelas variáveis em [backend/app/config.py](backend/app/config.py):
  - `PRA_OLLAMA_ENABLED` (padrão `false`)
  - `PRA_OLLAMA_BASE_URL` (padrão `http://127.0.0.1:11434`)
  - `PRA_OLLAMA_MODEL` (padrão `qwen2.5-coder:7b`)
  - `PRA_OLLAMA_TIMEOUT_SECONDS` (padrão `8.0`)
- **Diagnóstico em `GET /api/health`**: expõe o campo `ollama: { enabled, available, model }`.
- **Sigilo e Fallback**: o prompt enviado ao Ollama nunca inclui `reference_solution`, `solution_explanation` nem `hidden_tests`; além disso, `_contains_sensitive_leak()` bloqueia qualquer resposta que reproduza gabarito ou testes ocultos, realizando fallback automático para o motor determinístico em caso de indisponibilidade, timeout ou resposta inválida.

---

## Arquitetura de Segurança do Sandbox

Cada execução (`run`, `submit` e `playground/run`) utiliza [backend/app/services/sandbox_runner.py](backend/app/services/sandbox_runner.py) com **Zero Trust** no código submetido:

- **Endurecimento Docker (`pra-python-sandbox:latest`)**:
  - `--network none` (sem rede/sockets externos)
  - `--read-only` + `--tmpfs /tmp:rw,noexec,nosuid,size=64m`
  - `--cap-drop ALL` e `--security-opt no-new-privileges:true`
  - `--user 10001:10001` (usuário não-root)
  - `--pids-limit 64`, `--cpus 1.0`, `--memory <limit>m --memory-swap <limit>m`
  - `--ulimit` de CPU, tamanho máximo de arquivo (`10 MiB`) e descritores (`64`)
  - `solution.py` montado em `/workspace/solution.py:ro`, traces opcionais em `/workspace/traces:ro` e threads matemáticas travadas em `1` (`OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `MKL_NUM_THREADS=1`, `NUMEXPR_NUM_THREADS=1`, `VECLIB_MAXIMUM_THREADS=1`, `TORCH_NUM_THREADS=1`).
- **Isolamento Supervisor–Worker em [sandbox/runner_harness.py](sandbox/runner_harness.py)**:
  - O processo supervisor confiável executa `prctl(PR_SET_DUMPABLE, 0)` para impedir leitura de `/proc/<ppid>/mem` ou `ptrace` pelo código do aluno, retém o `nonce` criptográfico de 256 bits exclusivamente em sua memória e lança um processo filho `--worker` sem jamais repassar o `nonce`.
  - A comunicação entre supervisor e worker ocorre por um pipe anônimo exclusivo (`os.pipe` + `selectors`) com watchdog de timeout; no host, um timeout excedido aciona `docker rm -f`.
  - O resultado estruturado é autenticado com delimitadores `__PRA_RESULT_<NONCE>__ ... __PRA_END_<NONCE>__`, bloqueando spoofing via `print()`.
- **Fallback Bubblewrap (`bwrap`)**:
  - Quando o daemon Docker não está acessível (`PRA_SANDBOX_BACKEND=auto` ou `bwrap`), `BwrapSandboxRunner` aplica `--unshare-all --unshare-net --uid 10001 --gid 10001 --cap-drop ALL --die-with-parent --new-session --clearenv`, monta `/workspace` e `/workspace/traces` estritamente com `--ro-bind`, isola `/tmp` com `--tmpfs`, impõe `resource.setrlimit` e mantém o mesmo protocolo supervisor–worker + `nonce`.

---

## Regras Pedagógicas, Gamificação e Backup

- **Pontuação por Dificuldade**:
  - `very_easy`: `10 XP` | `easy`: `20 XP` | `intermediate`: `35 XP` | `challenge` (M0) / `hard` (M1–M8): `50 XP` | `advanced` (M1–M8): `75 XP` | `project`: `150–300 XP`.
  - O **Módulo 0 (`mod_00`)** possui 40 exercícios (`12 × very_easy`, `12 × easy`, `10 × intermediate`, `6 × challenge` = `1.010 XP`) + `m00-proj` (`150 XP`) com execução em modo script (`print()`/`input()`). Os **Módulos 1–8 (`mod_01`–`mod_08`)** têm distribuição fixa de 10 exercícios (`2` por dificuldade) + 1 projeto (`m0X-proj`).
- **0 XP por Navegação/Leitura de Lições**: Marcar uma lição como lida (`POST /api/modules/{module_id}/lessons/{lesson_id}/read`) grava apenas acompanhamento em `lesson_reads`, concede **`0 XP`** e não desbloqueia módulos.
- **Anti-duplicação Contábil**: A tabela `xp_ledger` possui `UNIQUE (user_id, source_type, source_id)` aceitando somente `source_type IN ('exercise', 'project', 'achievement')`. Reenvios de exercícios já aprovados nunca multiplicam XP.
- **Níveis e Conquistas**: **12 níveis** progressivos (`Lv.1 = 0 XP` até `Lv.12 = 4.700 XP`) definidos em [content/levels.json](content/levels.json) e **18 conquistas** (`1.025 XP` bônus) definidas em [content/achievements.json](content/achievements.json).
- **Desbloqueio e Maestria**:
  - `mod_00` (Python para Iniciantes) começa desbloqueado e libera `mod_01` ao atingir **`>= 28/40`** exercícios aprovados (com regra de *grandfathering* preservando o acesso de estudantes que já tinham progresso aprovado em `mod_01`+); `mod_02`..`mod_08` são liberados ao atingir **`>= 7/10`** exercícios regulares aprovados no módulo anterior.
  - Maestria do módulo exige **`>= 32/40`** (M0) ou **`>= 8/10`** (M1–M8) exercícios aprovados **e** aprovação do projeto prático.
- **Dicas e Gabarito Condicional**: Cada desafio oferece até **3 níveis de dicas** (`POST /api/exercises/{id}/hints/unlock`). A solução de referência (`GET /api/exercises/{id}/solution`) só é liberada após aprovação (`status == "passed"`) ou após **`>= 3` tentativas falhas** (`403 Forbidden` antes disso).
- **Backup, Snapshots e Restauração**:
  - Exportação/restauração SQLite binária consistente (`GET /api/backup/export`, `POST /api/backup/restore`).
  - Exportação/restauração portátil em **JSON** com verificação `checksum_sha256` canônico das 8 tabelas (`GET /api/backup/export/json`, `POST /api/backup/restore/json`).
  - Snapshots locais versionados em `data/backups/` (`GET/POST /api/backup/snapshots`, `POST /api/backup/snapshots/{snapshot_id}/restore`).

---

## Testes e Verificação

| Comando | Escopo |
| :--- | :--- |
| `make test` | Executa em série a suíte não-E2E (`39` testes em `~24.2s`: schema, segurança sandbox, gamificação + grandfathering, integração API, Tutor M0/melhorias). |
| `make test-e2e` | Executa `backend/tests/test_all_solutions_e2e.py -n auto` (`pytest-xdist`), validando em paralelo as **129 soluções de referência** (`130` testes em `31.90s`). |
| `./scripts/verify_all.sh` | Gate completo (`make verify-all`): valida `pra-python-sandbox:latest`, executa `pnpm exec tsc --noEmit && pnpm build`, roda os `39` testes não-E2E em série e `test_all_solutions_e2e.py -n auto` (`169` testes totais). |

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
   - Execute `backend/.venv/bin/pytest backend/tests/test_content_schema.py && backend/.venv/bin/pytest backend/tests/test_all_solutions_e2e.py -n auto -v` para garantir integridade de schema, referências de conceitos e aprovação de 100% das soluções no sandbox.

---

## Documentação Relacionada

- [ARCHITECTURE.md](ARCHITECTURE.md) — Arquitetura, DDL das 8 tabelas SQLite WAL, schemas JSON, contratos REST e modelo de segurança do sandbox.
- [DECISIONS.md](DECISIONS.md) — Registros de Decisão Arquitetural (`ADR-001` a `ADR-008`).
- [TASKS.md](TASKS.md) — Plano de execução por fases e agentes.
- [CONTENT_STATUS.md](CONTENT_STATUS.md) — Matriz de conteúdo dos 9 módulos (`mod_00`–`mod_08`).
- [PROJECT_STATUS.md](PROJECT_STATUS.md) — Estado consolidado do projeto e ambiente verificado.
- [TEST_REPORT.md](TEST_REPORT.md) — Evidências de testes e execução E2E.
