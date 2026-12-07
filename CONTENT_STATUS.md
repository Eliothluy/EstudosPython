# CONTENT_STATUS — Matriz de Conteúdo Educacional (`mod_01`–`mod_08`)

Acompanhamento de autoria e validação dos **8 módulos** e artefatos de gamificação da **Python Research Academy**.

## Padrão Alvo por Módulo

- **Estrutura de Arquivos**: `content/modules/mod_0X/{module.json, exercises.json, project.json}`.
- **Lições (`module.json -> lessons[]`)**: Mínimo de **4 lições** por módulo com `content_markdown` (KaTeX `$...$` / `$$...$$`) e `code_examples[]`. Leitura de lição concede **`0 XP`** e não desbloqueia módulo.
- **Exercícios (`exercises.json`)**: Exatamente **10 exercícios** (`m0X-ex01`..`m0X-ex10`) por módulo com distribuição fixa:
  - `2` × `very_easy` (`10 XP` cada = `20 XP`)
  - `2` × `easy` (`20 XP` cada = `40 XP`)
  - `2` × `intermediate` (`35 XP` cada = `70 XP`)
  - `2` × `hard` (`50 XP` cada = `100 XP`)
  - `2` × `advanced` (`75 XP` cada = `150 XP`)
  - Requisito por exercício: `>= 2` `public_tests[]`, `>= 3` `hidden_tests[]`, `3` níveis de dicas (`hints[]`), `reference_solution` e `solution_explanation`.
- **Projeto Prático (`project.json`)**: **1 projeto** (`m0X-proj`, `difficulty: "project"`) por módulo entre **`150` e `300 XP`**, com `>= 3` `public_tests[]` e `>= 4` `hidden_tests[]`.
- **Critérios de Progressão**: `unlock_next_min_exercises: 7`, `mastery_min_exercises: 8`, `require_project_for_mastery: true`.
- **Total Global Alvo**: `>= 32` lições + `80` exercícios (`3040 XP`) + `8` projetos (`1775 XP`) = **`88` soluções de referência executáveis (`4815 XP` base)**.

---

## Matriz dos 8 Módulos Oficiais

| Pasta | ID Oficial | Ordem | Título | Agentes | Lições (`>=4`) | `very_easy` (10) | `easy` (20) | `intermediate` (35) | `hard` (50) | `advanced` (75) | Exercícios | Projeto (`m0X-proj`) | Sandbox E2E | Status |
| :--- | :--- | :-: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `mod_01` | `mod-01-python-fundamentals` | 1 | Programação Python | Ag. 3, 4, 9 | 5/4+ | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 10/10 | 1/1 (150 XP) | 11/11 | `Validado (Docker + ORAN)` |
| `mod_02` | `mod-02-oop` | 2 | Programação Orientada a Objetos | Ag. 3, 4, 9 | 5/4+ | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 10/10 | 1/1 (175 XP) | 11/11 | `Validado (Docker + ORAN)` |
| `mod_03` | `mod-03-scientific-computing` | 3 | Computação Científica (NumPy, SciPy, Álgebra Linear, Otimização) | Ag. 3, 4, 9 | 5/4+ | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 10/10 | 1/1 (200 XP) | 11/11 | `Validado (Docker + ORAN)` |
| `mod_04` | `mod-04-statistics-data-analysis` | 4 | Estatística e Análise de Dados (Pandas, Testes de Hipótese, QoS/KPMs) | Ag. 3, 4, 9 | 5/4+ | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 10/10 | 1/1 (200 XP) | 11/11 | `Validado (Docker + ORAN)` |
| `mod_05` | `mod-05-machine-learning` | 5 | Machine Learning (Scikit-Learn, Prevenção de Leakage, Séries/Tabular) | Ag. 3, 4, 9 | 5/4+ | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 10/10 | 1/1 (225 XP) | 11/11 | `Validado (Docker + ORAN)` |
| `mod_06` | `mod-06-deep-learning` | 6 | Deep Learning (PyTorch, Autograd, MLP/Conv1d/LSTM/Attention) | Ag. 3, 4, 9 | 5/4+ | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 10/10 | 1/1 (250 XP) | 11/11 | `Validado (Docker + ORAN)` |
| `mod_07` | `mod-07-reinforcement-learning` | 7 | Reinforcement Learning (MDP, Bellman, UCB1, Q-Learning, SARSA, DQN, REINFORCE) | Ag. 3, 4, 9 | 5/4+ | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 10/10 | 1/1 (275 XP) | 11/11 | `Validado (Docker + ORAN)` |
| `mod_08` | `mod-08-oran-5g-6g-ns3` | 8 | Aplicações em 5G/6G, Open RAN e NS-3 (Near-RT/Non-RT RIC, xApps/rApps, E2SM-KPM, 5G-LENA, Slicing) | Ag. 3, 4, 9 | 5/4+ | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 10/10 | 1/1 (300 XP) | 11/11 | `Validado (Docker + ORAN)` |
| **TOTAL** | **8 Módulos** | **1–8** | **Trilha Completa** | **Ag. 3, 4, 9** | **40/32+** | **16/16** | **16/16** | **16/16** | **16/16** | **16/16** | **80/80** | **8/8 (1775 XP)** | **88/88** | **`Validado (Docker + ORAN)`** |

---

## Catálogo Global de Gamificação e Conceitos

| Artefato | Caminho | Especificação Alvo | Responsável | Status |
| :--- | :--- | :--- | :--- | :--- |
| Escala de Níveis | `content/levels.json` | **12 níveis** (`0, 100, 250, 450, 750, 1150, 1650, 2250, 2950, 3650, 4250, 4700` XP) | Agente 7 | `Concluído` |
| Conquistas | `content/achievements.json` | **16 conquistas** oficiais | Agente 7 | `Concluído` |
| Taxonomia de Conceitos | `content/concepts.json` | 59 conceitos científicos, RL e 5G/Open RAN + fórmulas KaTeX | Agentes 5 & 9 | `Concluído` |
