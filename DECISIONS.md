# DECISIONS — Architecture Decision Records (ADRs)

Registro das decisões arquiteturais fundamentais da plataforma **Python Research Academy**.

---

## ADR-001: Backend FastAPI + SQLite em Modo WAL

- **Status**: Aceito
- **Contexto**: A plataforma opera como uma academia científica local-first para pesquisa em Python, IA/RL e **5G/6G, Open RAN e NS-3**, exigindo baixa latência, zero dependência de bancos externos e exportação/restauração portátil do progresso em arquivo único.
- **Decisão**: Utilizar **Python 3.12 + FastAPI + Pydantic v2** com **SQLite 3** configurado com `PRAGMA journal_mode=WAL`, `PRAGMA synchronous=NORMAL`, `PRAGMA foreign_keys=ON` e `PRAGMA busy_timeout=5000`, estruturado em 8 tabelas normalizadas (`users`, `exercise_progress`, `submissions`, `xp_ledger`, `user_achievements`, `lesson_reads`, `concept_mastery`, `backups_log`).
- **Alternativas Consideradas**:
  - *PostgreSQL + Docker Compose*: Overhead operacional desnecessário para uso individual local e exportação mais complexa.
  - *SQLite em modo Journal padrão (`DELETE`)*: Bloqueios entre leitura de dashboard e gravação de submissões.
- **Consequências**:
  - **Positivas**: Leituras concorrentes sem bloqueio de escrita; transações ACID; backups e snapshots consistentes via `sqlite3.Connection.backup()` + verificação `checksum_sha256`.
  - **Negativas**: Escrita massiva multi-tenant limitada a nó único, adequada ao perfil local-first de pesquisa.

---

## ADR-002: Docker Sandbox Efêmero (`pra-python-sandbox:latest`) com `stdin` + `nonce` vs Execução Local

