# CONTENT_STATUS — Matriz de Conteúdo Educacional (`mod_00`–`mod_08`)

Acompanhamento de autoria e validação dos **9 módulos** (Módulo 0 Introdutório + 8 módulos da trilha de pesquisa) e artefatos de gamificação da **Python Research Academy**.

## Padrão Alvo por Módulo

- **Estrutura de Arquivos**: `content/modules/mod_0X/{module.json, exercises.json, project.json}`.
- **Lições (`module.json -> lessons[]`)**: Mínimo de **4 lições** (`10` unidades no Módulo 0 e `5` lições por módulo em `mod_01`–`mod_08`) com `content_markdown` (KaTeX `$...$` / `$$...$$`) e `code_examples[]`. Leitura de lição concede **`0 XP`** e não desbloqueia módulo.
- **Exercícios (`exercises.json`)**:
  - **Módulo 0 (`mod_00`, onboarding)**: **40 exercícios** (`m00-ex01`..`m00-ex40`, 4 por unidade): `12 × very_easy` (`10 XP`), `12 × easy` (`20 XP`), `10 × intermediate` (`35 XP`) e `6 × challenge` (`50 XP`) = `1010 XP`. Desbloqueia `mod_01` com `>= 28/40`; maestria com `>= 32/40 + m00-proj`.
  - **Módulos 1–8 (`mod_01`–`mod_08`)**: Exatamente **10 exercícios** (`m0X-ex01`..`m0X-ex10`) por módulo com distribuição fixa (`2 × very_easy`, `2 × easy`, `2 × intermediate`, `2 × hard`, `2 × advanced`) = `380 XP/módulo`. Desbloqueio com `>= 7/10`; maestria com `>= 8/10 + m0X-proj`.
  - Requisito por exercício: `>= 2` `public_tests[]`, `>= 3` `hidden_tests[]`, `3` níveis de dicas (`hints[]`), `reference_solution` e `solution_explanation`.
- **Projeto Prático (`project.json`)**: **1 projeto** (`m0X-proj`, `difficulty: "project"`) por módulo entre **`150` e `300 XP`**, com `>= 3` `public_tests[]` e `>= 4` `hidden_tests[]`.
- **Critérios de Progressão**: M0 `>= 28/40` (`mastery: 32 + m00-proj`), M1–M8 `>= 7/10` (`mastery: 8 + m0X-proj`), com regra de *grandfathering* preservando progresso existente.
- **Total Global Alvo**: `50` lições + `120` exercícios (`4050 XP`) + `9` projetos (`1925 XP`) = **`129` soluções de referência executáveis (`5975 XP` base + `1025 XP` bônus de conquistas)**.

---

## Matriz dos 9 Módulos Oficiais

| Pasta | ID Oficial | Ordem | Título | Agentes | Lições (`>=4`) | `very_easy` (10) | `easy` (20) | `intermediate` (35) | `hard`/`challenge` (50) | `advanced` (75) | Exercícios | Projeto (`m0X-proj`) | Sandbox E2E | Status |
| :--- | :--- | :-: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `mod_00` | `mod-00-python-beginners` | 0 | Módulo 0 — Python para Iniciantes | Módulo 0 Onboarding | 10/4+ | 12/12 | 12/12 | 10/10 | 6/6 (`challenge`) | — | 40/40 | 1/1 (150 XP) | 41/41 | `Validado (Docker Script)` |
| `mod_01` | `mod-01-python-fundamentals` | 1 | Programação Python | Ag. 3, 4, 9 | 5/4+ | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 10/10 | 1/1 (150 XP) | 11/11 | `Validado (Docker + ORAN)` |
| `mod_02` | `mod-02-oop` | 2 | Programação Orientada a Objetos | Ag. 3, 4, 9 | 5/4+ | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 10/10 | 1/1 (175 XP) | 11/11 | `Validado (Docker + ORAN)` |
| `mod_03` | `mod-03-scientific-computing` | 3 | Computação Científica (NumPy, SciPy, Álgebra Linear, Otimização) | Ag. 3, 4, 9 | 5/4+ | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 10/10 | 1/1 (200 XP) | 11/11 | `Validado (Docker + ORAN)` |
| `mod_04` | `mod-04-statistics-data-analysis` | 4 | Estatística e Análise de Dados (Pandas, Testes de Hipótese, QoS/KPMs) | Ag. 3, 4, 9 | 5/4+ | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 10/10 | 1/1 (200 XP) | 11/11 | `Validado (Docker + ORAN)` |
| `mod_05` | `mod-05-machine-learning` | 5 | Machine Learning (Scikit-Learn, Prevenção de Leakage, Séries/Tabular) | Ag. 3, 4, 9 | 5/4+ | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 10/10 | 1/1 (225 XP) | 11/11 | `Validado (Docker + ORAN)` |
| `mod_06` | `mod-06-deep-learning` | 6 | Deep Learning (PyTorch, Autograd, MLP/Conv1d/LSTM/Attention) | Ag. 3, 4, 9 | 5/4+ | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 10/10 | 1/1 (250 XP) | 11/11 | `Validado (Docker + ORAN)` |
| `mod_07` | `mod-07-reinforcement-learning` | 7 | Reinforcement Learning (MDP, Bellman, UCB1, Q-Learning, SARSA, DQN, REINFORCE) | Ag. 3, 4, 9 | 5/4+ | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 10/10 | 1/1 (275 XP) | 11/11 | `Validado (Docker + ORAN)` |
| `mod_08` | `mod-08-oran-5g-6g-ns3` | 8 | Aplicações em 5G/6G, Open RAN e NS-3 (Near-RT/Non-RT RIC, xApps/rApps, E2SM-KPM, 5G-LENA, Slicing) | Ag. 3, 4, 9 | 5/4+ | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 10/10 | 1/1 (300 XP) | 11/11 | `Validado (Docker + ORAN)` |
| **TOTAL** | **9 Módulos** | **0–8** | **Trilha Completa** | **Ag. 3, 4, 9 + M0** | **50/36+** | **28/28** | **28/28** | **26/26** | **22/22** | **16/16** | **120/120** | **9/9 (1925 XP)** | **129/129** | **`Validado (Docker + ORAN)`** |

---

## Catálogo Global de Gamificação e Conceitos

| Artefato | Caminho | Especificação Alvo | Responsável | Status |
| :--- | :--- | :--- | :--- | :--- |
| Escala de Níveis | `content/levels.json` | **12 níveis** (`0, 100, 250, 450, 750, 1150, 1650, 2250, 2950, 3650, 4250, 4700` XP) | Agente 7 | `Concluído` |
| Conquistas | `content/achievements.json` | **18 conquistas** oficiais (`1025 XP` bônus) | Agente 7 + M0 | `Concluído` |
| Taxonomia de Conceitos | `content/concepts.json` | **69 conceitos** (`10 py0_*` para iniciantes + `59` científicos, RL e 5G/Open RAN + KaTeX) | Agentes 5 & 9 + M0 | `Concluído` |
