import {
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type FormEvent,
} from 'react';
import { Link, NavLink, Outlet, useOutletContext } from 'react-router-dom';
import {
  AlertCircle,
  AlertTriangle,
  Award,
  Bot,
  CheckCircle2,
  ChevronDown,
  DatabaseBackup,
  Flame,
  FlaskConical,
  LayoutDashboard,
  Map,
  Plus,
  ShieldAlert,
  ShieldCheck,
  Terminal,
  Trash2,
  Trophy,
  User,
  Users,
  WifiOff,
  X,
} from 'lucide-react';
import {
  ACTIVE_USER_CHANGED_EVENT,
  ApiError,
  DEFAULT_USER_ID,
  createProfile,
  deleteProfile,
  getActiveUserId,
  getHealth,
  getProfile,
  listProfiles,
  setActiveUserId,
} from '../api/client';
import type { HealthResponse, ProfileListItem, ProfileResponse } from '../api/types';
import { ConfirmDialog } from './ConfirmDialog';
import { useToast } from './ToastHost';

export const TELEMETRY_REFRESH_EVENT = 'pra:refresh-telemetry';

export function triggerTelemetryRefresh(): void {
  window.dispatchEvent(new CustomEvent(TELEMETRY_REFRESH_EVENT));
}

export interface LayoutTelemetryContext {
  activeUserId: string;
  profile: ProfileResponse | null;
  health: HealthResponse | null;
  apiOffline: boolean;
  refreshTelemetry: () => Promise<void>;
}

export function useLayoutTelemetry(): LayoutTelemetryContext {
  return useOutletContext<LayoutTelemetryContext>();
}

const SLUG_RE = /^[a-z0-9][a-z0-9_-]{1,39}$/;

