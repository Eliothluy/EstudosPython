import { useCallback, useEffect, useId, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Award,
  BookCheck,
  BookOpen,
  CheckCircle2,
  Circle,
  Clock,
  Cpu,
  FolderGit2,
  Lock,
  RefreshCw,
  ShieldCheck,
  Target,
  Unlock,
} from 'lucide-react';
import { ApiError, getModuleDetail, markLessonRead } from '../api/client';
import type { ModuleDetailResponse, ModuleExerciseSummary } from '../api/types';
import { CopyCodeButton } from '../components/CopyCodeButton';
import { DifficultyBadge } from '../components/DifficultyBadge';
import { MarkdownView } from '../components/MarkdownView';
import { useToast } from '../components/ToastHost';
import { useDocumentTitle } from '../utils/useDocumentTitle';

const TIER_LABELS: Record<string, string> = {
  onboarding: 'Primeiros Passos',
  foundation: 'Fundamentos',
  scientific: 'Computação Científica & Estatística',
  core: 'Núcleo Científico',
  intermediate: 'Modelagem & Dados',
  ai_ml: 'Machine Learning & Deep Learning',
  advanced: 'Pesquisa Avançada',
  rl_research: 'Reinforcement Learning & 5G/6G',
  specialization: 'Especialização 5G/6G & Open RAN',
};

function formatTier(tier: string): string {
  return TIER_LABELS[tier] ?? tier;
}

function getStatusMeta(status: string): {
  label: string;
  badgeClass: string;
  Icon: typeof CheckCircle2;
} {
  if (status === 'passed') {
    return {
      label: 'Aprovado',
      badgeClass: 'status-pill--passed',
      Icon: CheckCircle2,
    };
  }
  if (status === 'in_progress') {
    return {
      label: 'Em andamento',
      badgeClass: 'status-pill--in_progress',
      Icon: Clock,
    };
  }
  return {
    label: 'Não iniciado',
    badgeClass: 'status-pill--not_started',
    Icon: Circle,
  };
}

function formatBestScore(item: ModuleExerciseSummary): string {
  if (item.attempts_count === 0 && item.best_score <= 0) {
    return '—';
  }
  return `${Math.round(item.best_score * 100)}%`;
}

