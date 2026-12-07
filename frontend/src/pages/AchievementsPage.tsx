import {
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
} from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  AlertCircle,
  Award,
  BarChart3,
  BookOpen,
  Box,
  Brain,
  CheckCircle2,
  Compass,
  Crosshair,
  Flag,
  Flame,
  GitBranch,
  GraduationCap,
  Layers,
  Lock,
  Radio,
  ReceiptText,
  RefreshCw,
  Shield,
  Sigma,
  Sparkles,
  Terminal,
  Trophy,
  Wrench,
  type LucideIcon,
} from 'lucide-react';
import { ApiError, getGamificationOverview } from '../api/client';
import type { GamificationOverviewResponse } from '../api/types';
import { MetricBarChart } from '../components/ResearchCharts';
import { XpProgressBar } from '../components/XpProgressBar';
import { formatDateTimePtBr } from '../utils/formatters';
import { useDocumentTitle } from '../utils/useDocumentTitle';

type AchievementFilter = 'all' | 'unlocked' | 'locked';

const ACHIEVEMENT_ICONS: Record<string, LucideIcon> = {
  award: Award,
  compass: Compass,
  crosshair: Crosshair,
  shield: Shield,
  terminal: Terminal,
  box: Box,
  sigma: Sigma,
  activity: Activity,
  brain: Brain,
  layers: Layers,
  'git-branch': GitBranch,
  radio: Radio,
  wrench: Wrench,
  flame: Flame,
  flag: Flag,
  'graduation-cap': GraduationCap,
};

const CATEGORY_LABELS: Record<string, string> = {
  milestone: 'Marco',
  methodology: 'Metodologia',
  module_mastery: 'Maestria de Módulo',
  projects: 'Projetos',
  challenge: 'Desafio',
};

const SOURCE_TYPE_META: Record<string, { label: string; badgeClass: string }> = {
  exercise: { label: 'Exercício', badgeClass: 'badge--cyan' },
  project: { label: 'Projeto', badgeClass: 'badge--violet' },
  achievement: { label: 'Conquista', badgeClass: 'badge--amber' },
};

function getAchievementIcon(iconName: string): LucideIcon {
  return ACHIEVEMENT_ICONS[iconName] ?? Trophy;
}

function getCategoryLabel(category: string): string {
  return CATEGORY_LABELS[category] ?? category;
}

