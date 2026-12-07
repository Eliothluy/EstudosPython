import { useCallback, useEffect, useId, useRef, useState, type KeyboardEvent } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  Award,
  BookOpen,
  CheckCircle2,
  Clock,
  Cpu,
  FileCode2,
  KeyRound,
  Lightbulb,
  ListChecks,
  Lock,
  Play,
  RefreshCw,
  RotateCcw,
  Save,
  Send,
  ShieldCheck,
  Sparkles,
  Terminal,
  Trophy,
  Unlock,
} from 'lucide-react';
import {
  ApiError,
  getExerciseDetail,
  getExerciseSolution,
  requestSocraticTutor,
  runExercise,
  saveExerciseDraft,
  submitExercise,
  unlockNextHint,
} from '../api/client';
import type {
  ExerciseDetailResponse,
  RunResponse,
  SolutionResponse,
  SubmissionResponse,
  TutorResponse,
} from '../api/types';
import { CodeEditor } from '../components/CodeEditor';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { CopyCodeButton } from '../components/CopyCodeButton';
import { DifficultyBadge } from '../components/DifficultyBadge';
import { triggerTelemetryRefresh, useLayoutTelemetry } from '../components/Layout';
import { MarkdownView } from '../components/MarkdownView';
import {
  PedagogicalFeedback,
  SocraticTutorPanel,
} from '../components/PedagogicalFeedback';
import { useToast } from '../components/ToastHost';
import { useDocumentTitle } from '../utils/useDocumentTitle';

type WorkspaceTab = 'statement' | 'hints' | 'solution';

type ExecutionOutcome =
  | { kind: 'run'; data: RunResponse }
  | { kind: 'submit'; data: SubmissionResponse; leveledUp: boolean };

const TAB_ITEMS: Array<{ id: WorkspaceTab; label: string }> = [
  { id: 'statement', label: 'Enunciado & Critérios' },
  { id: 'hints', label: 'Dicas Progressivas' },
  { id: 'solution', label: 'Solução Protegida' },
];

function formatExerciseStatus(status: string): string {
  if (status === 'passed') return 'Aprovado';
  if (status === 'in_progress') return 'Em andamento';
  return 'Não iniciado';
}

