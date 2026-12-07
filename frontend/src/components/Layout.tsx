import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, NavLink, Outlet, useOutletContext } from 'react-router-dom';
import {
  Award,
  DatabaseBackup,
  Flame,
  LayoutDashboard,
  Map,
  ShieldAlert,
  ShieldCheck,
  Terminal,
  Trophy,
  User,
  WifiOff,
} from 'lucide-react';
import { getHealth, getProfile } from '../api/client';
import type { HealthResponse, ProfileResponse } from '../api/types';

export const TELEMETRY_REFRESH_EVENT = 'pra:refresh-telemetry';

export function triggerTelemetryRefresh(): void {
  window.dispatchEvent(new CustomEvent(TELEMETRY_REFRESH_EVENT));
}

export interface LayoutTelemetryContext {
  profile: ProfileResponse | null;
  health: HealthResponse | null;
  apiOffline: boolean;
  refreshTelemetry: () => Promise<void>;
}

export function useLayoutTelemetry(): LayoutTelemetryContext {
  return useOutletContext<LayoutTelemetryContext>();
}

export function Layout() {
  const [profile, setProfile] = useState<ProfileResponse | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [apiOffline, setApiOffline] = useState(false);

  const loadTelemetry = useCallback(async (signal?: AbortSignal) => {
    const [profileResult, healthResult] = await Promise.allSettled([
      getProfile(signal),
      getHealth(signal),
    ]);

    if (signal?.aborted) return;

    if (profileResult.status === 'fulfilled') {
      setProfile(profileResult.value);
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
    window.addEventListener(TELEMETRY_REFRESH_EVENT, handleRefresh);

    return () => {
      controller.abort();
      window.removeEventListener(TELEMETRY_REFRESH_EVENT, handleRefresh);
    };
  }, [loadTelemetry]);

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

  const outletContext = useMemo<LayoutTelemetryContext>(
    () => ({
      profile,
      health,
      apiOffline,
      refreshTelemetry: () => loadTelemetry(),
    }),
    [apiOffline, health, loadTelemetry, profile],
  );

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
            <span className="hud-chip hud-chip--researcher">
              <User size={14} aria-hidden="true" />
              <span className="hud-chip__truncate">
                {profile ? profile.name : 'Pesquisador'}
              </span>
            </span>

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
          <Outlet context={outletContext} />
        </div>
      </main>
    </div>
  );
}