- **Status**: Aceito
- **Contexto**: Os exercícios executam código arbitrário com NumPy, SciPy, Pandas, Scikit-Learn e PyTorch. Executar código do aluno diretamente no processo FastAPI via `exec()` ou montar arquivos de teste no container expõe o host a RCE, leitura de `hidden_tests`/`reference_solution`, exfiltração de rede, fork bombs e spoofing de resultados.
- **Decisão**: Executar cada tentativa em container **Docker efêmero não-root** (`pra-python-sandbox:latest`) via `backend/app/services/sandbox_runner.py` com `--rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges:true --user 10001:10001 --pids-limit 64 --memory <limit>m`, enviando código e testes via `stdin` para `sandbox/runner_harness.py`, validando a saída por `nonce` criptográfico de 256 bits (`secrets.token_hex(32)`) e fixando `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `MKL_NUM_THREADS=1`, `TORCH_NUM_THREADS=1`.
- **Alternativas Consideradas**:
  - *`exec()` local no backend*: Inseguro e sem contenção de memória, threads ou fork bombs.
  - *Bind-mount de diretórios temporários com testes em disco*: Código submetido pode inspecionar testes ocultos ou adulterar arquivos de saída.
- **Consequências**:
  - **Positivas**: Isolamento forte de rede, filesystem, PIDs e memória; casos ocultos nunca tocam o disco; saída impossível de falsificar por `print()`.
  - **Negativas**: Overhead de inicialização por container (~100–300 ms) e necessidade de build prévio da imagem `pra-python-sandbox:latest`.

---

## ADR-003: Fallback Bubblewrap (`bwrap`) Quando Docker Estiver Indisponível

- **Status**: Aceito
- **Contexto**: Em ambientes CI sem Docker-in-Docker ou estações onde o daemon Docker está indisponível, bloquear totalmente o `sandbox_runner.py` impediria a validação de código e os testes automatizados.
- **Decisão**: Prover fallback automático no `backend/app/services/sandbox_runner.py` usando **Bubblewrap (`bwrap`)** com `--unshare-all`, `--die-with-parent`, `--ro-bind`, `--tmpfs /tmp`, `resource.setrlimit` e `THREADS=1`, preservando exatamente o mesmo protocolo `stdin` + `nonce` com `sandbox/runner_harness.py` e registrando `sandbox_engine = "bwrap"` na tabela `submissions`.
- **Alternativas Consideradas**:
  - *Fallback para `subprocess` Python puro*: Perderia isolamento de rede e filesystem.
  - *Falhar sem fallback*: Impossibilita operação em ambientes sem Docker daemon.
- **Consequências**:
  - **Positivas**: Continuidade operacional e testabilidade em ambientes restritos mantendo sigilo de `hidden_tests` e isolamento de rede/mount.
  - **Negativas**: `bwrap` não aplica cgroups v2 completos de memória como o Docker; Docker permanece o engine primário recomendado.

---

## ADR-004: Frontend React 19 + TypeScript + Vite + pnpm + CodeMirror 6 + KaTeX

- **Status**: Aceito
- **Contexto**: A interface precisa de editor Python responsivo para longas sessões de pesquisa, renderização ágil de dezenas de fórmulas matemáticas (Bellman, gradientes PyTorch, métricas 5G/Open RAN E2SM-KPM) e build leve gerenciado com `pnpm`.
- **Decisão**: Construir a SPA com **React 19 + TypeScript (strict) + Vite + pnpm**, adotando **CodeMirror 6** para o editor de código e **KaTeX** para renderização matemática inline/bloco em Markdown.
- **Alternativas Consideradas**:
  - *Monaco Editor*: Bundle muito maior e configuração mais pesada de workers no Vite.
  - *MathJax*: Renderização assíncrona mais lenta em páginas de lição extensas.
- **Consequências**:
  - **Positivas**: Inicialização rápida, bundle enxuto, tipagem ponta a ponta alinhada aos schemas FastAPI e renderização matemática instantânea.
  - **Negativas**: Menos recursos pesados de IDE completa (LSP remoto) no browser, compensados pelo feedback detalhado do `runner_harness.py` e dicas em 3 níveis.

---

## ADR-005: Anti-duplicação de XP via `UNIQUE` em `xp_ledger` e Aprendizagem Demonstrada (`0 XP` por Leitura)

- **Status**: Aceito
- **Contexto**: Cliques duplos, retentativas ou reenvio de exercícios já concluídos não podem multiplicar XP. Além disso, marcar lições como lidas não comprova domínio prático de programação ou pesquisa.
- **Decisão**:
  1. Modelar `xp_ledger` como razão contábil append-only com `UNIQUE (user_id, source_type, source_id)` e `source_type IN ('exercise', 'project', 'achievement')`, usando `INSERT OR IGNORE` em transação atômica. O XP total do usuário é calculado diretamente da soma de `xp_ledger`.
  2. Definir que **leitura de lições (`lesson_reads`) concede `0 XP` e não desbloqueia módulos**; apenas aprendizagem demonstrada por testes aprovados concede XP (`very_easy=10`, `easy=20`, `intermediate=35`, `hard=50`, `advanced=75`, `project=150..300`) e promove avanço nos **12 níveis** (0 a 4700 XP).
- **Alternativas Consideradas**:
  - *Conceder XP por leitura de texto ou checar duplicidade só em memória*: Permitiria farming de XP clicando em lições sem programar e criaria risco de race condition.
- **Consequências**:
  - **Positivas**: Integridade matemática e pedagógica absoluta; impossibilidade física de XP duplicado ou inflado artificialmente.
  - **Negativas**: Exige clareza na UI para comunicar que leitura de lição é acompanhamento de estudo sem pontuação XP.

---

## ADR-006: Desbloqueio Progressivo por Mérito (`>= 7/10`) e Liberação Condicional de Gabarito

- **Status**: Aceito
- **Contexto**: A trilha evolui de Fundamentos Python (`mod_01`) até Aplicações em 5G/6G, Open RAN e NS-3 (`mod_08`). Travar módulos em 10/10 pode desmotivar por um único desafio `advanced`, enquanto liberar tudo ou mostrar gabaritos antes da hora reduz o aprendizado ativo.
- **Decisão**:
  1. Desbloquear `mod_0k` (`k >= 2`) quando o usuário atingir **`unlock_next_min_exercises: 7`** (de 10 exercícios aprovados) em `mod_0(k-1)`, mantendo `mastery_min_exercises: 8` + `require_project_for_mastery: true` para maestria completa do módulo.
  2. Bloquear `GET /api/exercises/{exercise_id}/solution` com `403 Forbidden` até que `status == "passed"` ou `failed_attempts_count >= 3`.
- **Alternativas Consideradas**:
  - *Exigir 10/10 para desbloquear ou liberar gabarito livremente*: Muito punitivo no desbloqueio ou permissivo demais com soluções prontas.
- **Consequências**:
  - **Positivas**: Equilibra progressão contínua (70% de domínio demonstrado) com estímulo real à resolução autônoma antes de consultar `reference_solution`.
  - **Negativas**: Requer exibição transparente na UI dos limiares (`7/10` para desbloqueio, `8/10 + projeto` para maestria, `3` tentativas falhas para liberar gabarito).

---

## ADR-007: Isolamento Supervisor–Worker (`PR_SET_DUMPABLE=0`) no `runner_harness.py` e `/workspace` Read-Only no Fallback `bwrap`

- **Status**: Aceito
- **Contexto**: Em uma arquitetura onde o código submetido pelo aluno e os casos de teste rodam no mesmo processo que recebe o `nonce` criptográfico de autenticação via `stdin`, código malicioso poderia tentar inspecionar frames da pilha (`inspect.currentframe()`), objetos vivos (`gc.get_objects()`), `/proc/self/mem` ou anexar via `ptrace` para vazar o `nonce` e forjar um bloco `__PRA_RESULT_<NONCE>__` no `stdout`. Adicionalmente, no fallback Bubblewrap (`bwrap`), permitir montagem gravável em `/workspace` criaria divergência de superfície de ataque em relação ao Docker (`--read-only` + `/workspace/solution.py:ro`).
- **Decisão**:
  1. **Separação Supervisor–Worker em `sandbox/runner_harness.py`**:
     - O processo **supervisor (`main`)** executa `libc.prctl(PR_SET_DUMPABLE, 0)` antes de criar o filho, bloqueando leitura de `/proc/<ppid>/mem` e anexação `ptrace` pelo worker.
     - O supervisor lê o `stdin`, extrai e remove o `nonce` (`payload.pop("nonce")`), cria um pipe anônimo exclusivo (`os.pipe()`) e inicia o processo filho `--worker <write_fd>` (via `pass_fds=(write_fd,)`), **sem jamais transmitir ou expor o `nonce` ao worker**.
     - A comunicação entre supervisor e worker é multiplexada via `selectors.DefaultSelector()` com limites de buffer (`1 MiB` para o resultado JSON no pipe exclusivo e `64 KiB` para `stdout`/`stderr`) e watchdog de timeout (`timeout_seconds + 2.0`s). Somente o supervisor emite `__PRA_RESULT_<NONCE>__ ... __PRA_END_<NONCE>__` no `stdout` real após validar o JSON retornado pelo pipe.
  2. **`/workspace` estritamente `--ro-bind` no fallback `bwrap`**:
     - `BwrapSandboxRunner` cria o diretório temporário com permissão `0o555` (`solution.py` com `0o444`) e o monta exclusivamente com `--ro-bind <tmp_dir> /workspace`, restringindo escritas efêmeras apenas ao `--tmpfs /tmp`.
- **Alternativas Consideradas**:
  - *Manter execução em processo único removendo a variável `nonce` antes do `exec()`*: Vulnerável a inspeção residual de heap/frames ou extensões nativas dentro do mesmo espaço de endereçamento.
  - *Bind gravável em `/workspace` no fallback `bwrap`*: Quebraria paridade com a política read-only do container Docker.
- **Consequências**:
  - **Positivas**: O `nonce` nunca coexiste no mesmo espaço de endereçamento nem nos descritores do código não confiável; código do aluno não consegue falsificar o resultado pelo `stdout`; paridade de `/workspace` somente leitura entre Docker e `bwrap`.
  - **Negativas**: Pequeno custo adicional de spawn de subprocesso Python para o worker (~20–40 ms) e necessidade de `prctl` no kernel Linux (com fallback silencioso caso indisponível fora do Linux).