export function Layout() {
  const { showToast } = useToast();
  const baseId = useId();

  const [activeUserId, setActiveUserIdState] = useState<string>(() => getActiveUserId());
  const [profileVersion, setProfileVersion] = useState(0);
  const [profile, setProfile] = useState<ProfileResponse | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [apiOffline, setApiOffline] = useState(false);

  // Profile Manager <dialog> state
  const profileDialogRef = useRef<HTMLDialogElement>(null);
  const [profiles, setProfiles] = useState<ProfileListItem[]>([]);
  const [loadingProfiles, setLoadingProfiles] = useState(false);
  const [profilesError, setProfilesError] = useState<string | null>(null);

  const [newName, setNewName] = useState('');
  const [newTrack, setNewTrack] = useState('5G/6G & Open RAN Research');
  const [newSlug, setNewSlug] = useState('');
  const [nameTouched, setNameTouched] = useState(false);
  const [trackTouched, setTrackTouched] = useState(false);
  const [slugTouched, setSlugTouched] = useState(false);
  const [createSubmitted, setCreateSubmitted] = useState(false);
  const [creatingProfile, setCreatingProfile] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const [pendingDelete, setPendingDelete] = useState<ProfileListItem | null>(null);
  const [deletingProfile, setDeletingProfile] = useState(false);

  const newNameRef = useRef<HTMLInputElement>(null);
  const newTrackRef = useRef<HTMLInputElement>(null);
  const newSlugRef = useRef<HTMLInputElement>(null);

  const loadTelemetry = useCallback(async (signal?: AbortSignal) => {
    const [profileResult, healthResult] = await Promise.allSettled([
      getProfile(signal),
      getHealth(signal),
    ]);

    if (signal?.aborted) return;

    if (profileResult.status === 'fulfilled') {
      setProfile(profileResult.value);
      setActiveUserIdState(profileResult.value.id);
    } else {
      setProfile(null);
    }

    if (healthResult.status === 'fulfilled') {
      setHealth(healthResult.value);
      setApiOffline(false);
    } else {
      setHealth(null);
      setApiOffline(true);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadTelemetry(controller.signal);

    const handleRefresh = () => {
      void loadTelemetry();
    };
    const handleUserChanged = (event: Event) => {
      const nextId =
        event instanceof CustomEvent && typeof event.detail === 'string'
          ? event.detail
          : getActiveUserId();
      setActiveUserIdState(nextId);
      setProfileVersion((v) => v + 1);
      void loadTelemetry();
    };

    window.addEventListener(TELEMETRY_REFRESH_EVENT, handleRefresh);
    window.addEventListener(ACTIVE_USER_CHANGED_EVENT, handleUserChanged);

    return () => {
      controller.abort();
      window.removeEventListener(TELEMETRY_REFRESH_EVENT, handleRefresh);
      window.removeEventListener(ACTIVE_USER_CHANGED_EVENT, handleUserChanged);
    };
  }, [loadTelemetry]);

  // Native <dialog> light-dismiss fallback & close listener
  useEffect(() => {
    const dialog = profileDialogRef.current;
    if (!dialog) return;

    const handleClose = () => {
      dialog.returnValue = '';
    };
    dialog.addEventListener('close', handleClose);

    let cleanupFallback: (() => void) | undefined;
    if (!('closedBy' in HTMLDialogElement.prototype)) {
      let pressedOutside = false;
      const isOutside = (e: PointerEvent) => {
        const r = dialog.getBoundingClientRect();
        return (
          e.clientX < r.left ||
          e.clientX > r.right ||
          e.clientY < r.top ||
          e.clientY > r.bottom
        );
      };
      const onPointerDown = (e: PointerEvent) => {
        pressedOutside = isOutside(e);
      };
      const onPointerUp = (e: PointerEvent) => {
        if (pressedOutside && isOutside(e)) {
          dialog.close();
        }
      };
      dialog.addEventListener('pointerdown', onPointerDown);
      dialog.addEventListener('pointerup', onPointerUp);
      cleanupFallback = () => {
        dialog.removeEventListener('pointerdown', onPointerDown);
        dialog.removeEventListener('pointerup', onPointerUp);
      };
    }

    return () => {
      dialog.removeEventListener('close', handleClose);
      cleanupFallback?.();
    };
  }, []);

  const loadProfilesList = useCallback(async () => {
    setLoadingProfiles(true);
    setProfilesError(null);
    try {
      const res = await listProfiles();
      setProfiles(res.profiles);
    } catch (error) {
      setProfiles([]);
      setProfilesError(
        error instanceof ApiError
          ? error.detail
          : 'Não foi possível listar os perfis locais.',
      );
    } finally {
      setLoadingProfiles(false);
    }
  }, []);

  const openProfileManager = () => {
    setCreateError(null);
    setNameTouched(false);
    setTrackTouched(false);
    setSlugTouched(false);
    setCreateSubmitted(false);
    const dialog = profileDialogRef.current;
    if (dialog && !dialog.open) {
      dialog.returnValue = '';
      dialog.showModal();
    }
    void loadProfilesList();
  };

  const handleActivateProfile = (target: ProfileListItem) => {
    setActiveUserId(target.id);
    setActiveUserIdState(target.id);
    setProfileVersion((v) => v + 1);
    void loadTelemetry();
    profileDialogRef.current?.close();
    showToast({
      title: 'Perfil ativo alternado',
      description: `${target.name} (${target.id}) · Lv.${target.level} · ${target.total_xp.toLocaleString('pt-BR')} XP`,
      variant: 'success',
    });
  };

  const trimmedName = newName.trim();
  const trimmedTrack = newTrack.trim();
  const trimmedSlug = newSlug.trim();

  const nameError =
    (nameTouched || createSubmitted) && trimmedName.length === 0
      ? 'Informe o nome do pesquisador.'
      : (nameTouched || createSubmitted) && trimmedName.length > 120
        ? 'Nome deve ter no máximo 120 caracteres.'
        : null;

  const trackError =
    (trackTouched || createSubmitted) && trimmedTrack.length === 0
      ? 'Informe a trilha de pesquisa.'
      : (trackTouched || createSubmitted) && trimmedTrack.length > 200
        ? 'Trilha deve ter no máximo 200 caracteres.'
        : null;

  const slugError =
    (slugTouched || createSubmitted) && trimmedSlug.length > 0 && !SLUG_RE.test(trimmedSlug)
      ? 'Use 2 a 40 caracteres: letras minúsculas, dígitos, "-" ou "_", iniciando com letra/dígito.'
      : null;

  const handleCreateProfile = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (creatingProfile) return;

    setCreateSubmitted(true);
    setNameTouched(true);
    setTrackTouched(true);
    setSlugTouched(true);
    setCreateError(null);

    if (trimmedName.length === 0 || trimmedName.length > 120) {
      newNameRef.current?.focus();
      return;
    }
    if (trimmedTrack.length === 0 || trimmedTrack.length > 200) {
      newTrackRef.current?.focus();
      return;
    }
    if (trimmedSlug.length > 0 && !SLUG_RE.test(trimmedSlug)) {
      newSlugRef.current?.focus();
      return;
    }

    setCreatingProfile(true);
    try {
      const created = await createProfile({
        id: trimmedSlug.length > 0 ? trimmedSlug : undefined,
        name: trimmedName,
        research_track: trimmedTrack,
      });
      setNewName('');
      setNewSlug('');
      setNameTouched(false);
      setTrackTouched(false);
      setSlugTouched(false);
      setCreateSubmitted(false);
      await loadProfilesList();
      showToast({
        title: 'Novo perfil criado',
        description: `${created.name} (${created.id}). Clique em "Ativar" para alternar para este perfil.`,
        variant: 'success',
      });
    } catch (error) {
      const detail =
        error instanceof ApiError ? error.detail : 'Erro ao criar perfil de pesquisador.';
      setCreateError(detail);
      showToast({
        title: 'Falha ao criar perfil',
        description: detail,
        variant: 'error',
      });
    } finally {
      setCreatingProfile(false);
    }
  };

  const handleConfirmDeleteProfile = async () => {
    const target = pendingDelete;
    setPendingDelete(null);
    if (!target || deletingProfile) return;

    setDeletingProfile(true);
    try {
      await deleteProfile(target.id);
      if (target.id === activeUserId) {
        setActiveUserId(DEFAULT_USER_ID);
        setActiveUserIdState(DEFAULT_USER_ID);
        setProfileVersion((v) => v + 1);
        void loadTelemetry();
      }
      await loadProfilesList();
      showToast({
        title: 'Perfil excluído',
        description: `O perfil "${target.name}" (${target.id}) foi removido.`,
        variant: 'info',
      });
    } catch (error) {
      showToast({
        title: 'Não foi possível excluir perfil',
        description: error instanceof ApiError ? error.detail : 'Erro ao excluir perfil.',
        variant: 'error',
      });
    } finally {
      setDeletingProfile(false);
    }
  };

  const sandboxEngine = health?.sandbox.active_engine;
  const sandboxLabel = apiOffline
    ? 'API: Offline'
    : sandboxEngine === 'docker'
      ? 'Sandbox: Docker'
      : sandboxEngine === 'bwrap'
        ? 'Sandbox: bwrap'
        : health
          ? 'Sandbox: Indisponível'
          : 'Sandbox: Verificando';

  const sandboxClass = apiOffline
    ? 'hud-chip--sandbox-off'
    : sandboxEngine === 'docker'
      ? 'hud-chip--sandbox-ok'
      : sandboxEngine === 'bwrap'
        ? 'hud-chip--sandbox-warn'
        : 'hud-chip--sandbox-off';

  const SandboxIcon = apiOffline
    ? WifiOff
    : sandboxEngine === 'docker'
      ? ShieldCheck
      : ShieldAlert;

  const ollamaActive = Boolean(health?.ollama?.enabled && health?.ollama?.available);
  const tutorLabel = ollamaActive
    ? `Ollama (${health?.ollama?.model})`
    : 'Tutor: Offline';

  const outletContext = useMemo<LayoutTelemetryContext>(
    () => ({
      activeUserId,
      profile,
      health,
      apiOffline,
      refreshTelemetry: () => loadTelemetry(),
    }),
    [activeUserId, apiOffline, health, loadTelemetry, profile],
  );

  const profileDialogTitleId = `${baseId}-profiles-title`;
  const newNameId = `${baseId}-new-name`;
  const newNameErrId = `${baseId}-new-name-err`;
  const newTrackId = `${baseId}-new-track`;
  const newTrackErrId = `${baseId}-new-track-err`;
  const newSlugId = `${baseId}-new-slug`;
  const newSlugHintId = `${baseId}-new-slug-hint`;
  const newSlugErrId = `${baseId}-new-slug-err`;

  return (
    <div className="app-shell">
      <a href="#main-content" className="skip-link">
        Pular para o conteúdo principal
      </a>

      <header className="app-header">
        <div className="header-inner">
          <Link to="/" className="brand-link">
            <span className="brand-mark" aria-hidden="true">
              <Terminal size={18} />
            </span>
            <span className="brand-text">
              <span className="brand-title">Python Research Academy</span>
              <span className="brand-subtitle">5G/6G · Open RAN · Scientific Lab</span>
            </span>
          </Link>

          <nav aria-label="Navegação principal" className="main-nav">
            <ul className="nav-list">
              <li>
                <NavLink to="/" end className="nav-link">
                  <LayoutDashboard size={16} aria-hidden="true" />
                  <span>Dashboard</span>
                </NavLink>
              </li>
              <li>
                <NavLink to="/roadmap" className="nav-link">
                  <Map size={16} aria-hidden="true" />
                  <span>Roadmap</span>
                </NavLink>
              </li>
              <li>
                <NavLink to="/playground" className="nav-link">
                  <FlaskConical size={16} aria-hidden="true" />
                  <span>Laboratório NS-3</span>
                </NavLink>
              </li>
              <li>
                <NavLink to="/achievements" className="nav-link">
                  <Trophy size={16} aria-hidden="true" />
                  <span>Conquistas</span>
                </NavLink>
              </li>
              <li>
                <NavLink to="/history" className="nav-link">
                  <DatabaseBackup size={16} aria-hidden="true" />
                  <span>Histórico &amp; Backups</span>
                </NavLink>
              </li>
            </ul>
          </nav>

          <div className="header-hud" role="group" aria-label="Status do pesquisador e sandbox">
            <button
              type="button"
              className="hud-chip hud-chip--researcher hud-chip--button"
              onClick={openProfileManager}
            >
              <User size={14} aria-hidden="true" />
              <span className="hud-chip__truncate">
                {profile ? profile.name : 'Pesquisador'}
              </span>
              <ChevronDown size={13} aria-hidden="true" />
              <span className="visually-hidden"> — Gerenciar perfis locais</span>
            </button>

            <span className="hud-chip hud-chip--xp">
              <Award size={14} aria-hidden="true" />
              <span>
                {profile
                  ? `Lv.${profile.level} · ${profile.total_xp.toLocaleString('pt-BR')} XP`
                  : 'Lv.— · — XP'}
              </span>
            </span>

            <span className="hud-chip hud-chip--streak">
              <Flame size={14} aria-hidden="true" />
              <span>
                {profile ? `Streak ${profile.current_streak}d` : 'Streak —'}
              </span>
            </span>

            <span className={`hud-chip ${sandboxClass}`}>
              <SandboxIcon size={14} aria-hidden="true" />
              <span>{sandboxLabel}</span>
            </span>
          </div>
        </div>
      </header>

      <main id="main-content" tabIndex={-1} className="app-main">
        <div className="page-container">
          <Outlet key={`${activeUserId}-${profileVersion}`} context={outletContext} />
        </div>
      </main>

      <footer className="app-footer">
        <div className="app-footer__inner">
          <span className="text-muted mono" style={{ fontSize: '0.78rem' }}>
            Python Research Academy {health ? `v${health.version}` : ''} · SQLite{' '}
            {health?.database.journal_mode?.toUpperCase() ?? 'WAL'} · Perfil:{' '}
            <strong>{activeUserId}</strong>
          </span>

          <span
            className={`hud-chip ${ollamaActive ? 'hud-chip--sandbox-ok' : ''}`}
            style={{ fontSize: '0.75rem' }}
          >
            <Bot size={14} aria-hidden="true" />
            <span>{tutorLabel}</span>
          </span>
        </div>
      </footer>

      {/* Modal Nativo <dialog> Gerenciador de Perfis Multi-Usuário */}
      <dialog
        ref={profileDialogRef}
        className="profile-dialog"
        aria-labelledby={profileDialogTitleId}
        {...({ closedby: 'any' } as Record<string, unknown>)}
      >
        <div className="inspection-dialog__header">
          <div>
            <p className="page-eyebrow">Multi-Perfil Local · Header X-User-Id</p>
            <h1 id={profileDialogTitleId} className="dialog-title">
              Gerenciador de Perfis
            </h1>
          </div>

          <form method="dialog">
            <button
              type="submit"
              value="close"
              className="btn btn-secondary btn-sm"
              {...({ autofocus: '' } as Record<string, unknown>)}
            >
              <X size={15} aria-hidden="true" />
              <span>
                Fechar<span className="visually-hidden"> gerenciador de perfis</span>
              </span>
            </button>
          </form>
        </div>

        <div className="inspection-dialog__body">
          {/* Perfis existentes */}
          <section className="section-stack" style={{ gap: 'var(--space-3)' }}>
            <div className="section-heading-row" style={{ marginBlockEnd: 0 }}>
              <h2 className="card-title">
                <Users size={17} aria-hidden="true" className="text-cyan" />
                <span>Perfis Disponíveis ({profiles.length})</span>
              </h2>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => void loadProfilesList()}
                disabled={loadingProfiles}
              >
                <span>{loadingProfiles ? 'Carregando...' : 'Atualizar'}</span>
              </button>
            </div>

            {profilesError ? (
              <div className="status-banner status-banner--warning" role="status">
                <AlertCircle size={17} aria-hidden="true" />
                <span>{profilesError}</span>
              </div>
            ) : null}

            {profiles.length > 0 ? (
              <ul className="profiles-list">
                {profiles.map((item) => {
                  const isActive = item.id === activeUserId;
                  return (
                    <li
                      key={item.id}
                      className={`profile-list-card${
                        isActive ? ' profile-list-card--active' : ''
                      }`}
                    >
                      <div className="profile-list-card__info">
                        <div className="profile-badges-row">
                          <strong>{item.name}</strong>
                          <span className="badge mono" style={{ fontSize: '0.72rem' }}>
                            {item.id}
                          </span>
                          {isActive ? (
                            <span className="badge difficulty-badge--easy">
                              <CheckCircle2 size={12} aria-hidden="true" />
                              <span>Ativo</span>
                            </span>
                          ) : null}
                        </div>
                        <p className="text-secondary" style={{ fontSize: '0.84rem' }}>
                          {item.research_track}
                        </p>
                        <p className="mono text-muted" style={{ fontSize: '0.76rem' }}>
                          Lv.{item.level} ({item.level_title}) ·{' '}
                          {item.total_xp.toLocaleString('pt-BR')} XP
                        </p>
                      </div>

                      <div className="form-actions-row">
                        {!isActive ? (
                          <button
                            type="button"
                            className="btn btn-primary btn-sm"
                            onClick={() => handleActivateProfile(item)}
                          >
                            <CheckCircle2 size={14} aria-hidden="true" />
                            <span>Ativar</span>
                          </button>
                        ) : null}
                        {item.id !== DEFAULT_USER_ID ? (
                          <button
                            type="button"
                            className="btn btn-danger btn-sm"
                            onClick={() => setPendingDelete(item)}
                            disabled={deletingProfile}
                          >
                            <Trash2 size={14} aria-hidden="true" />
                            <span>Excluir</span>
                          </button>
                        ) : null}
                      </div>
                    </li>
                  );
                })}
              </ul>
            ) : !loadingProfiles ? (
              <p className="text-secondary">Nenhum perfil encontrado.</p>
            ) : null}
          </section>

          <hr style={{ border: 0, borderBlockStart: '1px solid var(--border-subtle)', margin: 0 }} />

          {/* Criar Novo Perfil */}
          <form
            className="section-stack"
            style={{ gap: 'var(--space-3)' }}
            onSubmit={(e) => void handleCreateProfile(e)}
            noValidate
          >
            <h2 className="card-title">
              <Plus size={17} aria-hidden="true" className="text-emerald" />
              <span>Criar Novo Perfil de Pesquisador</span>
            </h2>

            {createError ? (
              <div className="status-banner status-banner--error" role="alert">
                <AlertCircle size={17} aria-hidden="true" />
                <span>{createError}</span>
              </div>
            ) : null}

            <div className="form-grid">
              <div className="form-field">
                <label htmlFor={newNameId} className="form-label">
                  Nome do pesquisador <span aria-hidden="true">*</span>
                </label>
                <input
                  ref={newNameRef}
                  id={newNameId}
                  name="name"
                  type="text"
                  className={`form-input${nameError ? ' user-invalid-fallback' : ''}`}
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  onBlur={() => setNameTouched(true)}
                  maxLength={120}
                  required
                  placeholder="Ex.: Dra. Ana Silva"
                  aria-invalid={nameError ? 'true' : 'false'}
                  aria-describedby={nameError ? newNameErrId : undefined}
                />
                {nameError ? (
                  <p id={newNameErrId} className="form-error">
                    <AlertTriangle size={14} aria-hidden="true" />
                    <span>{nameError}</span>
                  </p>
                ) : null}
              </div>

              <div className="form-field">
                <label htmlFor={newSlugId} className="form-label">
                  Identificador slug (opcional)
                </label>
                <span id={newSlugHintId} className="form-hint">
                  2–40 chars (<code>a-z</code>, <code>0-9</code>, <code>-</code>, <code>_</code>).
                </span>
                <input
                  ref={newSlugRef}
                  id={newSlugId}
                  name="id"
                  type="text"
                  className={`form-input mono${slugError ? ' user-invalid-fallback' : ''}`}
                  value={newSlug}
                  onChange={(e) => setNewSlug(e.target.value)}
                  onBlur={() => setSlugTouched(true)}
                  pattern="^[a-z0-9][a-z0-9_-]{1,39}$"
                  maxLength={40}
                  autoCorrect="off"
                  autoCapitalize="none"
                  spellCheck={false}
                  placeholder="Ex.: ana-6g-lab"
                  aria-invalid={slugError ? 'true' : 'false'}
                  aria-describedby={slugError ? `${newSlugHintId} ${newSlugErrId}` : newSlugHintId}
                />
                {slugError ? (
                  <p id={newSlugErrId} className="form-error">
                    <AlertTriangle size={14} aria-hidden="true" />
                    <span>{slugError}</span>
                  </p>
                ) : null}
              </div>
            </div>

            <div className="form-field">
              <label htmlFor={newTrackId} className="form-label">
                Trilha de pesquisa <span aria-hidden="true">*</span>
              </label>
              <input
                ref={newTrackRef}
                id={newTrackId}
                name="research_track"
                type="text"
                className={`form-input${trackError ? ' user-invalid-fallback' : ''}`}
                value={newTrack}
                onChange={(e) => setNewTrack(e.target.value)}
                onBlur={() => setTrackTouched(true)}
                maxLength={200}
                required
                aria-invalid={trackError ? 'true' : 'false'}
                aria-describedby={trackError ? newTrackErrId : undefined}
              />
              {trackError ? (
                <p id={newTrackErrId} className="form-error">
                  <AlertTriangle size={14} aria-hidden="true" />
                  <span>{trackError}</span>
                </p>
              ) : null}
            </div>

            <div className="form-actions-row">
              <button
                type="submit"
                className="btn btn-emerald btn-sm"
                disabled={creatingProfile}
              >
                <Plus size={14} aria-hidden="true" />
                <span>{creatingProfile ? 'Criando perfil...' : 'Criar Perfil'}</span>
              </button>
            </div>
          </form>
        </div>
      </dialog>

      <ConfirmDialog
        open={pendingDelete !== null}
        title="Excluir perfil de pesquisador?"
        description={
          pendingDelete
            ? `Tem certeza que deseja excluir o perfil "${pendingDelete.name}" (${pendingDelete.id})? Todo o progresso, submissões e conquistas vinculados a este perfil serão removidos.`
            : undefined
        }
        confirmLabel="Excluir perfil"
        cancelLabel="Cancelar"
        variant="danger"
        onConfirm={() => void handleConfirmDeleteProfile()}
        onCancel={() => setPendingDelete(null)}
      />
    </div>
  );
}