export function ModuleDetailPage() {
  const { moduleId = '' } = useParams<{ moduleId: string }>();
  const { showToast } = useToast();
  const tableCaptionId = useId();

  const [moduleData, setModuleData] = useState<ModuleDetailResponse | null>(null);
  const [selectedLessonId, setSelectedLessonId] = useState<string>('');
  const [selectedUnitFilter, setSelectedUnitFilter] = useState<number | 'all'>('all');
  const [loading, setLoading] = useState(Boolean(moduleId));
  const [markingLessonId, setMarkingLessonId] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useDocumentTitle(moduleData ? moduleData.title : 'Detalhes do Módulo');

  const loadModule = useCallback(
    async (signal?: AbortSignal) => {
      if (!moduleId) return;
      setLoading(true);
      setErrorMessage(null);
      try {
        const response = await getModuleDetail(moduleId, signal);
        if (!signal?.aborted) {
          setModuleData(response);
          setSelectedLessonId((prev) => {
            if (prev && response.lessons.some((l) => l.id === prev)) {
              return prev;
            }
            const firstUnread = response.lessons.find((l) => !l.read);
            return firstUnread?.id ?? response.lessons[0]?.id ?? '';
          });
        }
      } catch (error) {
        if (signal?.aborted) return;
        const message =
          error instanceof ApiError
            ? error.detail
            : 'Não foi possível carregar os detalhes do módulo.';
        setErrorMessage(message);
        setModuleData(null);
      } finally {
        if (!signal?.aborted) {
          setLoading(false);
        }
      }
    },
    [moduleId],
  );

  useEffect(() => {
    setSelectedLessonId('');
    setSelectedUnitFilter('all');
    const controller = new AbortController();
    void loadModule(controller.signal);
    return () => controller.abort();
  }, [loadModule]);

  const unitGroups = useMemo(() => {
    if (!moduleData) return [];
    const hasUnits = moduleData.exercises.some((ex) => Boolean(ex.unit));
    if (!hasUnits) return [];
    const byUnit = new Map<
      number,
      { unitOrder: number; title: string; items: ModuleExerciseSummary[] }
    >();
    for (const ex of moduleData.exercises) {
      const uOrder = ex.unit_order ?? 1;
      const uTitle = ex.unit ?? `Unidade ${uOrder}`;
      const existing = byUnit.get(uOrder);
      if (existing) {
        existing.items.push(ex);
      } else {
        byUnit.set(uOrder, { unitOrder: uOrder, title: uTitle, items: [ex] });
      }
    }
    return [...byUnit.values()].sort((a, b) => a.unitOrder - b.unitOrder);
  }, [moduleData]);

  const visibleExercises = useMemo(() => {
    if (!moduleData) return [];
    if (unitGroups.length === 0 || selectedUnitFilter === 'all') {
      return moduleData.exercises;
    }
    return moduleData.exercises.filter(
      (ex) => (ex.unit_order ?? 1) === selectedUnitFilter,
    );
  }, [moduleData, selectedUnitFilter, unitGroups.length]);

  const sortedLessons = useMemo(
    () => (moduleData ? [...moduleData.lessons].sort((a, b) => a.order - b.order) : []),
    [moduleData],
  );

  const selectedLesson = useMemo(() => {
    if (sortedLessons.length === 0) return null;
    return sortedLessons.find((l) => l.id === selectedLessonId) ?? sortedLessons[0] ?? null;
  }, [selectedLessonId, sortedLessons]);

  const lessonsReadCount = useMemo(
    () => sortedLessons.filter((lesson) => lesson.read).length,
    [sortedLessons],
  );

  const handleMarkLessonRead = async (lessonId: string) => {
    if (!moduleData || !moduleData.is_unlocked || markingLessonId) return;
    setMarkingLessonId(lessonId);
    try {
      const result = await markLessonRead(moduleData.id, lessonId);
      setModuleData((prev) => {
        if (!prev) return prev;
        return {
          ...prev,
          lessons: prev.lessons.map((lesson) =>
            lesson.id === lessonId ? { ...lesson, read: result.read } : lesson,
          ),
        };
      });
      showToast({
        title: 'Lição marcada como lida',
        description: 'Registro informativo salvo no histórico (0 XP).',
        variant: 'success',
      });
    } catch (error) {
      showToast({
        title: 'Não foi possível registrar leitura',
        description:
          error instanceof ApiError
            ? error.detail
            : 'Erro ao comunicar com o endpoint de leitura.',
        variant: 'error',
      });
    } finally {
      setMarkingLessonId(null);
    }
  };

  const projectStatusMeta = moduleData ? getStatusMeta(moduleData.project.status) : null;

  return (
    <>
      <header className="page-header">
        <div>
          <p className="page-eyebrow">
            Módulo {moduleData ? `0${moduleData.order}` : moduleId || '—'}
            {moduleData ? ` · ${formatTier(moduleData.tier)}` : ''}
          </p>
          <h1>{moduleData ? moduleData.title : 'Detalhes do Módulo'}</h1>
          <p className="page-subtitle">
            {moduleData
              ? moduleData.subtitle
              : 'Lições com exemplos comentados (0 XP por leitura), exercícios graduados e projeto prático.'}
          </p>
        </div>

        <div className="header-hud">
          {moduleData ? (
            moduleData.is_mastered ? (
              <span className="badge difficulty-badge--easy">
                <ShieldCheck size={14} aria-hidden="true" />
                <span>Dominado (Maestria)</span>
              </span>
            ) : moduleData.is_unlocked ? (
              <span className="badge difficulty-badge--intermediate">
                <Unlock size={14} aria-hidden="true" />
                <span>Desbloqueado</span>
              </span>
            ) : (
              <span className="badge badge--rose">
                <Lock size={14} aria-hidden="true" />
                <span>Bloqueado</span>
              </span>
            )
          ) : null}

          <Link to="/roadmap" className="btn btn-secondary btn-sm">
            <ArrowLeft size={15} aria-hidden="true" />
            <span>Voltar ao Roadmap</span>
          </Link>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => void loadModule()}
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
              Endpoint <code>/api/modules/{moduleId}</code> indisponível no momento.
            </strong>
            <p className="text-secondary">{errorMessage}</p>
          </div>
        </div>
      ) : null}

      {moduleData ? (
        <>
          {!moduleData.is_unlocked ? (
            <div className="status-banner status-banner--warning" role="status">
              <Lock size={18} aria-hidden="true" />
              <div>
                <strong>
                  Módulo bloqueado por critério de mérito curricular.
                </strong>
                <p className="text-secondary">
                  Para desbloquear este módulo, alcance pelo menos{' '}
                  <strong>
                    {moduleData.unlock_requirement_min ?? 7} de{' '}
                    {moduleData.unlock_requirement_total ?? 10} exercícios regulares aprovados
                  </strong>{' '}
                  no{' '}
                  {moduleData.unlock_requirement_module_title
                    ? `Módulo 0${
                        moduleData.unlock_requirement_module_order ??
                        Math.max(0, moduleData.order - 1)
                      } (${moduleData.unlock_requirement_module_title})`
                    : `Módulo 0${Math.max(0, moduleData.order - 1)}`}
                  . Leituras teóricas não desbloqueiam módulos nem concedem XP.
                </p>
              </div>
            </div>
          ) : null}

          {/* Visão Geral, Objetivos, Pré-requisitos e Critérios */}
          <section className="card module-overview-card" aria-labelledby="module-overview-heading">
            <div className="card-header">
              <h2 id="module-overview-heading" className="card-title">
                <Target size={17} aria-hidden="true" />
                <span>Escopo Científico &amp; Critérios de Progressão</span>
              </h2>
              <span className="badge mono">
                <Cpu size={13} aria-hidden="true" />
                <span>
                  Sandbox: {moduleData.sandbox_profile.timeout_seconds}s ·{' '}
                  {moduleData.sandbox_profile.memory_limit_mb} MB
                </span>
              </span>
            </div>

            <p className="text-secondary prose-measure">{moduleData.description}</p>

            <div className="grid-metrics module-kpis">
              <div className="stat-card">
                <span className="stat-label">Exercícios Aprovados</span>
                <span className="stat-value">
                  {moduleData.exercises_passed} / {moduleData.exercises_total}
                </span>
                <progress
                  className="xp-progress xp-progress--compact"
                  value={moduleData.exercises_passed}
                  max={Math.max(1, moduleData.exercises_total)}
                  aria-label="Progresso de exercícios aprovados no módulo"
                />
              </div>

              <div className="stat-card">
                <span className="stat-label">Projeto Prático Final</span>
                <span className="stat-value">
                  {moduleData.project.status === 'passed' ? 'Aprovado' : 'Pendente'}
                </span>
                <span className="stat-detail">
                  {moduleData.project.id} · {moduleData.project.xp} XP
                </span>
              </div>

              <div className="stat-card">
                <span className="stat-label">Lições Lidas</span>
                <span className="stat-value">
                  {lessonsReadCount} / {sortedLessons.length}
                </span>
                <span className="stat-detail">Leitura teórica (0 XP)</span>
              </div>
            </div>

            <div className="grid-two module-meta-grid">
              <div className="module-meta-box">
                <h3 className="module-meta-box__title">Objetivos de Aprendizagem</h3>
                <ul className="module-bullets">
                  {moduleData.learning_objectives.map((objective, idx) => (
                    <li key={`${idx}-${objective.slice(0, 24)}`}>{objective}</li>
                  ))}
                </ul>
              </div>

              <div className="module-meta-box">
                <h3 className="module-meta-box__title">Pré-requisitos &amp; Critérios</h3>
                <p className="text-secondary module-prereq-heading">
                  <strong>Pré-requisitos:</strong>{' '}
                  {moduleData.prerequisites.length === 0
                    ? 'Módulo inicial — sem pré-requisitos anteriores.'
                    : null}
                </p>
                {moduleData.prerequisites.length > 0 ? (
                  <ul className="module-bullets">
                    {moduleData.prerequisites.map((prereq, idx) => (
                      <li key={`${idx}-${prereq.slice(0, 24)}`}>{prereq}</li>
                    ))}
                  </ul>
                ) : null}

                <ul className="criteria-list">
                  <li>
                    <Unlock size={15} aria-hidden="true" className="text-cyan" />
                    <span>
                      <strong>
                        {moduleData.completion_criteria.unlock_next_min_exercises}/
                        {moduleData.exercises_total}
                      </strong>{' '}
                      exercícios aprovados desbloqueia o próximo módulo.
                    </span>
                  </li>
                  <li>
                    <Award size={15} aria-hidden="true" className="text-emerald" />
                    <span>
                      <strong>
                        {moduleData.completion_criteria.mastery_min_exercises}/
                        {moduleData.exercises_total} + projeto
                      </strong>{' '}
                      garante a maestria completa do módulo.
                    </span>
                  </li>
                </ul>
              </div>
            </div>
          </section>

          {/* Seção: Lições Teóricas */}
          <section className="card" aria-labelledby="lessons-section-heading">
            <div className="card-header">
              <div>
                <h2 id="lessons-section-heading" className="card-title">
                  <BookOpen size={17} aria-hidden="true" />
                  <span>
                    Lições Teóricas ({lessonsReadCount}/{sortedLessons.length} lidas)
                  </span>
                </h2>
                <p className="text-secondary">
                  Material teórico com equações KaTeX e exemplos executáveis. A leitura é
                  informativa (<strong>0 XP</strong>) e não desbloqueia módulos.
                </p>
              </div>
              <span className="badge mono">0 XP por leitura</span>
            </div>

            {sortedLessons.length > 0 && selectedLesson ? (
              <div className="lessons-layout">
                <aside className="lessons-sidebar" aria-label="Índice de lições do módulo">
                  <ul className="lesson-nav-list">
                    {sortedLessons.map((lesson) => {
                      const isSelected = lesson.id === selectedLesson.id;
                      return (
                        <li key={lesson.id}>
                          <button
                            type="button"
                            className={`lesson-nav-item ${
                              isSelected ? 'lesson-nav-item--active' : ''
                            }`}
                            aria-current={isSelected ? 'step' : undefined}
                            onClick={() => setSelectedLessonId(lesson.id)}
                          >
                            <div className="lesson-nav-item__top">
                              <span className="mono text-muted">
                                Lição {String(lesson.order).padStart(2, '0')}
                              </span>
                              <span
                                className={`badge ${
                                  lesson.read ? 'difficulty-badge--easy' : ''
                                }`}
                              >
                                {lesson.read ? (
                                  <>
                                    <BookCheck size={12} aria-hidden="true" />
                                    <span>Lida</span>
                                  </>
                                ) : (
                                  <span>Não lida</span>
                                )}
                              </span>
                            </div>
                            <span className="lesson-nav-item__title">{lesson.title}</span>
                            <span className="lesson-nav-item__summary">{lesson.summary}</span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </aside>

                <article className="lesson-reader" aria-label={selectedLesson.title}>
                  <header className="lesson-reader__header">
                    <div>
                      <p className="page-eyebrow">
                        Lição {String(selectedLesson.order).padStart(2, '0')} · {selectedLesson.id}
                      </p>
                      <h3 className="lesson-reader__title">{selectedLesson.title}</h3>
                      <p className="text-secondary">{selectedLesson.summary}</p>
                    </div>

                    <div className="lesson-reader__actions">
                      {selectedLesson.read ? (
                        <span className="badge difficulty-badge--easy">
                          <CheckCircle2 size={14} aria-hidden="true" />
                          <span>Lida (0 XP)</span>
                        </span>
                      ) : null}

                      <button
                        type="button"
                        className={`btn btn-sm ${
                          selectedLesson.read ? 'btn-secondary' : 'btn-primary'
                        }`}
                        disabled={
                          !moduleData.is_unlocked ||
                          selectedLesson.read ||
                          markingLessonId === selectedLesson.id
                        }
                        onClick={() => void handleMarkLessonRead(selectedLesson.id)}
                      >
                        <BookCheck size={15} aria-hidden="true" />
                        <span>
                          {markingLessonId === selectedLesson.id
                            ? 'Registrando...'
                            : selectedLesson.read
                              ? 'Lição já Lida (0 XP)'
                              : 'Marcar Lição como Lida (0 XP)'}
                        </span>
                      </button>
                    </div>
                  </header>

                  {!moduleData.is_unlocked ? (
                    <p className="form-hint">
                      Desbloqueie o módulo para registrar a leitura no seu histórico.
                    </p>
                  ) : null}

                  {selectedLesson.concepts.length > 0 ? (
                    <div className="concept-pills-row" aria-label="Conceitos abordados nesta lição">
                      {selectedLesson.concepts.map((concept) => (
                        <span key={concept} className="badge mono">
                          {concept}
                        </span>
                      ))}
                    </div>
                  ) : null}

                  <div className="lesson-reader__content">
                    <MarkdownView content={selectedLesson.content_markdown} />
                  </div>

                  {selectedLesson.code_examples.length > 0 ? (
                    <div className="lesson-examples">
                      <h4 className="lesson-examples__heading">Exemplos de Código Comentados</h4>
                      <div className="lesson-examples__list">
                        {selectedLesson.code_examples.map((example, idx) => (
                          <div
                            key={`${selectedLesson.id}-ex-${idx}`}
                            className="code-example-card"
                          >
                            <div className="code-example-card__header">
                              <span className="code-example-card__title">{example.title}</span>
                              <CopyCodeButton
                                text={example.code}
                                ariaLabel={`Copiar código do exemplo: ${example.title}`}
                              />
                            </div>
                            <pre className="code-example-card__pre" tabIndex={0}>
                              <code>{example.code}</code>
                            </pre>
                            {example.explanation ? (
                              <p className="code-example-card__explanation text-secondary">
                                {example.explanation}
                              </p>
                            ) : null}
                          </div>
                        ))}
                      </div>
                    </div>
                  ) : null}
                </article>
              </div>
            ) : (
              <p className="text-secondary">Nenhuma lição cadastrada neste módulo.</p>
            )}
          </section>

          {/* Seção: Laboratório de Exercícios + Projeto Prático Final */}
          <section className="card" aria-labelledby="lab-section-heading">
            <div className="card-header">
              <div>
                <h2 id="lab-section-heading" className="card-title">
                  <FolderGit2 size={17} aria-hidden="true" />
                  <span>
                    Laboratório de Exercícios ({moduleData.exercises.length}) &amp; Projeto Prático
                    Final
                  </span>
                </h2>
                <p className="text-secondary">
                  Complete ao menos {moduleData.completion_criteria.unlock_next_min_exercises}/
                  {moduleData.exercises_total} exercícios para desbloquear o próximo módulo e{' '}
                  {moduleData.completion_criteria.mastery_min_exercises}/
                  {moduleData.exercises_total} + projeto para maestria.
                </p>
              </div>
              <span className="badge mono">
                {moduleData.exercises_passed}/{moduleData.exercises_total} exercícios aprovados
              </span>
            </div>

            {unitGroups.length > 0 ? (
              <div
                className="concept-pills-row"
                role="group"
                aria-label="Filtrar exercícios por unidade"
                style={{ marginBlockEnd: 'var(--space-3)' }}
              >
                <button
                  type="button"
                  className={`btn btn-sm ${
                    selectedUnitFilter === 'all' ? 'btn-primary' : 'btn-secondary'
                  }`}
                  onClick={() => setSelectedUnitFilter('all')}
                >
                  Todas as Unidades ({moduleData.exercises.length})
                </button>
                {unitGroups.map((group) => {
                  const passedInUnit = group.items.filter((i) => i.status === 'passed').length;
                  const active = selectedUnitFilter === group.unitOrder;
                  return (
                    <button
                      key={group.unitOrder}
                      type="button"
                      className={`btn btn-sm ${active ? 'btn-primary' : 'btn-secondary'}`}
                      onClick={() => setSelectedUnitFilter(group.unitOrder)}
                    >
                      Unidade {group.unitOrder} ({passedInUnit}/{group.items.length})
                    </button>
                  );
                })}
              </div>
            ) : null}

            <div
              tabIndex={0}
              role="region"
              aria-labelledby={tableCaptionId}
              className="table-scroll"
            >
              <table className="data-table">
                <caption id={tableCaptionId}>
                  Laboratório de Exercícios Graduados — Módulo 0{moduleData.order}
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Ordem</th>
                    <th scope="col">Título</th>
                    <th scope="col">Dificuldade</th>
                    <th scope="col">XP</th>
                    <th scope="col">Status</th>
                    <th scope="col">Tentativas</th>
                    <th scope="col">Melhor Score</th>
                    <th scope="col">Ação</th>
                  </tr>
                </thead>
                <tbody>
                  {visibleExercises.map((item) => {
                    const statusMeta = getStatusMeta(item.status);
                    const StatusIcon = statusMeta.Icon;
                    return (
                      <tr key={item.id}>
                        <td className="mono">#{String(item.order).padStart(2, '0')}</td>
                        <td>
                          <div className="exercise-title-cell">
                            <span className="exercise-title-cell__name">{item.title}</span>
                            <span className="mono text-muted exercise-title-cell__id">
                              {item.unit ? `${item.id} · ${item.unit}` : item.id}
                            </span>
                          </div>
                        </td>
                        <td>
                          <DifficultyBadge difficulty={item.difficulty} />
                        </td>
                        <td className="mono">{item.xp} XP</td>
                        <td>
                          <span className={`badge ${statusMeta.badgeClass}`}>
                            <StatusIcon size={13} aria-hidden="true" />
                            <span>{statusMeta.label}</span>
                          </span>
                        </td>
                        <td className="mono">{item.attempts_count}</td>
                        <td className="mono">{formatBestScore(item)}</td>
                        <td>
                          {moduleData.is_unlocked ? (
                            <Link
                              to={`/exercises/${encodeURIComponent(item.id)}`}
                              className="btn btn-primary btn-sm"
                            >
                              <span>Abrir no Workspace</span>
                              <ArrowRight size={14} aria-hidden="true" />
                            </Link>
                          ) : (
                            <span className="badge">
                              <Lock size={13} aria-hidden="true" />
                              <span>Bloqueado</span>
                            </span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {/* Projeto Prático Final */}
            {projectStatusMeta ? (
              <article
                className="card-elevated project-capstone-card"
                aria-labelledby="capstone-project-heading"
              >
                <div className="card-header">
                  <div>
                    <p className="page-eyebrow">
                      Ordem #{moduleData.project.order} · Projeto Prático Final (
                      {moduleData.project.id})
                    </p>
                    <h3 id="capstone-project-heading" className="project-capstone-card__title">
                      {moduleData.project.title}
                    </h3>
                  </div>
                  <div className="header-hud">
                    <DifficultyBadge difficulty={moduleData.project.difficulty} />
                    <span className="badge mono">{moduleData.project.xp} XP</span>
                  </div>
                </div>

                <div className="project-capstone-card__meta">
                  <span className={`badge ${projectStatusMeta.badgeClass}`}>
                    <projectStatusMeta.Icon size={13} aria-hidden="true" />
                    <span>Status: {projectStatusMeta.label}</span>
                  </span>
                  <span className="badge mono">
                    Tentativas: {moduleData.project.attempts_count}
                  </span>
                  <span className="badge mono">
                    Melhor Score: {formatBestScore(moduleData.project)}
                  </span>
                  <span className="badge">Obrigatório para maestria</span>
                </div>

                <div className="project-capstone-card__actions">
                  {moduleData.is_unlocked ? (
                    <Link
                      to={`/exercises/${encodeURIComponent(moduleData.project.id)}`}
                      className="btn btn-emerald btn-sm"
                    >
                      <span>Abrir no Workspace</span>
                      <ArrowRight size={15} aria-hidden="true" />
                    </Link>
                  ) : (
                    <span className="badge">
                      <Lock size={13} aria-hidden="true" />
                      <span>Requer desbloqueio do módulo</span>
                    </span>
                  )}
                </div>
              </article>
            ) : null}
          </section>
        </>
      ) : !loading ? (
        <section className="card" aria-labelledby="module-placeholder-heading">
          <h2 id="module-placeholder-heading" className="card-title">
            Aguardando endpoint do módulo
          </h2>
          <p className="text-secondary prose-measure">
            Esta visão consome <code>GET /api/modules/{moduleId || '{module_id}'}</code> para
            exibir lições Markdown + KaTeX, exercícios e projeto prático.
          </p>
        </section>
      ) : null}
    </>
  );
}
