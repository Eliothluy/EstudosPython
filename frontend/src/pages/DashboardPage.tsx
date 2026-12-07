import {
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type FormEvent,
} from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  Award,
  BarChart3,
  BookOpen,
  CheckCircle2,
  Compass,
  Edit3,
  Flame,
  FolderGit2,
  Layers,
  Lock,
  RefreshCw,
  Send,
  ShieldCheck,
  Sparkles,
  Trophy,
  Unlock,
  XCircle,
} from 'lucide-react';
import {
  ApiError,
  getDashboard,
  getGamificationOverview,
  getRoadmap,
  getSubmissions,
  updateProfile,
} from '../api/client';
import type { DashboardResponse, RoadmapModuleItem, SubmissionSummary } from '../api/types';
import { DifficultyBadge } from '../components/DifficultyBadge';
import { triggerTelemetryRefresh, useLayoutTelemetry } from '../components/Layout';
import { MarkdownView } from '../components/MarkdownView';
import { MetricBarChart, TrainingCurveChart } from '../components/ResearchCharts';
import { useToast } from '../components/ToastHost';
import { XpProgressBar } from '../components/XpProgressBar';
import {
  formatDatePtBr,
  formatDateTimePtBr,
  getTierMeta,
  normalizeKatexMarkdown,
} from '../utils/formatters';
import { useDocumentTitle } from '../utils/useDocumentTitle';