export function ExerciseWorkspacePage() {
  const { exerciseId = '' } = useParams<{ exerciseId: string }>();
  const { showToast } = useToast();
  const telemetry = useLayoutTelemetry();
  const baseId = useId();

  const [exercise, setExercise] = useState<ExerciseDetailResponse | null>(null);
  const [code, setCode] = useState('');
  const [savedCode, setSavedCode] = useState('');
  const [hasPersistedDraft, setHasPersistedDraft] = useState(false);
  const [lastDraftSavedAt, setLastDraftSavedAt] = useState<string | null>(null);

  const [activeTab, setActiveTab] = useState<WorkspaceTab>('statement');
  const [outcome, setOutcome] = useState<ExecutionOutcome | null>(null);

  const [loading, setLoading] = useState(Boolean(exerciseId));
  const [savingDraft, setSavingDraft] = useState(false);
  const [running, setRunning] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [unlockingHint, setUnlockingHint] = useState(false);

  const [solution, setSolution] = useState<SolutionResponse | null>(null);
  const [solutionLoading, setSolutionLoading] = useState(false);
  const [solutionError, setSolutionError] = useState<string | null>(null);

  const [confirmResetOpen, setConfirmResetOpen] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // Orientador Socrático Híbrido state
  const [tutorQuestion, setTutorQuestion] = useState('');
  const [tutorLoading, setTutorLoading] = useState(false);
  const [tutorError, setTutorError] = useState<string | null>(null);
  const [tutorResponse, setTutorResponse] = useState<TutorResponse | null>(null);

  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);

  useDocumentTitle(exercise ? exercise.title : 'Workspace de Exercício');

  const loadExercise = useCallback(
    async (signal?: AbortSignal) => {
      if (!exerciseId) return;
      setLoading(true);
      setErrorMessage(null);
      try {
        const response = await getExerciseDetail(exerciseId, signal);
        if (!signal?.aborted) {
          setExercise(response);
          const initialCode = response.last_code ?? response.starter_code;
          setCode(initialCode);
          setSavedCode(initialCode);
          setHasPersistedDraft(response.last_code !== null);
        }
      } catch (error) {
        if (signal?.aborted) return;
        const message =
          error instanceof ApiError
            ? error.detail
            : 'Não foi possível carregar os dados do exercício.';
        setErrorMessage(message);
        setExercise(null);
      } finally {
        if (!signal?.aborted) {
          setLoading(false);
        }
      }
    },
    [exerciseId],
  );

  useEffect(() => {
    setActiveTab('statement');
    setOutcome(null);
    setSolution(null);
    setSolutionError(null);
    setConfirmResetOpen(false);
    setLastDraftSavedAt(null);
    setTutorQuestion('');
    setTutorResponse(null);
    setTutorError(null);

    const controller = new AbortController();
    void loadExercise(controller.signal);
    return () => controller.abort();
  }, [loadExercise]);

  const fetchSolution = useCallback(
    async (signal?: AbortSignal) => {
      if (!exercise || !exercise.solution_available) return;
      setSolutionLoading(true);
      setSolutionError(null);
      try {
        const res = await getExerciseSolution(exercise.id, signal);
        if (!signal?.aborted) {
          setSolution(res);
        }
      } catch (error) {
        if (signal?.aborted) return;
        setSolutionError(
          error instanceof ApiError
            ? error.detail
            : 'Não foi possível carregar a solução protegida.',
        );
      } finally {
        if (!signal?.aborted) {
          setSolutionLoading(false);
        }
      }
    },
    [exercise],
  );

  useEffect(() => {
    if (
      activeTab !== 'solution' ||
      !exercise?.solution_available ||
      solution !== null ||
      solutionLoading ||
      solutionError !== null
    ) {
      return;
    }
    const controller = new AbortController();
    void fetchSolution(controller.signal);
    return () => controller.abort();
  }, [activeTab, exercise?.solution_available, fetchSolution, solution, solutionError, solutionLoading]);

  const isBusy = running || submitting;
  const isDirty = code !== savedCode;

  const handleSaveDraft = useCallback(async () => {
    if (!exercise || savingDraft || isBusy) return;
    setSavingDraft(true);
    try {
      const saved = await saveExerciseDraft(exercise.id, code);
      setSavedCode(saved.last_code);
      setHasPersistedDraft(true);
      setLastDraftSavedAt(saved.updated_at);
      setExercise((prev) =>
        prev
          ? {
              ...prev,
              status: saved.status,
              last_code: saved.last_code,
            }
          : prev,
      );
      showToast({
        title: 'Rascunho salvo',
        description: 'Código preservado em exercise_progress sem consumir tentativa.',
        variant: 'info',
      });
    } catch (error) {
      showToast({
        title: 'Erro ao salvar rascunho',
        description:
          error instanceof ApiError ? error.detail : 'Falha ao salvar rascunho no backend.',
        variant: 'error',
      });
    } finally {
      setSavingDraft(false);
    }
  }, [code, exercise, isBusy, savingDraft, showToast]);

  const handleConfirmReset = () => {
    setConfirmResetOpen(false);
    if (!exercise) return;
    setCode(exercise.starter_code);
    showToast({
      title: 'Código inicial restaurado',
      description: 'O editor foi revertido para o template inicial do exercício.',
      variant: 'info',
    });
  };

  const handleRun = useCallback(async () => {
    if (!exercise || isBusy) return;
    setRunning(true);
    try {
      const res = await runExercise(exercise.id, code);
      setOutcome({ kind: 'run', data: res });
      showToast({
        title: res.passed ? 'Testes públicos aprovados' : 'Falha em testes públicos',
        description: `${res.public_passed}/${res.public_total} testes públicos em ${res.execution_time_ms.toFixed(0)} ms (${res.sandbox_engine}).`,
        variant: res.passed ? 'success' : 'warning',
      });
    } catch (error) {
      const detail =
        error instanceof ApiError ? error.detail : 'Erro ao executar código no sandbox.';
      showToast({
        title: 'Erro na execução',
        description: detail,
        variant: 'error',
      });
    } finally {
      setRunning(false);
    }
  }, [code, exercise, isBusy, showToast]);

  const handleSubmit = useCallback(async () => {
    if (!exercise || isBusy) return;
    if (!code.trim()) {
      showToast({
        title: 'Código vazio',
        description: 'Escreva sua implementação Python antes de submeter para avaliação.',
        variant: 'warning',
      });
      return;
    }

    const previousLevel = telemetry?.profile?.level ?? null;
    setSubmitting(true);
    try {
      const res = await submitExercise(exercise.id, code);
      const leveledUp = previousLevel !== null && res.level > previousLevel;

      setOutcome({ kind: 'submit', data: res, leveledUp });
      setSavedCode(code);
      setHasPersistedDraft(true);
      setLastDraftSavedAt(res.created_at);

      setExercise((prev) =>
        prev
          ? {
              ...prev,
              status: res.status,
              attempts_count: res.attempts_count,
              failed_attempts_count: res.failed_attempts_count,
              solution_available: res.solution_available,
              best_score: Math.max(prev.best_score, res.score),
              last_code: code,
            }
          : prev,
      );

      if (res.solution_available) {
        setSolutionError(null);
      }

      if (res.passed || res.xp_awarded > 0 || res.newly_unlocked_achievements.length > 0) {
        triggerTelemetryRefresh();
        void telemetry?.refreshTelemetry?.();
      }

      showToast({
        title: res.passed ? 'Submissão aprovada!' : 'Submissão registrada para revisão',
        description: res.passed
          ? `Públicos ${res.public_passed}/${res.public_total} · Ocultos ${res.hidden_passed}/${res.hidden_total}${
              res.xp_awarded > 0 ? ` · +${res.xp_awarded} XP` : ''
            }`
          : `Públicos ${res.public_passed}/${res.public_total} · Ocultos ${res.hidden_passed}/${res.hidden_total}. Confira o Orientador Pedagógico.`,
        variant: res.passed ? 'success' : 'warning',
      });
    } catch (error) {
      const detail =
        error instanceof ApiError ? error.detail : 'Erro ao submeter solução para avaliação.';
      showToast({
        title: 'Erro na submissão',
        description: detail,
        variant: 'error',
      });
    } finally {
      setSubmitting(false);
    }
  }, [code, exercise, isBusy, showToast, telemetry]);

  const handleUnlockNextHint = useCallback(async () => {
    if (!exercise || unlockingHint) return;
    if (exercise.hints_unlocked >= exercise.total_hints) return;

    setUnlockingHint(true);
    try {
      const res = await unlockNextHint(exercise.id);
      setExercise((prev) =>
        prev
          ? {
              ...prev,
              hints_unlocked: res.hints_unlocked,
              unlocked_hints: res.hints,
              status: prev.status === 'not_started' ? 'in_progress' : prev.status,
            }
          : prev,
      );
      setActiveTab('hints');
      showToast({
        title: `Dica ${res.hints_unlocked} desbloqueada`,
        description: 'Consulte a orientação incremental na aba Dicas Progressivas.',
        variant: 'info',
      });
    } catch (error) {
      showToast({
        title: 'Erro ao desbloquear dica',
        description:
          error instanceof ApiError ? error.detail : 'Não foi possível desbloquear a dica.',
        variant: 'error',
      });
    } finally {
      setUnlockingHint(false);
    }
  }, [exercise, showToast, unlockingHint]);

  const handleConsultSocraticTutor = useCallback(async () => {
    if (!exercise || tutorLoading) return;
    setTutorLoading(true);
    setTutorError(null);
    try {
      const response = await requestSocraticTutor(exercise.id, {
        code,
        question: tutorQuestion,
        error_type: outcome?.data.error_type ?? null,
        stderr: outcome?.data.stderr ?? '',
      });
      setTutorResponse(response);
      showToast({
        title:
          response.source === 'ollama'
            ? `Orientador Socrático (${response.model})`
            : 'Orientador Socrático Offline',
        description: `${response.socratic_questions.length} pergunta(s) orientadora(s) gerada(s).`,
        variant: 'info',
      });
    } catch (error) {
      const detail =
        error instanceof ApiError
          ? error.detail
          : 'Não foi possível consultar o orientador socrático.';
      setTutorError(detail);
      showToast({
        title: 'Erro no Orientador Socrático',
        description: detail,
        variant: 'error',
      });
    } finally {
      setTutorLoading(false);
    }
  }, [code, exercise, outcome, showToast, tutorLoading, tutorQuestion]);

  const selectTab = (tabId: WorkspaceTab, index?: number) => {
    setActiveTab(tabId);
    if (index !== undefined) {
      const btn = tabRefs.current[index];
      btn?.focus();
      btn?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    }
  };

  const handleTabKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const currentIndex = TAB_ITEMS.findIndex((item) => item.id === activeTab);
    if (currentIndex < 0) return;

    let nextIndex: number | null = null;
    if (event.key === 'ArrowRight') {
      nextIndex = (currentIndex + 1) % TAB_ITEMS.length;
    } else if (event.key === 'ArrowLeft') {
      nextIndex = (currentIndex - 1 + TAB_ITEMS.length) % TAB_ITEMS.length;
    } else if (event.key === 'Home') {
      nextIndex = 0;
    } else if (event.key === 'End') {
      nextIndex = TAB_ITEMS.length - 1;
    }

    if (nextIndex !== null) {
      event.preventDefault();
      const target = TAB_ITEMS[nextIndex];
      if (target) {
        selectTab(target.id, nextIndex);
      }
    }
  };

  const getTabDomId = (tab: WorkspaceTab) => `${baseId}-tab-${tab}`;
  const activeTabDomId = getTabDomId(activeTab);

  const draftStatusText = savingDraft
    ? 'Salvando rascunho...'
    : isDirty
      ? 'Alterações não salvas'
      : hasPersistedDraft
        ? lastDraftSavedAt
          ? 'Rascunho salvo'
          : 'Rascunho sincronizado'
        : 'Código inicial';

  const nextHintNumber = exercise ? Math.min(exercise.total_hints, exercise.hints_unlocked + 1) : 1;
  const remainingFailuresForSolution = exercise
    ? Math.max(0, 3 - exercise.failed_attempts_count)
    : 3;

  return (
    <>
      <header className="page-header">
        <div>
          <p className="page-eyebrow">
            {exercise?.difficulty === 'project' ? 'Projeto Prático' : 'Workspace Sandbox'} ·{' '}
            {exercise ? exercise.id : exerciseId || '—'}
            {exercise?.unit ? ` · ${exercise.unit}` : ''}
          </p>
          <h1>{exercise ? exercise.title : 'Workspace de Exercício'}</h1>
          <p className="page-subtitle">
            Ambiente de pesquisa isolado com CodeMirror 6, renderização matemática KaTeX e
            avaliação segura via sandbox efêmero.
          </p>
        </div>

        <div className="header-hud">
          {exercise ? (
            <>
              <DifficultyBadge difficulty={exercise.difficulty} xp={exercise.xp} />
              <span
                className={`badge ${
                  exercise.status === 'passed'
                    ? 'status-pill--passed'
                    : exercise.status === 'in_progress'
                      ? 'status-pill--in_progress'
                      : 'status-pill--not_started'
                }`}
              >
                {exercise.status === 'passed' ? (
                  <CheckCircle2 size={13} aria-hidden="true" />
                ) : (
                  <Clock size={13} aria-hidden="true" />
                )}
                <span>{formatExerciseStatus(exercise.status)}</span>
              </span>
              <span className="badge mono">
                Tentativas: {exercise.attempts_count} · Melhor:{' '}
                {Math.round(exercise.best_score * 100)}%
              </span>
            </>
          ) : null}

          <Link
            to={exercise ? `/modules/${encodeURIComponent(exercise.module_id)}` : '/roadmap'}
            className="btn btn-secondary btn-sm"
          >
            <ArrowLeft size={15} aria-hidden="true" />
            <span>{exercise ? 'Voltar ao Módulo' : 'Voltar ao Roadmap'}</span>
          </Link>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => void loadExercise()}
            disabled={loading}
          >
            <RefreshCw size={15} aria-hidden="true" />
            <span>{loading ? 'Carregando...' : 'Atualizar'}</span>
          </button>
        </div>
      </header>

      {errorMessage ? (
        <div className="status-banner status-banner--warning" role="status">
          <AlertCircle size={18} aria-hidden="true" />
          <div>
            <strong>
              Não foi possível abrir o exercício <code>{exerciseId}</code>.
            </strong>
            <p className="text-secondary">{errorMessage}</p>
          </div>
        </div>
      ) : null}

      {exercise ? (
        <div className="workspace-split">
          {/* Painel Esquerdo: Teoria, Enunciado, Dicas & Solução Protegida */}
          <section
            className="card workspace-pane workspace-pane--left"
            aria-label="Material teórico e pedagógico do exercício"
          >
            <div
              className="tabs-list"
              role="tablist"
              aria-label="Seções de apoio do exercício"
              onKeyDown={handleTabKeyDown}
            >
              {TAB_ITEMS.map((tab, index) => {
                const selected = activeTab === tab.id;
                const TabIcon =
                  tab.id === 'statement'
                    ? BookOpen
                    : tab.id === 'hints'
                      ? Lightbulb
                      : exercise.solution_available
                        ? KeyRound
                        : Lock;

                return (
                  <button
                    key={tab.id}
                    ref={(el) => {
                      tabRefs.current[index] = el;
                    }}
                    id={getTabDomId(tab.id)}
                    type="button"
                    role="tab"
                    aria-selected={selected}
                    tabIndex={selected ? 0 : -1}
                    className="tab-button"
                    onClick={() => selectTab(tab.id)}
                  >
                    <TabIcon size={15} aria-hidden="true" />
                    <span>
                      {tab.id === 'hints'
                        ? `${tab.label} (${exercise.hints_unlocked}/${exercise.total_hints})`
                        : tab.label}
                    </span>
                  </button>
                );
              })}
            </div>

            <div
              role="tabpanel"
              aria-labelledby={activeTabDomId}
              tabIndex={0}
              className="workspace-tabpanel"
            >
              {activeTab === 'statement' ? (
                <div className="workspace-panel-stack">
                  <div className="workspace-context-box">
                    <p className="workspace-section-label">
                      {exercise.module_id === 'mod-00-python-beginners'
                        ? 'Contexto do Problema'
                        : 'Contexto Científico'}
                    </p>
                    <p className="text-secondary">{exercise.context}</p>
                  </div>

                  {exercise.learning_objective ? (
                    <div className="workspace-context-box">
                      <p className="workspace-section-label">Objetivo de Aprendizagem</p>
                      <MarkdownView content={exercise.learning_objective} />
                    </div>
                  ) : null}

                  <div>
                    <h2 className="workspace-panel-heading">Enunciado</h2>
                    <MarkdownView content={exercise.statement} />
                  </div>

                  {exercise.concepts.length > 0 ? (
                    <div>
                      <h3 className="workspace-panel-subheading">Conceitos Envolvidos</h3>
                      <div className="concept-pills-row">
                        {exercise.concepts.map((concept) => (
                          <span key={concept} className="badge mono">
                            {concept}
                          </span>
                        ))}
                      </div>
                    </div>
                  ) : null}

                  {exercise.requirements.length > 0 ? (
                    <div>
                      <h3 className="workspace-panel-subheading">
                        <ListChecks size={15} aria-hidden="true" />
                        <span>Requisitos Obrigatórios</span>
                      </h3>
                      <ul className="module-bullets">
                        {exercise.requirements.map((req, idx) => (
                          <li key={`${idx}-${req.slice(0, 20)}`}>
                            <MarkdownView content={req} />
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}

                  {exercise.examples.length > 0 ? (
                    <div>
                      <h3 className="workspace-panel-subheading">Exemplos de Entrada e Saída</h3>
                      <div className="examples-stack">
                        {exercise.examples.map((ex, idx) => (
                          <div key={`ex-${idx}`} className="example-io-card">
                            <div className="example-io-grid">
                              <div>
                                <span className="example-io-label">Entrada</span>
                                <pre className="example-io-code" tabIndex={0}>
                                  <code>{ex.input}</code>
                                </pre>
                              </div>
                              <div>
                                <span className="example-io-label">Saída Esperada</span>
                                <pre className="example-io-code" tabIndex={0}>
                                  <code>{ex.output}</code>
                                </pre>
                              </div>
                            </div>
                            {ex.explanation ? (
                              <p className="text-secondary example-io-explanation">
                                {ex.explanation}
                              </p>
                            ) : null}
                          </div>
                        ))}
                      </div>
                    </div>
                  ) : null}

                  {exercise.evaluation_criteria.length > 0 ? (
                    <div>
                      <h3 className="workspace-panel-subheading">Critérios de Avaliação</h3>
                      <ul className="module-bullets">
                        {exercise.evaluation_criteria.map((crit, idx) => (
                          <li key={`${idx}-${crit.slice(0, 20)}`}>
                            <MarkdownView content={crit} />
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}

                  <div>
                    <div className="card-header">
                      <h3 className="workspace-panel-subheading">
                        Testes Públicos ({exercise.public_tests.length})
                      </h3>
                      <span className="badge mono">
                        <Lock size={12} aria-hidden="true" />
                        <span>{exercise.hidden_tests_count} testes ocultos</span>
                      </span>
                    </div>

                    <div className="public-tests-stack">
                      {exercise.public_tests.map((tc) => (
                        <article key={tc.id} className="public-test-card">
                          <div className="public-test-card__header">
                            <strong>{tc.name}</strong>
                            <span className="mono text-muted">{tc.id}</span>
                          </div>
                          <pre className="example-io-code" tabIndex={0}>
                            <code>{tc.test_code}</code>
                          </pre>
                          {tc.hint_on_fail ? (
                            <p className="text-muted public-test-card__hint">
                              Dica em caso de falha: {tc.hint_on_fail}
                            </p>
                          ) : null}
                        </article>
                      ))}
                    </div>
                  </div>
                </div>
              ) : null}

              {activeTab === 'hints' ? (
                <div className="workspace-panel-stack">
                  <div className="card-header">
                    <div>
                      <h2 className="workspace-panel-heading">Dicas Progressivas</h2>
                      <p className="text-secondary">
                        Desbloqueie dicas graduais (níveis 1 a {exercise.total_hints}) apenas
                        quando precisar destravar o raciocínio.
                      </p>
                    </div>
                    <span className="badge mono">
                      {exercise.unlocked_hints.length} / {exercise.total_hints}
                    </span>
                  </div>

                  {exercise.unlocked_hints.length > 0 ? (
                    <ol className="hints-list">
                      {exercise.unlocked_hints.map((hint) => (
                        <li key={hint.level} className="hint-card">
                          <div className="hint-card__header">
                            <span className="badge difficulty-badge--intermediate">
                              <Lightbulb size={13} aria-hidden="true" />
                              <span>Dica Nível {hint.level}</span>
                            </span>
                          </div>
                          <MarkdownView content={hint.text} />
                        </li>
                      ))}
                    </ol>
                  ) : (
                    <div className="status-banner status-banner--info">
                      <Lightbulb size={18} aria-hidden="true" />
                      <div>
                        <strong>Nenhuma dica desbloqueada ainda.</strong>
                        <p className="text-secondary">
                          Tente resolver de forma autônoma primeiro; caso precise de suporte,
                          desbloqueie a Dica 1 abaixo.
                        </p>
                      </div>
                    </div>
                  )}

                  {exercise.hints_unlocked < exercise.total_hints ? (
                    <div>
                      <button
                        type="button"
                        className="btn btn-primary btn-sm"
                        onClick={() => void handleUnlockNextHint()}
                        disabled={unlockingHint}
                      >
                        <Lightbulb size={15} aria-hidden="true" />
                        <span>
                          {unlockingHint
                            ? 'Desbloqueando...'
                            : `Desbloquear Dica ${nextHintNumber}`}
                        </span>
                      </button>
                    </div>
                  ) : (
                    <p className="text-secondary">
                      Todas as {exercise.total_hints} dicas deste item já foram desbloqueadas.
                    </p>
                  )}
                </div>
              ) : null}

              {activeTab === 'solution' ? (
                <div className="workspace-panel-stack">
                  <div className="card-header">
                    <div>
                      <h2 className="workspace-panel-heading">Solução Protegida</h2>
                      <p className="text-secondary">
                        Gabarito comentado liberado após aprovação ou a partir de 3 tentativas
                        falhas registradas.
                      </p>
                    </div>
                    <span
                      className={`badge ${
                        exercise.solution_available ? 'difficulty-badge--easy' : ''
                      }`}
                    >
                      {exercise.solution_available ? (
                        <>
                          <Unlock size={13} aria-hidden="true" />
                          <span>Liberada</span>
                        </>
                      ) : (
                        <>
                          <Lock size={13} aria-hidden="true" />
                          <span>Bloqueada</span>
                        </>
                      )}
                    </span>
                  </div>

                  {!exercise.solution_available ? (
                    <div className="solution-locked-card">
                      <div className="solution-locked-card__header">
                        <span className="solution-locked-card__icon" aria-hidden="true">
                          <Lock size={22} />
                        </span>
                        <div>
                          <h3>Gabarito protegido por regra pedagógica</h3>
                          <p className="text-secondary">
                            Tentativas falhas registradas:{' '}
                            <strong>{exercise.failed_attempts_count} de 3</strong>.{' '}
                            {remainingFailuresForSolution > 0
                              ? `Faltam ${remainingFailuresForSolution} tentativa(s) falha(s) (ou aprovação nos testes) para desbloquear a solução comentada.`
                              : 'Submeta sua próxima tentativa para atualizar o desbloqueio.'}
                          </p>
                        </div>
                      </div>

                      <progress
                        className="xp-progress"
                        value={Math.min(3, exercise.failed_attempts_count)}
                        max={3}
                        aria-label="Progresso de tentativas falhas até desbloquear solução"
                      />

                      <div className="solution-locked-card__hint">
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => selectTab('hints')}
                        >
                          <Lightbulb size={14} aria-hidden="true" />
                          <span>Consultar Dicas Progressivas</span>
                        </button>
                      </div>
                    </div>
                  ) : solutionLoading ? (
                    <div className="status-banner status-banner--info" role="status">
                      <RefreshCw size={17} aria-hidden="true" />
                      <div>
                        <strong>Carregando solução comentada...</strong>
                        <p className="text-secondary">
                          Consultando <code>GET /api/exercises/{exercise.id}/solution</code>.
                        </p>
                      </div>
                    </div>
                  ) : solutionError ? (
                    <div className="status-banner status-banner--warning" role="status">
                      <AlertCircle size={17} aria-hidden="true" />
                      <div>
                        <strong>Falha ao carregar solução de referência.</strong>
                        <p className="text-secondary">{solutionError}</p>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => void fetchSolution()}
                        >
                          Tentar novamente
                        </button>
                      </div>
                    </div>
                  ) : solution ? (
                    <div className="workspace-panel-stack">
                      <div className="solution-code-header">
                        <h3 className="workspace-panel-subheading">Código de Referência</h3>
                        <CopyCodeButton
                          text={solution.reference_solution}
                          ariaLabel="Copiar solução de referência Python"
                        />
                      </div>

                      <CodeEditor
                        value={solution.reference_solution}
                        readOnly
                        minHeight="14rem"
                        headerLabel="reference_solution.py · Gabarito Oficial"
                        ariaLabel="Solução de referência em Python (somente leitura)"
                      />

                      <div className="solution-explanation-box">
                        <h3 className="workspace-panel-subheading">Explicação Comentada</h3>
                        <MarkdownView content={solution.solution_explanation} />
                      </div>
                    </div>
                  ) : null}
                </div>
              ) : null}
            </div>
          </section>

          {/* Painel Direito: Editor Python + Toolbar + Console + Feedback Pedagógico */}
          <section
            className="workspace-pane workspace-pane--right"
            aria-label="Editor de código Python e console de saída"
          >
            <div className="card workspace-editor-card">
              <div className="editor-toolbar">
                <div className="editor-toolbar__info">
                  <span className="badge mono">
                    <FileCode2 size={14} aria-hidden="true" />
                    <span>solution.py</span>
                  </span>

                  <span
                    className={`draft-indicator ${
                      isDirty ? 'draft-indicator--dirty' : 'draft-indicator--saved'
                    }`}
                    role="status"
                    aria-live="polite"
                  >
                    <span className="draft-indicator__dot" aria-hidden="true" />
                    <span>{draftStatusText}</span>
                  </span>

                  <span className="editor-shortcut-hint text-muted">
                    <kbd>Ctrl</kbd>+<kbd>Enter</kbd> testar
                  </span>
                </div>

                <div className="editor-toolbar__actions">
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => void handleSaveDraft()}
                    disabled={savingDraft || isBusy}
                  >
                    <Save size={14} aria-hidden="true" />
                    <span>{savingDraft ? 'Salvando...' : 'Salvar Rascunho'}</span>
                  </button>

                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    onClick={() => setConfirmResetOpen(true)}
                    disabled={isBusy || code === exercise.starter_code}
                  >
                    <RotateCcw size={14} aria-hidden="true" />
                    <span>Restaurar Código Inicial</span>
                  </button>

                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => void handleRun()}
                    disabled={isBusy}
                  >
                    <Play size={14} aria-hidden="true" />
                    <span>{running ? 'Testando...' : 'Testar Públicos'}</span>
                  </button>

                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    onClick={() => void handleSubmit()}
                    disabled={isBusy}
                  >
                    <Send size={14} aria-hidden="true" />
                    <span>{submitting ? 'Submetendo...' : 'Submeter Avaliação'}</span>
                  </button>
                </div>
              </div>

              <CodeEditor
                value={code}
                onChange={setCode}
                onRunShortcut={() => void handleRun()}
                onSubmitShortcut={() => void handleSubmit()}
                onSaveShortcut={() => void handleSaveDraft()}
                headerLabel={`solution.py · ${exercise.id}`}
                ariaLabel={`Editor Python solution.py para ${exercise.title}`}
                minHeight="22rem"
              />
            </div>

            {/* Console de Execução & Resultados */}
            {outcome ? (
              <div className="card workspace-console-card" aria-live="polite">
                <div className="card-header">
                  <div className="workspace-console__title-group">
                    <h2 className="card-title">
                      <Terminal size={16} aria-hidden="true" />
                      <span>
                        {outcome.kind === 'run'
                          ? 'Console — Testes Públicos (Dry-Run)'
                          : 'Console — Avaliação Oficial'}
                      </span>
                    </h2>
                  </div>

                  <div className="workspace-console__telemetry">
                    <span className="badge mono">
                      <Cpu size={13} aria-hidden="true" />
                      <span>sandbox: {outcome.data.sandbox_engine}</span>
                    </span>
                    <span className="badge mono">
                      <Clock size={13} aria-hidden="true" />
                      <span>{outcome.data.execution_time_ms.toFixed(0)} ms</span>
                    </span>
                    {outcome.data.timed_out ? (
                      <span className="badge badge--rose">Timeout</span>
                    ) : null}
                  </div>
                </div>

                {/* Badges de Recompensa em Submissão Aprovada */}
                {outcome.kind === 'submit' && outcome.data.passed ? (
                  <div className="rewards-banner" role="status">
                    <div className="rewards-banner__row">
                      <span className="badge difficulty-badge--easy">
                        <Award size={14} aria-hidden="true" />
                        <span>
                          {outcome.data.xp_awarded > 0
                            ? `+${outcome.data.xp_awarded} XP ganho`
                            : 'Exercício concluído (XP já contabilizado)'}
                        </span>
                      </span>

                      <span className="badge difficulty-badge--intermediate mono">
                        Total: {outcome.data.total_xp.toLocaleString('pt-BR')} XP · Lv.
                        {outcome.data.level}
                      </span>

                      {outcome.leveledUp ? (
                        <span className="badge difficulty-badge--project">
                          <Sparkles size={14} aria-hidden="true" />
                          <span>Level Up! Nível {outcome.data.level}</span>
                        </span>
                      ) : null}
                    </div>

                    {outcome.data.newly_unlocked_achievements.length > 0 ? (
                      <div className="rewards-banner__unlocks">
                        {outcome.data.newly_unlocked_achievements.map((ach) => (
                          <span key={ach.id} className="badge difficulty-badge--hard">
                            <Trophy size={13} aria-hidden="true" />
                            <span>
                              Nova Conquista: {ach.title} (+{ach.xp_bonus} XP)
                            </span>
                          </span>
                        ))}
                      </div>
                    ) : null}

                    {outcome.data.newly_unlocked_modules.length > 0 ? (
                      <div className="rewards-banner__unlocks">
                        {outcome.data.newly_unlocked_modules.map((modId) => (
                          <Link
                            key={modId}
                            to={`/modules/${encodeURIComponent(modId)}`}
                            className="badge difficulty-badge--easy"
                          >
                            <ShieldCheck size={13} aria-hidden="true" />
                            <span>Módulo Desbloqueado: {modId}</span>
                          </Link>
                        ))}
                      </div>
                    ) : null}
                  </div>
                ) : null}

                {/* stdout / stderr */}
                {outcome.data.stdout || outcome.data.stderr ? (
                  <div className="terminal-streams">
                    {outcome.data.stdout ? (
                      <div className="terminal-stream">
                        <p className="terminal-stream__label">stdout</p>
                        <pre className="terminal-stream__pre" tabIndex={0}>
                          <code>{outcome.data.stdout}</code>
                        </pre>
                      </div>
                    ) : null}

                    {outcome.data.stderr ? (
                      <div className="terminal-stream terminal-stream--stderr">
                        <p className="terminal-stream__label">stderr</p>
                        <pre className="terminal-stream__pre" tabIndex={0}>
                          <code>{outcome.data.stderr}</code>
                        </pre>
                      </div>
                    ) : null}
                  </div>
                ) : (
                  <p className="text-muted mono terminal-empty-note">
                    Sem saída em stdout/stderr nesta execução.
                  </p>
                )}

                {/* Orientador Pedagógico */}
                <PedagogicalFeedback
                  passed={outcome.data.passed}
                  score={outcome.data.score}
                  errorType={outcome.data.error_type}
                  timedOut={outcome.data.timed_out}
                  publicPassed={outcome.data.public_passed}
                  publicTotal={outcome.data.public_total}
                  hiddenPassed={outcome.kind === 'submit' ? outcome.data.hidden_passed : 0}
                  hiddenTotal={outcome.kind === 'submit' ? outcome.data.hidden_total : 0}
                  testResults={outcome.data.test_results}
                  feedback={outcome.kind === 'submit' ? outcome.data.feedback : null}
                  failedAttemptsCount={
                    outcome.kind === 'submit'
                      ? outcome.data.failed_attempts_count
                      : exercise.failed_attempts_count
                  }
                  solutionAvailable={
                    outcome.kind === 'submit'
                      ? outcome.data.solution_available
                      : exercise.solution_available
                  }
                  hintsUnlocked={exercise.hints_unlocked}
                  totalHints={exercise.total_hints}
                  isDryRun={outcome.kind === 'run'}
                  onUnlockNextHint={() => void handleUnlockNextHint()}
                  unlockingHint={unlockingHint}
                  onOpenSolutionTab={() => selectTab('solution')}
                />
              </div>
            ) : (
              <section className="card workspace-console-empty" aria-label="Console aguardando execução">
                <div className="card-header">
                  <h2 className="card-title">
                    <Terminal size={16} aria-hidden="true" />
                    <span>Console &amp; Orientador Pedagógico</span>
                  </h2>
                </div>
                <p className="text-secondary">
                  Execute <strong>Testar Públicos</strong> (<code>Ctrl+Enter</code>) para validar
                  sua implementação nos casos visíveis sem contar tentativa, ou clique em{' '}
                  <strong>Submeter Avaliação</strong> para avaliação completa com testes ocultos,
                  XP e diagnóstico do Orientador Pedagógico.
                </p>
              </section>
            )}

            <SocraticTutorPanel
              question={tutorQuestion}
              onQuestionChange={setTutorQuestion}
              onConsult={() => void handleConsultSocraticTutor()}
              loading={tutorLoading}
              error={tutorError}
              response={tutorResponse}
              hasExecutionContext={Boolean(outcome?.data.error_type || outcome?.data.stderr)}
              beginnerMode={exercise.module_id === 'mod-00-python-beginners'}
            />
          </section>
        </div>
      ) : !loading ? (
        <section className="card" aria-labelledby="workspace-placeholder-heading">
          <h2 id="workspace-placeholder-heading" className="card-title">
            Workspace aguardando dados reais de exercício
          </h2>
          <p className="text-secondary prose-measure">
            Este workspace consome <code>GET /api/exercises/{exerciseId || '{exercise_id}'}</code>,{' '}
            <code>PUT /draft</code>, <code>POST /run</code>, <code>POST /submit</code>,{' '}
            <code>POST /hints/unlock</code> e <code>GET /solution</code>.
          </p>
        </section>
      ) : null}

      <ConfirmDialog
        open={confirmResetOpen}
        title="Restaurar código inicial?"
        description="Esta ação substituirá o conteúdo atual do editor pelo código inicial (starter_code) do exercício. Alterações não salvas no editor serão perdidas."
        confirmLabel="Restaurar código inicial"
        cancelLabel="Cancelar"
        variant="warning"
        onConfirm={handleConfirmReset}
        onCancel={() => setConfirmResetOpen(false)}
      />
    </>
  );
}