export function AchievementsPage() {
  useDocumentTitle('Conquistas & Níveis');
  const baseId = useId();

  const [overview, setOverview] = useState<GamificationOverviewResponse | null>(null);
  const [achievementFilter, setAchievementFilter] = useState<AchievementFilter>('all');
  const [loading, setLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const filterTabRefs = useRef<Array<HTMLButtonElement | null>>([]);

  const loadOverview = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setErrorMessage(null);
    try {
      const response = await getGamificationOverview(signal);
      if (!signal?.aborted) {
        setOverview(response);
      }
    } catch (error) {
      if (signal?.aborted) return;
      const message =
        error instanceof ApiError
          ? error.detail
          : 'Não foi possível carregar o panorama de gamificação.';
      setErrorMessage(message);
      setOverview(null);
    } finally {
      if (!signal?.aborted) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadOverview(controller.signal);
    return () => controller.abort();
  }, [loadOverview]);

  const orderedLevels = useMemo(
    () => (overview ? [...overview.levels].sort((a, b) => a.level - b.level) : []),
    [overview],
  );

  const currentLevelIdx = useMemo(
    () =>
      overview
        ? orderedLevels.findIndex((lv) => lv.level === overview.current_level.level)
        : -1,
    [orderedLevels, overview],
  );

  const nextLevel =
    currentLevelIdx >= 0 && currentLevelIdx + 1 < orderedLevels.length
      ? orderedLevels[currentLevelIdx + 1]
      : null;

  const unlockedCount = useMemo(
    () => (overview ? overview.achievements.filter((a) => a.unlocked).length : 0),
    [overview],
  );

  const totalAchievementCount = overview?.achievements.length ?? 0;

  const filteredAchievements = useMemo(() => {
    if (!overview) return [];
    if (achievementFilter === 'unlocked') {
      return overview.achievements.filter((a) => a.unlocked);
    }
    if (achievementFilter === 'locked') {
      return overview.achievements.filter((a) => !a.unlocked);
    }
    return overview.achievements;
  }, [achievementFilter, overview]);

  const conceptAccuracySeries = useMemo(() => {
    if (!overview) return [];
    return [
      {
        name: 'Acurácia (%)',
        points: overview.concept_mastery.map((item) => ({
          x: item.name || item.concept,
          y: Math.round(item.accuracy * 100),
          label: `${item.passes}/${item.attempts} acertos · ${item.failures} falha(s)`,
        })),
      },
    ];
  }, [overview]);

  const xpBySourceSeries = useMemo(() => {
    if (!overview) return [];
    const totals = { exercise: 0, project: 0, achievement: 0 };
    const counts = { exercise: 0, project: 0, achievement: 0 };

    for (const entry of overview.xp_ledger) {
      if (entry.source_type === 'exercise') {
        totals.exercise += entry.xp_amount;
        counts.exercise += 1;
      } else if (entry.source_type === 'project') {
        totals.project += entry.xp_amount;
        counts.project += 1;
      } else if (entry.source_type === 'achievement') {
        totals.achievement += entry.xp_amount;
        counts.achievement += 1;
      }
    }

    return [
      {
        name: 'XP por Categoria',
        points: [
          {
            x: 'Exercícios',
            y: totals.exercise,
            label: `${counts.exercise} lançamento(s)`,
          },
          {
            x: 'Projetos',
            y: totals.project,
            label: `${counts.project} lançamento(s)`,
          },
          {
            x: 'Conquistas',
            y: totals.achievement,
            label: `${counts.achievement} lançamento(s)`,
          },
        ],
      },
    ];
  }, [overview]);

  const filterTabs: Array<{ id: AchievementFilter; label: string }> = [
    { id: 'all', label: `Todas (${totalAchievementCount})` },
    { id: 'unlocked', label: `Desbloqueadas (${unlockedCount})` },
    { id: 'locked', label: `Pendentes (${Math.max(0, totalAchievementCount - unlockedCount)})` },
  ];

  const handleFilterTabKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const currentIndex = filterTabs.findIndex((item) => item.id === achievementFilter);
    if (currentIndex < 0) return;

    let nextIndex: number | null = null;
    if (event.key === 'ArrowRight') {
      nextIndex = (currentIndex + 1) % filterTabs.length;
    } else if (event.key === 'ArrowLeft') {
      nextIndex = (currentIndex - 1 + filterTabs.length) % filterTabs.length;
    } else if (event.key === 'Home') {
      nextIndex = 0;
    } else if (event.key === 'End') {
      nextIndex = filterTabs.length - 1;
    }

    if (nextIndex !== null) {
      event.preventDefault();
      const target = filterTabs[nextIndex];
      if (target) {
        setAchievementFilter(target.id);
        const btn = filterTabRefs.current[nextIndex];
        btn?.focus();
        btn?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
      }
    }
  };

  const conceptCaptionId = `${baseId}-concept-caption`;
  const ledgerCaptionId = `${baseId}-ledger-caption`;
  const activeFilterTabId = `${baseId}-filter-tab-${achievementFilter}`;

  return (
    <>
      <header className="page-header">
        <div>
          <p className="page-eyebrow">
            Progressão RPG Acadêmica · {orderedLevels.length || 12} Níveis &amp;{' '}
            {totalAchievementCount || 18} Conquistas
          </p>
          <h1>Conquistas &amp; Gamificação</h1>
          <p className="page-subtitle">
            Escada oficial dos {orderedLevels.length || 12} níveis, mural das{' '}
            {totalAchievementCount || 18} conquistas por mérito, domínio por conceito e razão
            contábil auditável de XP (<code>xp_ledger</code>).
          </p>
        </div>

        <button
          type="button"
          className="btn btn-secondary btn-sm"
          onClick={() => void loadOverview()}
          disabled={loading}
        >
          <RefreshCw size={15} aria-hidden="true" />
          <span>{loading ? 'Carregando...' : 'Atualizar'}</span>
        </button>
      </header>

      {errorMessage ? (
        <div className="status-banner status-banner--warning" role="status">
          <AlertCircle size={18} aria-hidden="true" />
          <div>
            <strong>
              Endpoint <code>/api/gamification/overview</code> indisponível no momento.
            </strong>
            <p className="text-secondary">{errorMessage}</p>
          </div>
        </div>
      ) : null}

      {overview ? (
        <>
          {/* Resumo de Nível & KPIs */}
          <section className="card section-stack">
            <XpProgressBar
              totalXp={overview.total_xp}
              level={overview.current_level.level}
              levelTitle={overview.current_level.title}
              currentLevelMinXp={overview.current_level.min_xp}
              nextLevelXp={nextLevel ? nextLevel.min_xp : null}
            />

            <div className="grid-metrics">
              <article className="stat-card">
                <span className="stat-label">
                  <Award size={15} aria-hidden="true" style={{ color: 'var(--accent-amber)' }} />
                  <span>Nível Atual</span>
                </span>
                <span className="stat-value">
                  Lv.{overview.current_level.level} / {orderedLevels.length}
                </span>
                <span className="stat-detail">
                  Insígnia {overview.current_level.badge} · {overview.current_level.title}
                </span>
              </article>

              <article className="stat-card">
                <span className="stat-label">
                  <Trophy size={15} aria-hidden="true" className="text-emerald" />
                  <span>Conquistas Desbloqueadas</span>
                </span>
                <span className="stat-value">
                  {unlockedCount} / {totalAchievementCount}
                </span>
                <span className="stat-detail">Concedidas exclusivamente por testes reais</span>
              </article>

              <article className="stat-card">
                <span className="stat-label">
                  <Flame size={15} aria-hidden="true" style={{ color: 'var(--accent-violet)' }} />
                  <span>Streak Atual</span>
                </span>
                <span className="stat-value">{overview.streak.current}d</span>
                <span className="stat-detail">Recorde histórico: {overview.streak.longest}d</span>
              </article>

              <article className="stat-card">
                <span className="stat-label">
                  <BookOpen size={15} aria-hidden="true" className="text-cyan" />
                  <span>Conceitos Rastreados</span>
                </span>
                <span className="stat-value">{overview.concept_mastery.length}</span>
                <span className="stat-detail">
                  {overview.xp_ledger.length} lançamento(s) no ledger
                </span>
              </article>
            </div>
          </section>

          {/* 1. Escada Visual dos 12 Níveis */}
          <section className="card section-stack">
            <div className="section-heading-row" style={{ marginBlockEnd: 0 }}>
              <div>
                <h2 className="card-title">
                  <Sparkles size={18} aria-hidden="true" className="text-cyan" />
                  <span>Escada de Progressão — {orderedLevels.length} Níveis</span>
                </h2>
                <p className="text-secondary" style={{ fontSize: '0.88rem' }}>
                  Evolução contínua desde Iniciante Científico até Fellow da Python Research
                  Academy.
                </p>
              </div>
              <span className="badge badge--cyan mono">
                Atual: {overview.current_level.badge}
              </span>
            </div>

            <ol className="levels-ladder">
              {orderedLevels.map((lv) => {
                const isCurrent = lv.level === overview.current_level.level;
                const isReached = lv.reached;
                const xpMissing = Math.max(0, lv.min_xp - overview.total_xp);
                const stateClass = isCurrent
                  ? 'level-rung--current'
                  : isReached
                    ? 'level-rung--reached'
                    : '';

                return (
                  <li
                    key={lv.level}
                    className={`level-rung ${stateClass}`}
                    aria-current={isCurrent ? 'step' : undefined}
                  >
                    <div className="level-rung__top">
                      <span className="badge mono">
                        Lv.{lv.level} · {lv.badge}
                      </span>
                      {isCurrent ? (
                        <span className="badge badge--cyan">
                          <Award size={13} aria-hidden="true" />
                          <span>Nível Atual</span>
                        </span>
                      ) : isReached ? (
                        <span className="badge difficulty-badge--easy">
                          <CheckCircle2 size={13} aria-hidden="true" />
                          <span>Alcançado</span>
                        </span>
                      ) : (
                        <span className="badge">
                          <Lock size={13} aria-hidden="true" />
                          <span>Futuro</span>
                        </span>
                      )}
                    </div>

                    <h3 className="level-rung__title">{lv.title}</h3>

                    <div className="level-rung__footer">
                      <span>Requisito: {lv.min_xp.toLocaleString('pt-BR')} XP</span>
                      <span>
                        {isCurrent
                          ? 'Ativo'
                          : isReached
                            ? 'Superado'
                            : `Faltam ${xpMissing.toLocaleString('pt-BR')} XP`}
                      </span>
                    </div>
                  </li>
                );
              })}
            </ol>
          </section>

          {/* 2. Grid das 16 Conquistas */}
          <section className="card section-stack">
            <div className="section-heading-row" style={{ marginBlockEnd: 0 }}>
              <div>
                <h2 className="card-title">
                  <Trophy size={18} aria-hidden="true" style={{ color: 'var(--accent-amber)' }} />
                  <span>Conquistas da Academia ({totalAchievementCount})</span>
                </h2>
                <p className="text-secondary" style={{ fontSize: '0.88rem' }}>
                  Bônus idempotentes de XP registrados no ledger ao cumprir critérios verificados
                  no sandbox.
                </p>
              </div>

              <div
                className="tabs-list"
                role="tablist"
                aria-label="Filtrar conquistas por estado"
                onKeyDown={handleFilterTabKeyDown}
              >
                {filterTabs.map((tab, index) => {
                  const selected = achievementFilter === tab.id;
                  return (
                    <button
                      key={tab.id}
                      ref={(el) => {
                        filterTabRefs.current[index] = el;
                      }}
                      id={`${baseId}-filter-tab-${tab.id}`}
                      type="button"
                      role="tab"
                      aria-selected={selected}
                      tabIndex={selected ? 0 : -1}
                      className="tab-button"
                      onClick={() => setAchievementFilter(tab.id)}
                    >
                      {tab.label}
                    </button>
                  );
                })}
              </div>
            </div>

            <div
              role="tabpanel"
              aria-labelledby={activeFilterTabId}
              tabIndex={0}
            >
              {filteredAchievements.length > 0 ? (
                <div className="achievements-grid">
                  {filteredAchievements.map((ach) => {
                    const Icon = getAchievementIcon(ach.icon);
                    return (
                      <article
                        key={ach.id}
                        className={`achievement-card${
                          ach.unlocked ? ' achievement-card--unlocked' : ''
                        }`}
                      >
                        <div className="section-stack" style={{ gap: 'var(--space-3)' }}>
                          <div className="achievement-card__top">
                            <span
                              className={`achievement-icon-box${
                                ach.unlocked ? ' achievement-icon-box--unlocked' : ''
                              }`}
                              aria-hidden="true"
                            >
                              <Icon size={20} />
                            </span>
                            <div style={{ minInlineSize: 0, flex: 1 }}>
                              <div
                                style={{
                                  display: 'flex',
                                  flexWrap: 'wrap',
                                  alignItems: 'center',
                                  justifyContent: 'space-between',
                                  gap: 'var(--space-2)',
                                }}
                              >
                                <span className="badge mono" style={{ fontSize: '0.7rem' }}>
                                  {getCategoryLabel(ach.category)}
                                </span>
                                <span className="badge badge--amber mono">
                                  +{ach.xp_bonus} XP
                                </span>
                              </div>
                              <h3 style={{ marginBlockStart: 'var(--space-2)' }}>{ach.title}</h3>
                            </div>
                          </div>

                          <p className="text-secondary" style={{ fontSize: '0.86rem' }}>
                            {ach.description}
                          </p>
                        </div>

                        <div className="achievement-card__meta">
                          {ach.unlocked ? (
                            <>
                              <span className="badge difficulty-badge--easy">
                                <CheckCircle2 size={13} aria-hidden="true" />
                                <span>Desbloqueada</span>
                              </span>
                              <span className="mono text-muted">
                                {formatDateTimePtBr(ach.unlocked_at)}
                              </span>
                            </>
                          ) : (
                            <>
                              <span className="badge">
                                <Lock size={13} aria-hidden="true" />
                                <span>Bloqueada</span>
                              </span>
                              <span className="mono text-muted">{ach.id}</span>
                            </>
                          )}
                        </div>
                      </article>
                    );
                  })}
                </div>
              ) : (
                <p className="text-secondary">
                  Nenhuma conquista corresponde ao filtro selecionado no momento.
                </p>
              )}
            </div>
          </section>

          {/* 3. Tabela Semântica de Domínio de Conceitos */}
          <section className="section-stack">
            <h2 className="card-title">
              <BookOpen size={18} aria-hidden="true" className="text-cyan" />
              <span>Domínio de Conceitos Científicos</span>
            </h2>

            <div
              className="table-scroll table-scroll--bounded"
              tabIndex={0}
              role="region"
              aria-labelledby={conceptCaptionId}
            >
              <table className="data-table">
                <caption id={conceptCaptionId}>
                  Domínio de Conceitos (concept_mastery) — Tentativas, Acertos, Falhas e Acurácia
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Conceito</th>
                    <th scope="col">Domínio</th>
                    <th scope="col">Tentativas</th>
                    <th scope="col">Acertos</th>
                    <th scope="col">Falhas</th>
                    <th scope="col">Acurácia</th>
                    <th scope="col">Última Tentativa</th>
                  </tr>
                </thead>
                <tbody>
                  {overview.concept_mastery.length > 0 ? (
                    overview.concept_mastery.map((item) => {
                      const pct = Math.round(item.accuracy * 100);
                      const statusClass =
                        pct >= 80
                          ? 'difficulty-badge--easy'
                          : pct >= 50
                            ? 'badge--amber'
                            : 'badge--rose';
                      return (
                        <tr key={item.concept}>
                          <th scope="row" style={{ fontWeight: 600 }}>
                            <div>{item.name || item.concept}</div>
                            <span className="mono text-muted" style={{ fontSize: '0.74rem' }}>
                              {item.concept}
                            </span>
                          </th>
                          <td className="mono">{item.domain || '—'}</td>
                          <td className="mono">{item.attempts}</td>
                          <td className="mono text-emerald">{item.passes}</td>
                          <td className="mono text-rose">{item.failures}</td>
                          <td>
                            <div className="accuracy-cell">
                              <progress
                                className="xp-progress xp-progress--compact"
                                value={item.passes}
                                max={Math.max(1, item.attempts)}
                                aria-label={`Acurácia em ${item.name || item.concept}: ${pct}%`}
                              />
                              <span className={`badge ${statusClass} mono`}>{pct}%</span>
                            </div>
                          </td>
                          <td className="mono text-secondary">
                            {formatDateTimePtBr(item.last_attempt_at)}
                          </td>
                        </tr>
                      );
                    })
                  ) : (
                    <tr>
                      <td colSpan={7} className="text-secondary">
                        Nenhum conceito registrado ainda. Submeta soluções no sandbox para gerar a
                        telemetria de domínio conceitual.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>

          {/* 3.5 Visualizações de Domínio e Distribuição de XP */}
          <section className="card section-stack">
            <div className="section-heading-row" style={{ marginBlockEnd: 0 }}>
              <div>
                <h2 className="card-title">
                  <BarChart3 size={18} aria-hidden="true" className="text-cyan" />
                  <span>Análise Visual de Domínio &amp; Distribuição de XP</span>
                </h2>
                <p className="text-secondary" style={{ fontSize: '0.88rem' }}>
                  Comparativo de acurácia por conceito e composição real do XP acumulado no ledger.
                </p>
              </div>
            </div>

            <div className="grid-two">
              {overview.concept_mastery.length > 0 ? (
                <MetricBarChart
                  title="Acurácia por Conceito (%)"
                  subtitle="Taxa de aprovação nas tentativas por conceito"
                  xLabel="Conceito"
                  yLabel="Acurácia (%)"
                  unitSuffix="%"
                  orientation="horizontal"
                  series={conceptAccuracySeries}
                />
              ) : (
                <article className="research-chart-card">
                  <div className="research-chart-card__header">
                    <strong className="research-chart-card__title">
                      Acurácia por Conceito (%)
                    </strong>
                  </div>
                  <p className="text-secondary" style={{ fontSize: '0.88rem' }}>
                    Submeta exercícios no sandbox para visualizar a distribuição de acurácia entre os
                    conceitos científicos.
                  </p>
                </article>
              )}

              <MetricBarChart
                title="Distribuição de XP por Fonte"
                subtitle="Soma de XP creditado por tipo de origem no xp_ledger"
                xLabel="Categoria"
                yLabel="XP Ganho"
                unitSuffix=" XP"
                orientation="vertical"
                series={xpBySourceSeries}
              />
            </div>
          </section>

          {/* 4. Histórico da Razão Contábil de XP */}
          <section className="section-stack">
            <h2 className="card-title">
              <ReceiptText size={18} aria-hidden="true" style={{ color: 'var(--accent-amber)' }} />
              <span>Razão Contábil de XP</span>
            </h2>

            <div
              className="table-scroll table-scroll--bounded"
              tabIndex={0}
              role="region"
              aria-labelledby={ledgerCaptionId}
            >
              <table className="data-table">
                <caption id={ledgerCaptionId}>
                  Razão Contábil de XP (xp_ledger) — Origem, Item, Bônus e Timestamp
                </caption>
                <thead>
                  <tr>
                    <th scope="col">ID</th>
                    <th scope="col">Tipo de Origem</th>
                    <th scope="col">Item (source_id)</th>
                    <th scope="col">XP Creditado</th>
                    <th scope="col">Registrado em</th>
                  </tr>
                </thead>
                <tbody>
                  {overview.xp_ledger.length > 0 ? (
                    overview.xp_ledger.map((entry) => {
                      const sourceMeta = SOURCE_TYPE_META[entry.source_type] ?? {
                        label: entry.source_type,
                        badgeClass: '',
                      };
                      const isExerciseOrProject =
                        entry.source_type === 'exercise' || entry.source_type === 'project';

                      return (
                        <tr key={entry.id}>
                          <td className="mono text-muted">#{entry.id}</td>
                          <td>
                            <span className={`badge ${sourceMeta.badgeClass} mono`}>
                              {sourceMeta.label} ({entry.source_type})
                            </span>
                          </td>
                          <td className="mono">
                            {isExerciseOrProject ? (
                              <Link to={`/exercises/${encodeURIComponent(entry.source_id)}`}>
                                {entry.source_id}
                              </Link>
                            ) : (
                              entry.source_id
                            )}
                          </td>
                          <td className="mono text-emerald" style={{ fontWeight: 600 }}>
                            +{entry.xp_amount.toLocaleString('pt-BR')} XP
                          </td>
                          <td className="mono text-secondary">
                            {formatDateTimePtBr(entry.created_at)}
                          </td>
                        </tr>
                      );
                    })
                  ) : (
                    <tr>
                      <td colSpan={5} className="text-secondary">
                        Nenhum crédito registrado no <code>xp_ledger</code> até o momento. Todo XP é
                        creditado exclusivamente por aprovação em exercícios, projetos ou
                        conquistas.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </>
      ) : !loading ? (
        <section className="card">
          <h2 className="card-title">Aguardando dados reais de gamificação</h2>
          <p className="text-secondary prose-measure">
            Esta visão consome <code>GET /api/gamification/overview</code> para exibir níveis,
            conquistas, razão contábil e domínio conceitual.
          </p>
        </section>
      ) : null}
    </>
  );
}