export function DashboardPage() {
  useDocumentTitle('Dashboard');
  const { showToast } = useToast();
  const telemetry = useLayoutTelemetry();
  const baseId = useId();

  const [data, setData] = useState<DashboardResponse | null>(null);
  const [modules, setModules] = useState<RoadmapModuleItem[]>([]);
  const [submissionHistory, setSubmissionHistory] = useState<SubmissionSummary[]>([]);
  const [currentLevelMinXp, setCurrentLevelMinXp] = useState(0);
  const [loading, setLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // Inline profile edit state
  const [isEditingProfile, setIsEditingProfile] = useState(false);
  const [nameDraft, setNameDraft] = useState('');
  const [trackDraft, setTrackDraft] = useState('');
  const [nameTouched, setNameTouched] = useState(false);
  const [trackTouched, setTrackTouched] = useState(false);
  const [profileSubmitted, setProfileSubmitted] = useState(false);
  const [savingProfile, setSavingProfile] = useState(false);

  const nameInputRef = useRef<HTMLInputElement>(null);
  const trackInputRef = useRef<HTMLInputElement>(null);

  const loadDashboard = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setErrorMessage(null);

    const [dashRes, roadmapRes, gamifRes, subsRes] = await Promise.allSettled([
      getDashboard(signal),
      getRoadmap(signal),
      getGamificationOverview(signal),
      getSubmissions({ limit: 30, offset: 0 }, signal),
    ]);

    if (signal?.aborted) return;

    if (dashRes.status === 'fulfilled') {
      setData(dashRes.value);
    } else {
      const reason = dashRes.reason;
      setErrorMessage(
        reason instanceof ApiError
          ? reason.detail
          : 'Não foi possível carregar os dados do dashboard.',
      );
      setData(null);
    }

    if (roadmapRes.status === 'fulfilled') {
      setModules(roadmapRes.value.modules);
    } else {
      setModules([]);
    }

    if (gamifRes.status === 'fulfilled') {
      setCurrentLevelMinXp(gamifRes.value.current_level.min_xp);
    } else {
      setCurrentLevelMinXp(0);
    }

    if (subsRes.status === 'fulfilled') {
      setSubmissionHistory(subsRes.value.items);
    } else {
      setSubmissionHistory([]);
    }

    setLoading(false);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadDashboard(controller.signal);
    return () => controller.abort();
  }, [loadDashboard]);

  const openProfileEditor = () => {
    if (!data) return;
    setNameDraft(data.profile.name);
    setTrackDraft(data.profile.research_track);
    setNameTouched(false);
    setTrackTouched(false);
    setProfileSubmitted(false);
    setIsEditingProfile(true);
    window.requestAnimationFrame(() => {
      nameInputRef.current?.focus();
    });
  };

  const cancelProfileEditor = () => {
    setIsEditingProfile(false);
    setNameTouched(false);
    setTrackTouched(false);
    setProfileSubmitted(false);
  };

  const trimmedName = nameDraft.trim();
  const trimmedTrack = trackDraft.trim();

  const nameError =
    (nameTouched || profileSubmitted) && trimmedName.length === 0
      ? 'Informe o nome do pesquisador (mínimo de 1 caractere).'
      : (nameTouched || profileSubmitted) && trimmedName.length > 120
        ? 'O nome deve ter no máximo 120 caracteres.'
        : null;

  const trackError =
    (trackTouched || profileSubmitted) && trimmedTrack.length === 0
      ? 'Informe a trilha de pesquisa (ex.: 5G/6G, Open RAN & RL).'
      : (trackTouched || profileSubmitted) && trimmedTrack.length > 200
        ? 'A trilha de pesquisa deve ter no máximo 200 caracteres.'
        : null;

  const handleSaveProfile = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!data || savingProfile) return;

    setProfileSubmitted(true);
    setNameTouched(true);
    setTrackTouched(true);

    if (trimmedName.length === 0 || trimmedName.length > 120) {
      nameInputRef.current?.focus();
      return;
    }
    if (trimmedTrack.length === 0 || trimmedTrack.length > 200) {
      trackInputRef.current?.focus();
      return;
    }

    setSavingProfile(true);
    try {
      const updated = await updateProfile({
        name: trimmedName,
        research_track: trimmedTrack,
      });
      setData((prev) => (prev ? { ...prev, profile: updated } : prev));
      setIsEditingProfile(false);
      triggerTelemetryRefresh();
      void telemetry?.refreshTelemetry?.();
      showToast({
        title: 'Perfil do pesquisador atualizado',
        description: `${updated.name} · ${updated.research_track}`,
        variant: 'success',
      });
    } catch (error) {
      showToast({
        title: 'Erro ao atualizar perfil',
        description:
          error instanceof ApiError ? error.detail : 'Não foi possível salvar as alterações.',
        variant: 'error',
      });
    } finally {
      setSavingProfile(false);
    }
  };

  const orderedModules = useMemo(
    () => [...modules].sort((a, b) => a.order - b.order),
    [modules],
  );

  const moduleProgressSeries = useMemo(
    () => [
      {
        name: 'Conclusão (%)',
        points: orderedModules.map((mod) => ({
          x: `M0${mod.order} — ${mod.title}`,
          y:
            mod.exercises_total > 0
              ? Math.round((mod.exercises_passed / mod.exercises_total) * 100)
              : 0,
          label: `${mod.exercises_passed}/${mod.exercises_total} exercícios · ${mod.xp_earned} XP`,
        })),
      },
    ],
    [orderedModules],
  );

  const submissionScoreSeries = useMemo(() => {
    const chronological = [...submissionHistory].sort((a, b) =>
      a.created_at.localeCompare(b.created_at),
    );
    return [
      {
        name: 'Score (%)',
        points: chronological.map((sub, idx) => ({
          x: idx + 1,
          y: Math.round(sub.score * 100),
          label: `${sub.exercise_title ?? sub.exercise_id} · ${
            sub.passed ? 'Aprovado' : sub.error_type || 'Falhou'
          }`,
        })),
      },
    ];
  }, [submissionHistory]);

  const nameInputId = `${baseId}-profile-name`;
  const nameErrorId = `${baseId}-profile-name-error`;
  const trackInputId = `${baseId}-profile-track`;
  const trackHintId = `${baseId}-profile-track-hint`;
  const trackErrorId = `${baseId}-profile-track-error`;

  const remainingXpForNextLevel =
    data?.profile.next_level_xp !== null && data?.profile.next_level_xp !== undefined
      ? Math.max(0, data.profile.next_level_xp - data.profile.total_xp)
      : null;

  return (
    <>
      <header className="page-header">
        <div>
          <p className="page-eyebrow">Visão Geral · Pesquisa &amp; Progressão</p>
          <h1>Dashboard do Pesquisador</h1>
          <p className="page-subtitle">
            Acompanhe sua trilha científica em Python, Machine Learning, Deep Learning,
            Reinforcement Learning e 5G/6G Open RAN com métricas reais do banco SQLite.
          </p>
        </div>

        <div className="header-hud">
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => void loadDashboard()}
            disabled={loading}
          >
            <RefreshCw size={15} aria-hidden="true" />
            <span>{loading ? 'Atualizando...' : 'Atualizar'}</span>
          </button>
          <Link to="/roadmap" className="btn btn-primary btn-sm">
            <span>Explorar Roadmap</span>
            <ArrowRight size={15} aria-hidden="true" />
          </Link>
        </div>
      </header>

      {errorMessage ? (
        <div className="status-banner status-banner--warning" role="status">
          <AlertCircle size={18} aria-hidden="true" />
          <div>
            <strong>Endpoint <code>/api/dashboard</code> indisponível no momento.</strong>
            <p className="text-secondary">{errorMessage}</p>
          </div>
        </div>
      ) : null}

      {data ? (
        <>
          {/* Perfil do Pesquisador com Edição Inline + Barra de Nível */}
          <section className="card profile-card">
            <div className="profile-identity-row">
              <div className="profile-identity-meta">
                <p className="page-eyebrow">Perfil do Pesquisador</p>
                <h2 id={`${baseId}-profile-heading`} className="card-title">
                  {data.profile.name}
                </h2>
                <p className="text-secondary">{data.profile.research_track}</p>
                <p className="text-muted mono" style={{ fontSize: '0.78rem' }}>
                  Membro desde {formatDatePtBr(data.profile.created_at)}
                </p>
              </div>

              <div className="profile-badges-row">
                <span className="badge badge--cyan mono">
                  <Award size={14} aria-hidden="true" />
                  <span>
                    Lv.{data.profile.level} · {data.profile.level_title}
                  </span>
                </span>
                <span className="badge badge--violet mono">
                  <Flame size={14} aria-hidden="true" />
                  <span>
                    Streak: {data.profile.current_streak}d (Recorde: {data.profile.longest_streak}d)
                  </span>
                </span>
                {!isEditingProfile ? (
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={openProfileEditor}
                    aria-expanded={isEditingProfile}
                  >
                    <Edit3 size={14} aria-hidden="true" />
                    <span>Editar perfil</span>
                  </button>
                ) : null}
              </div>
            </div>

            {isEditingProfile ? (
              <form
                className="profile-edit-panel"
                onSubmit={(e) => void handleSaveProfile(e)}
                noValidate
                aria-labelledby={`${baseId}-edit-form-heading`}
              >
                <h3 id={`${baseId}-edit-form-heading`} className="module-meta-box__title">
                  Editar identificação e trilha de pesquisa
                </h3>
                <div className="form-grid">
                  <div className="form-field">
                    <label htmlFor={nameInputId} className="form-label">
                      Nome do pesquisador <span aria-hidden="true">*</span>
                    </label>
                    <input
                      ref={nameInputRef}
                      id={nameInputId}
                      name="name"
                      type="text"
                      className={`form-input${nameError ? ' user-invalid-fallback' : ''}`}
                      value={nameDraft}
                      onChange={(e) => setNameDraft(e.target.value)}
                      onBlur={() => setNameTouched(true)}
                      maxLength={120}
                      autoComplete="name"
                      required
                      aria-invalid={nameError ? 'true' : 'false'}
                      aria-describedby={nameError ? nameErrorId : undefined}
                    />
                    {nameError ? (
                      <p id={nameErrorId} className="form-error">
                        <AlertTriangle size={14} aria-hidden="true" />
                        <span>{nameError}</span>
                      </p>
                    ) : null}
                  </div>

                  <div className="form-field">
                    <label htmlFor={trackInputId} className="form-label">
                      Trilha de pesquisa <span aria-hidden="true">*</span>
                    </label>
                    <span id={trackHintId} className="form-hint">
                      Ex.: 5G/6G, Open RAN, Deep Reinforcement Learning &amp; NS-3
                    </span>
                    <input
                      ref={trackInputRef}
                      id={trackInputId}
                      name="research_track"
                      type="text"
                      className={`form-input${trackError ? ' user-invalid-fallback' : ''}`}
                      value={trackDraft}
                      onChange={(e) => setTrackDraft(e.target.value)}
                      onBlur={() => setTrackTouched(true)}
                      maxLength={200}
                      required
                      aria-invalid={trackError ? 'true' : 'false'}
                      aria-describedby={trackError ? `${trackHintId} ${trackErrorId}` : trackHintId}
                    />
                    {trackError ? (
                      <p id={trackErrorId} className="form-error">
                        <AlertTriangle size={14} aria-hidden="true" />
                        <span>{trackError}</span>
                      </p>
                    ) : null}
                  </div>
                </div>

                <div className="form-actions-row">
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={cancelProfileEditor}
                    disabled={savingProfile}
                  >
                    Cancelar
                  </button>
                  <button
                    type="submit"
                    className="btn btn-primary btn-sm"
                    disabled={savingProfile}
                  >
                    <CheckCircle2 size={14} aria-hidden="true" />
                    <span>{savingProfile ? 'Salvando...' : 'Salvar alterações'}</span>
                  </button>
                </div>
              </form>
            ) : null}

            <XpProgressBar
              totalXp={data.profile.total_xp}
              level={data.profile.level}
              levelTitle={data.profile.level_title}
              currentLevelMinXp={currentLevelMinXp}
              nextLevelXp={data.profile.next_level_xp}
            />
          </section>

          {/* Grade de KPIs Reais */}
          <section className="grid-metrics">
            <h2 className="visually-hidden">Indicadores de progressão acadêmica</h2>
            <article className="stat-card">
              <span className="stat-label">
                <Sparkles size={15} aria-hidden="true" className="text-cyan" />
                <span>XP Total</span>
              </span>
              <span className="stat-value">{data.profile.total_xp.toLocaleString('pt-BR')}</span>
              <span className="stat-detail">
                {remainingXpForNextLevel !== null
                  ? `Faltam ${remainingXpForNextLevel.toLocaleString('pt-BR')} XP para Lv.${data.profile.level + 1}`
                  : 'Patamar máximo alcançado'}
              </span>
            </article>

            <article className="stat-card">
              <span className="stat-label">
                <Award size={15} aria-hidden="true" style={{ color: 'var(--accent-amber)' }} />
                <span>Nível Atual</span>
              </span>
              <span className="stat-value">Lv.{data.profile.level}</span>
              <span className="stat-detail">{data.profile.level_title}</span>
            </article>

            <article className="stat-card">
              <span className="stat-label">
                <Layers size={15} aria-hidden="true" className="text-cyan" />
                <span>Módulos</span>
              </span>
              <span className="stat-value">{data.stats.modules_unlocked} / 8</span>
              <span className="stat-detail">
                {data.stats.modules_mastered} dominado(s) com maestria
              </span>
            </article>

            <article className="stat-card">
              <span className="stat-label">
                <CheckCircle2 size={15} aria-hidden="true" className="text-emerald" />
                <span>Exercícios Aprovados</span>
              </span>
              <span className="stat-value">
                {data.stats.exercises_passed} / {data.stats.exercises_total}
              </span>
              <span className="stat-detail">
                {data.stats.exercises_total > 0
                  ? `${Math.round((data.stats.exercises_passed / data.stats.exercises_total) * 100)}% do currículo regular`
                  : 'Currículo regular'}
              </span>
            </article>

            <article className="stat-card">
              <span className="stat-label">
                <FolderGit2 size={15} aria-hidden="true" style={{ color: 'var(--accent-violet)' }} />
                <span>Projetos Práticos</span>
              </span>
              <span className="stat-value">
                {data.stats.projects_passed} / {data.stats.projects_total}
              </span>
              <span className="stat-detail">Obrigatório para maestria de módulo</span>
            </article>

            <article className="stat-card">
              <span className="stat-label">
                <Send size={15} aria-hidden="true" />
                <span>Submissões</span>
              </span>
              <span className="stat-value">{data.stats.total_submissions}</span>
              <span className="stat-detail">
                {data.stats.lessons_read} lição(ões) lida(s) · 0 XP
              </span>
            </article>

            <article className="stat-card">
              <span className="stat-label">
                <Flame size={15} aria-hidden="true" style={{ color: 'var(--accent-violet)' }} />
                <span>Streak</span>
              </span>
              <span className="stat-value">{data.profile.current_streak}d</span>
              <span className="stat-detail">
                Recorde histórico: {data.profile.longest_streak} dia(s)
              </span>
            </article>
          </section>

          {/* Próxima Missão Recomendada */}
          {data.next_recommended ? (
            <section className="card-elevated mission-card">
              <div className="card-header" style={{ marginBlockEnd: 0 }}>
                <div>
                  <p className="page-eyebrow">Próxima Missão Recomendada</p>
                  <h2 id={`${baseId}-mission-heading`} className="card-title">
                    <Compass size={18} aria-hidden="true" className="text-emerald" />
                    <span>{data.next_recommended.title}</span>
                  </h2>
                </div>
                <DifficultyBadge
                  difficulty={data.next_recommended.difficulty}
                  xp={data.next_recommended.xp}
                />
              </div>

              <div className="mission-card__body">
                <div className="mission-card__info">
                  <p className="mono text-muted" style={{ fontSize: '0.8rem' }}>
                    {data.next_recommended.module_title ?? data.next_recommended.module_id} ·{' '}
                    {data.next_recommended.exercise_id}
                  </p>
                  <p className="text-secondary prose-measure">{data.next_recommended.reason}</p>
                </div>

                <div className="form-actions-row">
                  <Link
                    to={`/modules/${encodeURIComponent(data.next_recommended.module_id)}`}
                    className="btn btn-secondary btn-sm"
                  >
                    <BookOpen size={15} aria-hidden="true" />
                    <span>Ver Módulo</span>
                  </Link>
                  <Link
                    to={`/exercises/${encodeURIComponent(data.next_recommended.exercise_id)}`}
                    className="btn btn-emerald btn-sm"
                  >
                    <span>Abrir Workspace</span>
                    <ArrowRight size={15} aria-hidden="true" />
                  </Link>
                </div>
              </div>
            </section>
          ) : (
            <section className="card-elevated" aria-labelledby={`${baseId}-completed-heading`}>
              <h2 id={`${baseId}-completed-heading`} className="card-title">
                <Trophy size={18} aria-hidden="true" className="text-emerald" />
                <span>Currículo Integralmente Concluído</span>
              </h2>
              <p className="text-secondary prose-measure">
                Todos os exercícios e projetos práticos disponíveis na trilha foram aprovados no
                sandbox. Revise suas conquistas e backups na barra superior.
              </p>
            </section>
          )}

          {/* Visão Resumida dos Módulos */}
          <section className="card">
            <div className="section-heading-row">
              <div>
                <h2 id={`${baseId}-modules-heading`} className="card-title">
                  <Layers size={18} aria-hidden="true" className="text-cyan" />
                  <span>Visão Geral dos {orderedModules.length || 9} Módulos</span>
                </h2>
                <p className="text-secondary" style={{ fontSize: '0.88rem' }}>
                  Desbloqueio progressivo por mérito (ex.: 28/40 no Módulo 00 e 7/10 nos demais) e
                  maestria completa com projeto prático.
                </p>
              </div>
              <Link to="/roadmap" className="btn btn-secondary btn-sm">
                <span>Roadmap Detalhado</span>
                <ArrowRight size={14} aria-hidden="true" />
              </Link>
            </div>

            {orderedModules.length > 0 ? (
              <div className="modules-summary-grid">
                {orderedModules.map((mod) => {
                  const tierMeta = getTierMeta(mod.tier);
                  const cardVariant = mod.is_mastered
                    ? 'module-mini-card--mastered'
                    : !mod.is_unlocked
                      ? 'module-mini-card--locked'
                      : '';
                  return (
                    <article key={mod.id} className={`module-mini-card ${cardVariant}`}>
                      <div className="section-stack" style={{ gap: 'var(--space-2)' }}>
                        <div className="module-mini-card__top">
                          <span className="badge mono">Módulo 0{mod.order}</span>
                          {mod.is_mastered ? (
                            <span className="badge difficulty-badge--easy">
                              <ShieldCheck size={13} aria-hidden="true" />
                              <span>Dominado</span>
                            </span>
                          ) : mod.is_unlocked ? (
                            <span className="badge difficulty-badge--intermediate">
                              <Unlock size={13} aria-hidden="true" />
                              <span>Desbloqueado</span>
                            </span>
                          ) : (
                            <span className="badge">
                              <Lock size={13} aria-hidden="true" />
                              <span>Bloqueado</span>
                            </span>
                          )}
                        </div>

                        <p className="mono text-muted" style={{ fontSize: '0.72rem' }}>
                          {tierMeta.badge}
                        </p>
                        <h3 className="module-mini-card__title">{mod.title}</h3>
                        <p className="module-mini-card__subtitle">{mod.subtitle}</p>
                      </div>

                      <div className="section-stack" style={{ gap: 'var(--space-2)' }}>
                        <progress
                          className="xp-progress xp-progress--compact"
                          value={mod.exercises_passed}
                          max={Math.max(1, mod.exercises_total)}
                          aria-label={`Progresso do Módulo 0${mod.order}: ${mod.exercises_passed} de ${mod.exercises_total} exercícios`}
                        />

                        <div className="module-mini-card__metrics">
                          <span>
                            Exercícios: {mod.exercises_passed}/{mod.exercises_total}
                          </span>
                          <span className={mod.project_passed ? 'text-emerald' : 'text-muted'}>
                            Projeto: {mod.project_passed ? 'Aprovado' : 'Pendente'}
                          </span>
                        </div>

                        <div className="module-mini-card__metrics">
                          <span>
                            XP: {mod.xp_earned}/{mod.xp_possible}
                          </span>
                          <Link
                            to={`/modules/${encodeURIComponent(mod.id)}`}
                            className="btn btn-secondary btn-sm"
                          >
                            <span>Abrir</span>
                            <ArrowRight size={13} aria-hidden="true" />
                          </Link>
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
            ) : (
              <p className="text-secondary">
                Não foi possível carregar o resumo dos módulos via <code>/api/roadmap</code>.
              </p>
            )}
          </section>

          {/* Visualizações de Pesquisa (Gráficos Reais em SVG Acessível) */}
          <section className="card section-stack">
            <div className="section-heading-row" style={{ marginBlockEnd: 0 }}>
              <div>
                <h2 className="card-title">
                  <BarChart3 size={18} aria-hidden="true" className="text-cyan" />
                  <span>Visualizações de Pesquisa</span>
                </h2>
                <p className="text-secondary" style={{ fontSize: '0.88rem' }}>
                  Progresso percentual nos {orderedModules.length || 9} módulos curriculares e
                  trajetória real de pontuação nas últimas submissões.
                </p>
              </div>
            </div>

            <div className="grid-two">
              {orderedModules.length > 0 ? (
                <MetricBarChart
                  title="Conclusão por Módulo (%)"
                  subtitle="Exercícios regulares aprovados por módulo"
                  xLabel="Módulo"
                  yLabel="Conclusão (%)"
                  unitSuffix="%"
                  orientation="horizontal"
                  series={moduleProgressSeries}
                />
              ) : null}

              {submissionHistory.length > 0 ? (
                <TrainingCurveChart
                  title="Evolução de Score nas Submissões"
                  subtitle={`Últimas ${submissionHistory.length} submissão(ões) em ordem cronológica`}
                  xLabel="Submissão (#)"
                  yLabel="Score (%)"
                  series={submissionScoreSeries}
                />
              ) : (
                <article className="research-chart-card">
                  <div className="research-chart-card__header">
                    <strong className="research-chart-card__title">
                      Evolução de Score nas Submissões
                    </strong>
                  </div>
                  <p className="text-secondary" style={{ fontSize: '0.88rem' }}>
                    Nenhuma submissão registrada ainda para este perfil. Assim que você submeter sua
                    primeira solução no sandbox, a curva cronológica de pontuação aparecerá aqui.
                  </p>
                </article>
              )}
            </div>
          </section>

          {/* Painel Reforço Pedagógico (weak_concepts) */}
          <section className="card">
            <div className="section-heading-row">
              <div>
                <h2 id={`${baseId}-weak-heading`} className="card-title">
                  <AlertTriangle size={18} aria-hidden="true" style={{ color: 'var(--accent-amber)' }} />
                  <span>Reforço Pedagógico</span>
                </h2>
                <p className="text-secondary" style={{ fontSize: '0.88rem' }}>
                  Conceitos científicos com maior incidência de falha nas submissões recentes para
                  revisão direcionada.
                </p>
              </div>
              <Link to="/achievements" className="btn btn-secondary btn-sm">
                <span>Matriz de Conceitos</span>
                <ArrowRight size={14} aria-hidden="true" />
              </Link>
            </div>

            {data.weak_concepts.length > 0 ? (
              <div className="weak-concepts-grid">
                {data.weak_concepts.map((wc) => {
                  const accuracyPct = Math.round(wc.accuracy * 100);
                  const failurePct =
                    wc.attempts > 0 ? Math.round((wc.failures / wc.attempts) * 100) : 0;
                  const isCritical = wc.accuracy < 0.5;
                  return (
                    <article
                      key={wc.concept}
                      className={`weak-concept-card${isCritical ? ' weak-concept-card--critical' : ''}`}
                    >
                      <div className="weak-concept-card__header">
                        <div>
                          <h3 className="concept-card__name">{wc.name || wc.concept}</h3>
                          <span className="mono text-muted" style={{ fontSize: '0.75rem' }}>
                            {wc.concept}
                            {wc.domain ? ` · ${wc.domain}` : ''}
                          </span>
                        </div>
                        <span className={`badge ${isCritical ? 'badge--rose' : 'badge--amber'} mono`}>
                          {accuracyPct}% acerto
                        </span>
                      </div>

                      <progress
                        className="xp-progress xp-progress--compact"
                        value={wc.passes}
                        max={Math.max(1, wc.attempts)}
                        aria-label={`Acurácia em ${wc.name || wc.concept}: ${accuracyPct}%`}
                      />

                      <div className="weak-concept-card__stats">
                        <span>
                          Falhas: {wc.failures}/{wc.attempts} ({failurePct}%)
                        </span>
                        <span>Acertos: {wc.passes}</span>
                      </div>

                      {wc.description ? (
                        <MarkdownView content={wc.description} />
                      ) : null}

                      {wc.katex_formula ? (
                        <div className="concept-card__formula">
                          <MarkdownView content={normalizeKatexMarkdown(wc.katex_formula)} />
                        </div>
                      ) : null}

                      <p className="text-secondary" style={{ fontSize: '0.84rem' }}>
                        {isCritical
                          ? 'Prioridade alta: releia a lição teórica correspondente, execute os testes públicos passo a passo e revise os casos de borda.'
                          : 'Revisão recomendada: pratique exercícios relacionados no módulo ativo para consolidar este conceito acima de 80%.'}
                      </p>
                    </article>
                  );
                })}
              </div>
            ) : (
              <div className="status-banner status-banner--info">
                <BookOpen size={18} aria-hidden="true" />
                <div>
                  <strong>Nenhum conceito crítico em déficit até o momento.</strong>
                  <p className="text-secondary">
                    Quando ocorrerem falhas em submissões no sandbox, o diagnóstico identificará os
                    conceitos com menor acurácia e exibirá orientações de revisão aqui.
                  </p>
                </div>
              </div>
            )}
          </section>

          {/* Submissões Recentes e Conquistas Recentes */}
          <div className="grid-two">
            <section className="card">
              <div className="section-heading-row">
                <h2 id={`${baseId}-recent-subs-heading`} className="card-title">
                  <Send size={17} aria-hidden="true" className="text-cyan" />
                  <span>Submissões Recentes</span>
                </h2>
                <Link to="/history" className="btn btn-secondary btn-sm">
                  <span>Ver histórico</span>
                  <ArrowRight size={14} aria-hidden="true" />
                </Link>
              </div>

              {data.recent_submissions.length > 0 ? (
                <ul className="activity-list">
                  {data.recent_submissions.map((sub) => (
                    <li key={sub.id} className="activity-item">
                      <div className="activity-item__row">
                        <Link
                          to={`/exercises/${encodeURIComponent(sub.exercise_id)}`}
                          className="mono"
                          style={{ fontWeight: 600 }}
                        >
                          {sub.exercise_title ?? sub.exercise_id}
                        </Link>
                        <span
                          className={`badge ${
                            sub.passed ? 'difficulty-badge--easy' : 'badge--rose'
                          }`}
                        >
                          {sub.passed ? (
                            <CheckCircle2 size={13} aria-hidden="true" />
                          ) : (
                            <XCircle size={13} aria-hidden="true" />
                          )}
                          <span>{sub.passed ? 'Aprovado' : sub.error_type || 'Falhou'}</span>
                        </span>
                      </div>
                      <div className="activity-item__meta mono">
                        <span>
                          Públicos {sub.public_passed}/{sub.public_total}
                        </span>
                        <span>·</span>
                        <span>
                          Ocultos {sub.hidden_passed}/{sub.hidden_total}
                        </span>
                        <span>·</span>
                        <span>
                          {sub.execution_time_ms.toFixed(0)} ms ({sub.sandbox_engine})
                        </span>
                        {sub.xp_awarded > 0 ? (
                          <>
                            <span>·</span>
                            <span className="text-emerald">+{sub.xp_awarded} XP</span>
                          </>
                        ) : null}
                      </div>
                      <span className="text-muted mono" style={{ fontSize: '0.74rem' }}>
                        {formatDateTimePtBr(sub.created_at)}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-secondary">
                  Nenhuma submissão registrada ainda. Inicie a próxima missão recomendada para
                  executar seu código no sandbox.
                </p>
              )}
            </section>

            <section className="card">
              <div className="section-heading-row">
                <h2 id={`${baseId}-recent-ach-heading`} className="card-title">
                  <Trophy size={17} aria-hidden="true" style={{ color: 'var(--accent-amber)' }} />
                  <span>Conquistas Recentes</span>
                </h2>
                <Link to="/achievements" className="btn btn-secondary btn-sm">
                  <span>Ver todas (16)</span>
                  <ArrowRight size={14} aria-hidden="true" />
                </Link>
              </div>

              {data.recent_achievements.length > 0 ? (
                <ul className="activity-list">
                  {data.recent_achievements.map((ach) => (
                    <li key={ach.id} className="activity-item">
                      <div className="activity-item__row">
                        <strong>{ach.title}</strong>
                        <span className="badge difficulty-badge--easy mono">
                          +{ach.xp_bonus} XP
                        </span>
                      </div>
                      <p className="text-secondary" style={{ fontSize: '0.84rem' }}>
                        {ach.description}
                      </p>
                      <span className="text-muted mono" style={{ fontSize: '0.74rem' }}>
                        Desbloqueada em {formatDateTimePtBr(ach.unlocked_at)}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-secondary">
                  Nenhuma conquista desbloqueada até o momento. Conquistas são concedidas apenas
                  após aprovação real em testes no sandbox.
                </p>
              )}
            </section>
          </div>
        </>
      ) : !loading ? (
        <section className="card" aria-labelledby={`${baseId}-placeholder-heading`}>
          <h2 id={`${baseId}-placeholder-heading`} className="card-title">
            Aguardando conexão com o backend FastAPI
          </h2>
          <p className="text-secondary prose-measure">
            Esta visão consome exclusivamente <code>GET /api/dashboard</code> sem dados simulados.
            Assim que o servidor Uvicorn estiver ativo em <code>127.0.0.1:8000</code>, o progresso
            real de XP, módulos, submissões recentes e conceitos será exibido aqui.
          </p>
        </section>
      ) : null}
    </>
  );
}
