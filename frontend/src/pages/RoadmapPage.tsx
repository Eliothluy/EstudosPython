import { useCallback, useEffect, useId, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  ArrowRight,
  Award,
  BookOpen,
  CheckCircle2,
  FolderGit2,
  Layers,
  Lock,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Unlock,
} from 'lucide-react';
import { ApiError, getRoadmap } from '../api/client';
import type { RoadmapModuleItem } from '../api/types';
import { ACADEMIC_TIERS, getTierMeta, type AcademicTierMeta } from '../utils/formatters';
import { useDocumentTitle } from '../utils/useDocumentTitle';

interface TierGroup {
  meta: AcademicTierMeta;
  modules: RoadmapModuleItem[];
}

export function RoadmapPage() {
  useDocumentTitle('Roadmap');
  const baseId = useId();

  const [modules, setModules] = useState<RoadmapModuleItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const loadRoadmap = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setErrorMessage(null);
    try {
      const response = await getRoadmap(signal);
      if (!signal?.aborted) {
        setModules(response.modules);
      }
    } catch (error) {
      if (signal?.aborted) return;
      const message =
        error instanceof ApiError
          ? error.detail
          : 'Não foi possível carregar o roadmap curricular.';
      setErrorMessage(message);
      setModules([]);
    } finally {
      if (!signal?.aborted) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadRoadmap(controller.signal);
    return () => controller.abort();
  }, [loadRoadmap]);

  const orderedModules = useMemo(
    () => [...modules].sort((a, b) => a.order - b.order),
    [modules],
  );

  const tierGroups = useMemo<TierGroup[]>(() => {
    if (orderedModules.length === 0) return [];
    const byTier = new Map<string, RoadmapModuleItem[]>();
    for (const mod of orderedModules) {
      const list = byTier.get(mod.tier) ?? [];
      list.push(mod);
      byTier.set(mod.tier, list);
    }

    const groups: TierGroup[] = [];
    for (const tierMeta of ACADEMIC_TIERS) {
      const tierModules = byTier.get(tierMeta.key);
      if (tierModules && tierModules.length > 0) {
        groups.push({ meta: tierMeta, modules: tierModules });
        byTier.delete(tierMeta.key);
      }
    }

    for (const [extraTier, tierModules] of byTier.entries()) {
      groups.push({ meta: getTierMeta(extraTier), modules: tierModules });
    }

    return groups;
  }, [orderedModules]);

  const totals = useMemo(() => {
    return orderedModules.reduce(
      (acc, mod) => {
        acc.unlocked += mod.is_unlocked ? 1 : 0;
        acc.mastered += mod.is_mastered ? 1 : 0;
        acc.exercisesPassed += mod.exercises_passed;
        acc.exercisesTotal += mod.exercises_total;
        acc.projectsPassed += mod.project_passed ? 1 : 0;
        acc.xpEarned += mod.xp_earned;
        acc.xpPossible += mod.xp_possible;
        return acc;
      },
      {
        unlocked: 0,
        mastered: 0,
        exercisesPassed: 0,
        exercisesTotal: 0,
        projectsPassed: 0,
        xpEarned: 0,
        xpPossible: 0,
      },
    );
  }, [orderedModules]);

  return (
    <>
      <header className="page-header">
        <div>
          <p className="page-eyebrow">
            Trilha Oficial · {tierGroups.length || 5} Tiers &amp; {orderedModules.length || 9}{' '}
            Módulos
          </p>
          <h1>Roadmap Curricular</h1>
          <p className="page-subtitle">
            Progressão estritamente baseada em mérito comprovado: conclua a cota mínima de
            exercícios de cada módulo (ex.: 28/40 no Módulo 00 e 7/10 nos demais) para desbloquear
            o seguinte e finalize os requisitos com o projeto prático para a maestria. Leituras
            teóricas não concedem XP nem desbloqueiam módulos.
          </p>
        </div>

        <button
          type="button"
          className="btn btn-secondary btn-sm"
          onClick={() => void loadRoadmap()}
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
            <strong>Endpoint <code>/api/roadmap</code> indisponível no momento.</strong>
            <p className="text-secondary">{errorMessage}</p>
          </div>
        </div>
      ) : null}

      {orderedModules.length > 0 ? (
        <>
          <section className="grid-metrics">
            <h2 className="visually-hidden">Resumo quantitativo da trilha curricular</h2>
            <article className="stat-card">
              <span className="stat-label">
                <Unlock size={15} aria-hidden="true" className="text-cyan" />
                <span>Módulos Desbloqueados</span>
              </span>
              <span className="stat-value">
                {totals.unlocked} / {orderedModules.length}
              </span>
              <span className="stat-detail">{totals.mastered} com maestria completa</span>
            </article>

            <article className="stat-card">
              <span className="stat-label">
                <CheckCircle2 size={15} aria-hidden="true" className="text-emerald" />
                <span>Exercícios Aprovados</span>
              </span>
              <span className="stat-value">
                {totals.exercisesPassed} / {totals.exercisesTotal}
              </span>
              <span className="stat-detail">Avaliados em testes públicos e ocultos</span>
            </article>

            <article className="stat-card">
              <span className="stat-label">
                <FolderGit2 size={15} aria-hidden="true" style={{ color: 'var(--accent-violet)' }} />
                <span>Projetos Práticos</span>
              </span>
              <span className="stat-value">
                {totals.projectsPassed} / {orderedModules.length}
              </span>
              <span className="stat-detail">Requisito obrigatório para maestria</span>
            </article>

            <article className="stat-card">
              <span className="stat-label">
                <Sparkles size={15} aria-hidden="true" style={{ color: 'var(--accent-amber)' }} />
                <span>XP da Trilha</span>
              </span>
              <span className="stat-value">{totals.xpEarned.toLocaleString('pt-BR')}</span>
              <span className="stat-detail">
                de {totals.xpPossible.toLocaleString('pt-BR')} XP disponíveis
              </span>
            </article>
          </section>

          <div className="section-stack" style={{ gap: 'var(--space-6)' }}>
            {tierGroups.map((group) => {
              const tierMastered = group.modules.filter((m) => m.is_mastered).length;
              const tierUnlocked = group.modules.filter((m) => m.is_unlocked).length;
              return (
                <section key={group.meta.key} className="tier-section">
                  <div className="tier-header">
                    <div>
                      <span className="badge badge--cyan mono">{group.meta.badge}</span>
                      <h2 className="tier-header__title">{group.meta.label}</h2>
                      <p className="text-secondary prose-measure">{group.meta.description}</p>
                    </div>
                    <span className="badge mono">
                      <Layers size={14} aria-hidden="true" />
                      <span>
                        {tierUnlocked}/{group.modules.length} desbloqueados · {tierMastered}{' '}
                        dominado(s)
                      </span>
                    </span>
                  </div>

                  <div className="grid-two">
                    {group.modules.map((mod) => {
                      const exLabelId = `${baseId}-mod-${mod.id}-ex`;
                      const lessonsLabelId = `${baseId}-mod-${mod.id}-lessons`;
                      const xpLabelId = `${baseId}-mod-${mod.id}-xp`;

                      const prevModule = orderedModules.find((m) => m.order === mod.order - 1);
                      const requiredPrevExercises = prevModule?.unlock_next_min_exercises ?? 7;

                      const unlockMet = mod.exercises_passed >= mod.unlock_next_min_exercises;
                      const masteryExMet = mod.exercises_passed >= mod.mastery_min_exercises;
                      const stateClass = mod.is_mastered
                        ? 'roadmap-card--mastered'
                        : mod.is_unlocked
                          ? 'roadmap-card--unlocked'
                          : 'roadmap-card--locked';

                      return (
                        <article key={mod.id} className={`roadmap-card ${stateClass}`}>
                          <div className="section-stack" style={{ gap: 'var(--space-3)' }}>
                            <div className="card-header" style={{ marginBlockEnd: 0 }}>
                              <span className="badge mono">Módulo 0{mod.order}</span>
                              {mod.is_mastered ? (
                                <span className="badge difficulty-badge--easy">
                                  <ShieldCheck size={14} aria-hidden="true" />
                                  <span>Dominado</span>
                                </span>
                              ) : mod.is_unlocked ? (
                                <span className="badge difficulty-badge--intermediate">
                                  <Unlock size={14} aria-hidden="true" />
                                  <span>Desbloqueado</span>
                                </span>
                              ) : (
                                <span className="badge badge--rose">
                                  <Lock size={14} aria-hidden="true" />
                                  <span>Bloqueado</span>
                                </span>
                              )}
                            </div>

                            <div>
                              <h3>{mod.title}</h3>
                              <p className="text-secondary" style={{ marginBlockStart: '0.25rem' }}>
                                {mod.subtitle}
                              </p>
                            </div>

                            {/* Barras de Progresso */}
                            <div className="roadmap-progress-stack">
                              <div className="roadmap-progress-item">
                                <div className="roadmap-progress-item__label">
                                  <span id={exLabelId}>Exercícios Aprovados</span>
                                  <span className="mono">
                                    {mod.exercises_passed} / {mod.exercises_total}
                                  </span>
                                </div>
                                <progress
                                  className="xp-progress"
                                  value={mod.exercises_passed}
                                  max={Math.max(1, mod.exercises_total)}
                                  aria-labelledby={exLabelId}
                                />
                              </div>

                              <div className="roadmap-progress-item">
                                <div className="roadmap-progress-item__label">
                                  <span id={lessonsLabelId}>
                                    <BookOpen
                                      size={13}
                                      aria-hidden="true"
                                      style={{ verticalAlign: 'middle', marginInlineEnd: '0.3rem' }}
                                    />
                                    Lições lidas (informativo · 0 XP)
                                  </span>
                                  <span className="mono">
                                    {mod.lessons_read_count} / {mod.lessons_total}
                                  </span>
                                </div>
                                <progress
                                  className="xp-progress xp-progress--compact"
                                  value={mod.lessons_read_count}
                                  max={Math.max(1, mod.lessons_total)}
                                  aria-labelledby={lessonsLabelId}
                                />
                              </div>

                              <div className="roadmap-progress-item">
                                <div className="roadmap-progress-item__label">
                                  <span id={xpLabelId}>XP conquistado no módulo</span>
                                  <span className="mono">
                                    {mod.xp_earned.toLocaleString('pt-BR')} /{' '}
                                    {mod.xp_possible.toLocaleString('pt-BR')} XP
                                  </span>
                                </div>
                                <progress
                                  className="xp-progress xp-progress--compact"
                                  value={mod.xp_earned}
                                  max={Math.max(1, mod.xp_possible)}
                                  aria-labelledby={xpLabelId}
                                />
                              </div>
                            </div>

                            {/* Indicadores Explícitos de Mérito */}
                            <div className="roadmap-merit-grid">
                              <div className={`merit-box${unlockMet ? ' merit-box--met' : ''}`}>
                                <span className="merit-box__label">
                                  Desbloqueio do próximo módulo
                                </span>
                                <span className="merit-box__value">
                                  {unlockMet ? (
                                    <CheckCircle2
                                      size={14}
                                      aria-hidden="true"
                                      className="text-emerald"
                                    />
                                  ) : (
                                    <Unlock size={14} aria-hidden="true" className="text-cyan" />
                                  )}
                                  <span>
                                    {mod.exercises_passed} / {mod.unlock_next_min_exercises}
                                  </span>
                                </span>
                              </div>

                              <div
                                className={`merit-box${
                                  masteryExMet && mod.project_passed ? ' merit-box--met' : ''
                                }`}
                              >
                                <span className="merit-box__label">Maestria completa</span>
                                <span className="merit-box__value">
                                  {masteryExMet && mod.project_passed ? (
                                    <Award
                                      size={14}
                                      aria-hidden="true"
                                      className="text-emerald"
                                    />
                                  ) : (
                                    <FolderGit2
                                      size={14}
                                      aria-hidden="true"
                                      style={{ color: 'var(--accent-violet)' }}
                                    />
                                  )}
                                  <span>
                                    {mod.exercises_passed}/{mod.mastery_min_exercises} + Projeto{' '}
                                    {mod.project_passed ? 'Aprovado' : 'Pendente'}
                                  </span>
                                </span>
                              </div>
                            </div>
                          </div>

                          <div className="dialog-actions" style={{ justifyContent: 'space-between', alignItems: 'center' }}>
                            {!mod.is_unlocked ? (
                              <span className="text-muted" style={{ fontSize: '0.8rem' }}>
                                Requer {requiredPrevExercises}/{prevModule?.exercises_total ?? 10}{' '}
                                exercícios aprovados no{' '}
                                {prevModule
                                  ? `Módulo 0${prevModule.order}`
                                  : `Módulo 0${Math.max(0, mod.order - 1)}`}
                              </span>
                            ) : (
                              <span className="text-muted mono" style={{ fontSize: '0.78rem' }}>
                                {mod.id}
                              </span>
                            )}
                            <Link
                              to={`/modules/${encodeURIComponent(mod.id)}`}
                              className={`btn btn-sm ${
                                mod.is_unlocked ? 'btn-primary' : 'btn-secondary'
                              }`}
                            >
                              <span>{mod.is_unlocked ? 'Abrir Módulo' : 'Inspecionar Ementa'}</span>
                              <ArrowRight size={15} aria-hidden="true" />
                            </Link>
                          </div>
                        </article>
                      );
                    })}
                  </div>
                </section>
              );
            })}
          </div>
        </>
      ) : !loading ? (
        <section className="card">
          <h2 className="card-title">Dados do roadmap aguardando API REST</h2>
          <p className="text-secondary prose-measure">
            Esta página consome <code>GET /api/roadmap</code> e exibe todos os módulos organizados
            nos tiers acadêmicos assim que o backend estiver ativo.
          </p>
        </section>
      ) : null}
    </>
  );
}
