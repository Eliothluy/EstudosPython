import {
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type ChangeEvent,
  type FormEvent,
} from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  DatabaseBackup,
  Download,
  Eye,
  FileCode2,
  FileJson,
  Filter,
  HardDrive,
  Plus,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  Upload,
  X,
  XCircle,
} from 'lucide-react';
import {
  ApiError,
  createSnapshot,
  exportBackup,
  exportBackupJson,
  getModuleDetail,
  getSubmissions,
  getSubmissionDetail,
  listSnapshots,
  getModules,
  restoreBackup,
  restoreBackupJson,
  restoreSnapshot,
} from '../api/client';
import type {
  BackupSnapshotItem,
  ModuleExerciseSummary,
  ModuleSummary,
  RestoreSummaryResponse,
  SubmissionDetailResponse,
  SubmissionSummary,
} from '../api/types';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { CopyCodeButton } from '../components/CopyCodeButton';
import { triggerTelemetryRefresh, useLayoutTelemetry } from '../components/Layout';
import { PedagogicalFeedback } from '../components/PedagogicalFeedback';
import { useToast } from '../components/ToastHost';
import { formatBytesPtBr, formatDateTimePtBr } from '../utils/formatters';
import { useDocumentTitle } from '../utils/useDocumentTitle';

const PAGE_SIZE = 20;

type PendingRestoreAction =
  | { kind: 'snapshot'; snapshot: BackupSnapshotItem }
  | { kind: 'upload'; file: File; mode: 'json' | 'db' };

function detectUploadMode(file: File): 'json' | 'db' {
  const lower = file.name.toLowerCase();
  if (lower.endsWith('.json') || file.type === 'application/json') {
    return 'json';
  }
  return 'db';
}

export function HistoryBackupPage() {
  useDocumentTitle('Histórico & Backups');
  const { showToast } = useToast();
  const telemetry = useLayoutTelemetry();
  const baseId = useId();

  // Catalog for dynamic filter dropdowns
  const [modules, setModules] = useState<ModuleSummary[]>([]);
  const [moduleExercises, setModuleExercises] = useState<ModuleExerciseSummary[]>([]);

  // Filter form draft vs committed filter state
  const [draftModuleId, setDraftModuleId] = useState('');
  const [draftExerciseId, setDraftExerciseId] = useState('');
  const [appliedModuleId, setAppliedModuleId] = useState('');
  const [appliedExerciseId, setAppliedExerciseId] = useState('');
  const [offset, setOffset] = useState(0);

  // Submissions state
  const [submissions, setSubmissions] = useState<SubmissionSummary[]>([]);
  const [totalSubmissions, setTotalSubmissions] = useState(0);
  const [loadingSubmissions, setLoadingSubmissions] = useState(true);
  const [submissionsError, setSubmissionsError] = useState<string | null>(null);

  // Submission inspection modal (<dialog>)
  const detailDialogRef = useRef<HTMLDialogElement>(null);
  const [inspectedId, setInspectedId] = useState<string | null>(null);
  const [inspectedDetail, setInspectedDetail] = useState<SubmissionDetailResponse | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);

  // Snapshots & backup/restore state
  const [snapshots, setSnapshots] = useState<BackupSnapshotItem[]>([]);
  const [loadingSnapshots, setLoadingSnapshots] = useState(true);
  const [snapshotsError, setSnapshotsError] = useState<string | null>(null);

  const [snapshotNotes, setSnapshotNotes] = useState('');
  const [creatingSnapshot, setCreatingSnapshot] = useState(false);
  const [exportingDb, setExportingDb] = useState(false);
  const [exportingJson, setExportingJson] = useState(false);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [fileTouched, setFileTouched] = useState(false);
  const [restoring, setRestoring] = useState(false);
  const [restoreError, setRestoreError] = useState<string | null>(null);
  const [restoreSummary, setRestoreSummary] = useState<RestoreSummaryResponse | null>(null);
  const [pendingRestore, setPendingRestore] = useState<PendingRestoreAction | null>(null);

  const loadModulesList = useCallback(async (signal?: AbortSignal) => {
    try {
      const list = await getModules(signal);
      if (!signal?.aborted) {
        setModules([...list].sort((a, b) => a.order - b.order));
      }
    } catch {
      if (!signal?.aborted) {
        setModules([]);
      }
    }
  }, []);

  const loadSubmissions = useCallback(
    async (
      params: { moduleId: string; exerciseId: string; offset: number },
      signal?: AbortSignal,
    ) => {
      setLoadingSubmissions(true);
      setSubmissionsError(null);
      try {
        const res = await getSubmissions(
          {
            module_id: params.moduleId || undefined,
            exercise_id: params.exerciseId || undefined,
            limit: PAGE_SIZE,
            offset: params.offset,
          },
          signal,
        );
        if (!signal?.aborted) {
          setSubmissions(res.items);
          setTotalSubmissions(res.total);
        }
      } catch (error) {
        if (signal?.aborted) return;
        setSubmissions([]);
        setTotalSubmissions(0);
        setSubmissionsError(
          error instanceof ApiError
            ? error.detail
            : 'Não foi possível consultar o histórico de submissões.',
        );
      } finally {
        if (!signal?.aborted) {
          setLoadingSubmissions(false);
        }
      }
    },
    [],
  );

  const loadSnapshotsList = useCallback(async (signal?: AbortSignal) => {
    setLoadingSnapshots(true);
    setSnapshotsError(null);
    try {
      const list = await listSnapshots(signal);
      if (!signal?.aborted) {
        setSnapshots(list);
      }
    } catch (error) {
      if (signal?.aborted) return;
      setSnapshots([]);
      setSnapshotsError(
        error instanceof ApiError
          ? error.detail
          : 'Não foi possível consultar os snapshots locais.',
      );
    } finally {
      if (!signal?.aborted) {
        setLoadingSnapshots(false);
      }
    }
  }, []);

  // Initial load for modules and snapshots
  useEffect(() => {
    const controller = new AbortController();
    void loadModulesList(controller.signal);
    void loadSnapshotsList(controller.signal);
    return () => controller.abort();
  }, [loadModulesList, loadSnapshotsList]);

  // Load submissions whenever applied filters or offset change
  useEffect(() => {
    const controller = new AbortController();
    void loadSubmissions(
      {
        moduleId: appliedModuleId,
        exerciseId: appliedExerciseId,
        offset,
      },
      controller.signal,
    );
    return () => controller.abort();
  }, [appliedExerciseId, appliedModuleId, loadSubmissions, offset]);

  // Load exercises of the selected draftModuleId for the exercise selector
  useEffect(() => {
    if (!draftModuleId) {
      setModuleExercises([]);
      return;
    }
    const controller = new AbortController();
    void (async () => {
      try {
        const detail = await getModuleDetail(draftModuleId, controller.signal);
        if (!controller.signal.aborted) {
          const allItems = [...detail.exercises, detail.project];
          setModuleExercises(allItems);
        }
      } catch {
        if (!controller.signal.aborted) {
          setModuleExercises([]);
        }
      }
    })();
    return () => controller.abort();
  }, [draftModuleId]);

  // Native <dialog> lifecycle & fallback light-dismiss for browsers lacking closedby
  useEffect(() => {
    const dialog = detailDialogRef.current;
    if (!dialog) return;

    const handleClose = () => {
      dialog.returnValue = '';
      setInspectedId(null);
      setInspectedDetail(null);
      setDetailError(null);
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

  const openSubmissionModal = async (submissionId: string) => {
    setInspectedId(submissionId);
    setInspectedDetail(null);
    setDetailError(null);
    setLoadingDetail(true);

    const dialog = detailDialogRef.current;
    if (dialog && !dialog.open) {
      dialog.returnValue = '';
      dialog.showModal();
    }

    try {
      const detail = await getSubmissionDetail(submissionId);
      setInspectedDetail(detail);
    } catch (error) {
      setDetailError(
        error instanceof ApiError
          ? error.detail
          : 'Não foi possível carregar os detalhes desta submissão.',
      );
    } finally {
      setLoadingDetail(false);
    }
  };

  const handleApplyFilters = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setAppliedModuleId(draftModuleId);
    setAppliedExerciseId(draftExerciseId.trim());
    setOffset(0);
  };

  const handleClearFilters = () => {
    setDraftModuleId('');
    setDraftExerciseId('');
    setAppliedModuleId('');
    setAppliedExerciseId('');
    setOffset(0);
  };

  const handleRefreshAll = () => {
    void loadSubmissions({
      moduleId: appliedModuleId,
      exerciseId: appliedExerciseId,
      offset,
    });
    void loadSnapshotsList();
  };

  const handleExportDb = async () => {
    if (exportingDb) return;
    setExportingDb(true);
    try {
      const { blob, filename } = await exportBackup();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = filename;
      anchor.click();
      URL.revokeObjectURL(url);
      showToast({
        title: 'Backup .db exportado',
        description: `Arquivo ${filename} gerado via sqlite3.Connection.backup().`,
        variant: 'success',
      });
    } catch (error) {
      showToast({
        title: 'Falha ao exportar .db',
        description:
          error instanceof ApiError ? error.detail : 'Erro inesperado na exportação.',
        variant: 'error',
      });
    } finally {
      setExportingDb(false);
    }
  };

  const handleExportJson = async () => {
    if (exportingJson) return;
    setExportingJson(true);
    try {
      const payload = await exportBackupJson();
      const jsonText = JSON.stringify(payload, null, 2);
      const blob = new Blob([jsonText], { type: 'application/json;charset=utf-8' });
      const slug = payload.exported_at.replace(/[:.]/g, '-');
      const filename = `python-research-academy-${slug}.json`;
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = filename;
      anchor.click();
      URL.revokeObjectURL(url);
      showToast({
        title: 'Backup .json exportado',
        description: `Checksum SHA-256: ${payload.checksum_sha256.slice(0, 16)}…`,
        variant: 'success',
      });
    } catch (error) {
      showToast({
        title: 'Falha ao exportar .json',
        description:
          error instanceof ApiError ? error.detail : 'Erro inesperado na exportação JSON.',
        variant: 'error',
      });
    } finally {
      setExportingJson(false);
    }
  };

  const handleCreateSnapshot = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (creatingSnapshot) return;
    setCreatingSnapshot(true);
    try {
      const snap = await createSnapshot({ notes: snapshotNotes.trim() });
      setSnapshotNotes('');
      showToast({
        title: 'Snapshot local criado',
        description: `${snap.filename} (SHA-256: ${snap.checksum_sha256.slice(0, 16)}…)`,
        variant: 'success',
      });
      void loadSnapshotsList();
    } catch (error) {
      showToast({
        title: 'Erro ao criar snapshot',
        description: error instanceof ApiError ? error.detail : 'Erro ao criar snapshot.',
        variant: 'error',
      });
    } finally {
      setCreatingSnapshot(false);
    }
  };

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    const picked = event.target.files?.[0] ?? null;
    setSelectedFile(picked);
    setRestoreError(null);
    if (picked) {
      setFileTouched(false);
    }
  };

  const handleUploadSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFileTouched(true);
    setRestoreError(null);

    if (!selectedFile) {
      fileInputRef.current?.focus();
      return;
    }

    const mode = detectUploadMode(selectedFile);
    setPendingRestore({
      kind: 'upload',
      file: selectedFile,
      mode,
    });
  };

  const handleConfirmRestore = async () => {
    const action = pendingRestore;
    setPendingRestore(null);
    if (!action || restoring) return;

    setRestoring(true);
    setRestoreError(null);
    setRestoreSummary(null);

    try {
      let summary: RestoreSummaryResponse;

      if (action.kind === 'snapshot') {
        summary = await restoreSnapshot(action.snapshot.id);
      } else if (action.mode === 'json') {
        const rawText = await action.file.text();
        let parsed: unknown;
        try {
          parsed = JSON.parse(rawText);
        } catch {
          // Send raw invalid JSON to /api/backup/restore so backend returns canonical 422 error
          const res = await fetch('/api/backup/restore', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
            body: rawText,
          });
          if (!res.ok) {
            let detail = `Erro HTTP ${res.status}`;
            try {
              const errBody = (await res.json()) as { detail?: unknown };
              if (typeof errBody.detail === 'string') {
                detail = errBody.detail;
              }
            } catch {
              // ignore non-JSON body
            }
            throw new ApiError(detail, { status: res.status, detail });
          }
          summary = (await res.json()) as RestoreSummaryResponse;
          parsed = null;
        }

        if (parsed !== null) {
          if (typeof parsed !== 'object' || Array.isArray(parsed)) {
            throw new ApiError('Payload JSON deve ser um objeto válido de backup.', {
              status: 422,
              detail: 'Payload JSON deve ser um objeto válido de backup.',
            });
          }
          summary = await restoreBackupJson(parsed as Record<string, unknown>);
        }
      } else {
        summary = await restoreBackup(action.file);
      }

      setRestoreSummary(summary!);
      if (action.kind === 'upload') {
        setSelectedFile(null);
        setFileTouched(false);
        if (fileInputRef.current) {
          fileInputRef.current.value = '';
        }
      }

      triggerTelemetryRefresh();
      void telemetry?.refreshTelemetry?.();
      handleRefreshAll();

      showToast({
        title: 'Banco de dados restaurado',
        description: `${summary!.message} (Snapshot de segurança: ${summary!.safety_snapshot_id.slice(0, 8)}…)`,
        variant: 'success',
      });
    } catch (error) {
      const detail =
        error instanceof ApiError
          ? error.detail
          : 'Erro inesperado durante a restauração do backup.';
      setRestoreError(detail);
      showToast({
        title:
          error instanceof ApiError && error.status === 422
            ? 'Falha de integridade / checksum (HTTP 422)'
            : 'Falha ao restaurar backup',
        description: detail,
        variant: 'error',
      });
    } finally {
      setRestoring(false);
    }
  };

  const currentPage = Math.floor(offset / PAGE_SIZE) + 1;
  const totalPages = Math.max(1, Math.ceil(totalSubmissions / PAGE_SIZE));
  const rangeStart = totalSubmissions === 0 ? 0 : offset + 1;
  const rangeEnd = Math.min(totalSubmissions, offset + submissions.length);

  const selectedUploadMode = useMemo(
    () => (selectedFile ? detectUploadMode(selectedFile) : null),
    [selectedFile],
  );

  const moduleSelectId = `${baseId}-filter-module`;
  const exerciseSelectId = `${baseId}-filter-exercise`;
  const subsCaptionId = `${baseId}-submissions-caption`;
  const snapsCaptionId = `${baseId}-snapshots-caption`;
  const notesInputId = `${baseId}-snapshot-notes`;
  const uploadInputId = `${baseId}-restore-file`;
  const uploadHintId = `${baseId}-restore-hint`;
  const uploadErrorId = `${baseId}-restore-error`;
  const detailTitleId = `${baseId}-detail-dialog-title`;

  const uploadMissingError =
    fileTouched && !selectedFile ? 'Selecione um arquivo .db ou .json antes de restaurar.' : null;

  return (
    <>
      <header className="page-header">
        <div>
          <p className="page-eyebrow">Auditoria &amp; Continuidade · SQLite WAL</p>
          <h1>Histórico &amp; Backups</h1>
          <p className="page-subtitle">
            Filtre e inspecione submissões executadas no sandbox efêmero, exporte backups
            consistentes (.db / .json) e restaure snapshots verificados por checksum SHA-256.
          </p>
        </div>

        <button
          type="button"
          className="btn btn-secondary btn-sm"
          onClick={handleRefreshAll}
          disabled={loadingSubmissions || loadingSnapshots}
        >
          <RefreshCw size={15} aria-hidden="true" />
          <span>{loadingSubmissions || loadingSnapshots ? 'Atualizando...' : 'Atualizar'}</span>
        </button>
      </header>

      {/* ====================================================================
          SEÇÃO 1: HISTÓRICO DE SUBMISSÕES
         ==================================================================== */}
      <section className="card section-stack">
        <div className="section-heading-row" style={{ marginBlockEnd: 0 }}>
          <div>
            <h2 className="card-title">
              <FileCode2 size={18} aria-hidden="true" className="text-cyan" />
              <span>Histórico de Submissões</span>
            </h2>
            <p className="text-secondary" style={{ fontSize: '0.88rem' }}>
              Inspecione código submetido, testes públicos/ocultos, stdout/stderr e diagnóstico
              pedagógico.
            </p>
          </div>
          <span className="badge mono">
            Total: {totalSubmissions.toLocaleString('pt-BR')} submissão(ões)
          </span>
        </div>

        <search>
          <form className="filters-card" onSubmit={handleApplyFilters}>
            <div className="filters-row">
              <div className="form-field">
                <label htmlFor={moduleSelectId} className="form-label">
                  Filtrar por módulo
                </label>
                <select
                  id={moduleSelectId}
                  name="module_id"
                  className="form-select"
                  value={draftModuleId}
                  onChange={(e) => {
                    setDraftModuleId(e.target.value);
                    setDraftExerciseId('');
                  }}
                >
                  <option value="">Todos os módulos</option>
                  {modules.map((mod) => (
                    <option key={mod.id} value={mod.id}>
                      Módulo 0{mod.order} — {mod.title}
                    </option>
                  ))}
                </select>
              </div>

              <div className="form-field">
                <label htmlFor={exerciseSelectId} className="form-label">
                  Filtrar por exercício / projeto
                </label>
                {draftModuleId && moduleExercises.length > 0 ? (
                  <select
                    id={exerciseSelectId}
                    name="exercise_id"
                    className="form-select"
                    value={draftExerciseId}
                    onChange={(e) => setDraftExerciseId(e.target.value)}
                  >
                    <option value="">Todos os itens do módulo</option>
                    {moduleExercises.map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.id} — {item.title}
                      </option>
                    ))}
                  </select>
                ) : (
                  <input
                    id={exerciseSelectId}
                    name="exercise_id"
                    type="search"
                    className="form-input"
                    value={draftExerciseId}
                    onChange={(e) => setDraftExerciseId(e.target.value)}
                    placeholder="Ex.: m01-ex01"
                    autoCorrect="off"
                    autoCapitalize="none"
                    spellCheck={false}
                  />
                )}
              </div>

              <div className="form-actions-row">
                <button type="submit" className="btn btn-primary btn-sm">
                  <Filter size={14} aria-hidden="true" />
                  <span>Filtrar</span>
                </button>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={handleClearFilters}
                  disabled={
                    !draftModuleId &&
                    !draftExerciseId &&
                    !appliedModuleId &&
                    !appliedExerciseId
                  }
                >
                  <RotateCcw size={14} aria-hidden="true" />
                  <span>Limpar</span>
                </button>
              </div>
            </div>
          </form>
        </search>

        {submissionsError ? (
          <div className="status-banner status-banner--warning" role="status">
            <AlertCircle size={18} aria-hidden="true" />
            <div>
              <strong>Endpoint <code>/api/submissions</code> indisponível no momento.</strong>
              <p className="text-secondary">{submissionsError}</p>
            </div>
          </div>
        ) : null}

        <div
          className="table-scroll table-scroll--bounded"
          tabIndex={0}
          role="region"
          aria-labelledby={subsCaptionId}
        >
          <table className="data-table">
            <caption id={subsCaptionId}>
              Submissões Executadas no Sandbox ({totalSubmissions} no filtro atual)
            </caption>
            <thead>
              <tr>
                <th scope="col">Data / Hora</th>
                <th scope="col">Exercício</th>
                <th scope="col">Resultado</th>
                <th scope="col">Testes</th>
                <th scope="col">Tempo / Motor</th>
                <th scope="col">XP</th>
                <th scope="col">Inspeção</th>
              </tr>
            </thead>
            <tbody>
              {submissions.length > 0 ? (
                submissions.map((sub) => (
                  <tr key={sub.id}>
                    <td className="mono text-secondary">{formatDateTimePtBr(sub.created_at)}</td>
                    <td>
                      <Link
                        to={`/exercises/${encodeURIComponent(sub.exercise_id)}`}
                        style={{ fontWeight: 600 }}
                      >
                        {sub.exercise_title ?? sub.exercise_id}
                      </Link>
                      <div className="mono text-muted" style={{ fontSize: '0.74rem' }}>
                        {sub.exercise_id}
                        {sub.module_id ? ` · ${sub.module_id}` : ''}
                      </div>
                    </td>
                    <td>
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
                        <span>
                          {sub.passed
                            ? 'Aprovado'
                            : sub.timed_out
                              ? 'Timeout'
                              : sub.error_type || 'Falhou'}
                        </span>
                      </span>
                    </td>
                    <td className="mono">
                      Públicos {sub.public_passed}/{sub.public_total} · Ocultos{' '}
                      {sub.hidden_passed}/{sub.hidden_total}
                    </td>
                    <td className="mono">
                      {sub.execution_time_ms.toFixed(0)} ms · {sub.sandbox_engine}
                    </td>
                    <td className="mono">
                      {sub.xp_awarded > 0 ? (
                        <span className="text-emerald">+{sub.xp_awarded} XP</span>
                      ) : (
                        <span className="text-muted">0 XP</span>
                      )}
                    </td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => void openSubmissionModal(sub.id)}
                      >
                        <Eye size={14} aria-hidden="true" />
                        <span>
                          Inspecionar
                          <span className="visually-hidden">
                            {' '}
                            submissão de {sub.exercise_title ?? sub.exercise_id} em{' '}
                            {formatDateTimePtBr(sub.created_at)}
                          </span>
                        </span>
                      </button>
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={7} className="text-secondary">
                    {loadingSubmissions
                      ? 'Consultando submissões...'
                      : 'Nenhuma submissão encontrada para os filtros aplicados.'}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        <div className="pagination-bar">
          <span className="mono text-secondary" style={{ fontSize: '0.82rem' }}>
            Mostrando {rangeStart}–{rangeEnd} de {totalSubmissions} · Página {currentPage} de{' '}
            {totalPages}
          </span>
          <div className="form-actions-row">
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => setOffset((prev) => Math.max(0, prev - PAGE_SIZE))}
              disabled={offset === 0 || loadingSubmissions}
            >
              <ChevronLeft size={15} aria-hidden="true" />
              <span>Anterior</span>
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => setOffset((prev) => prev + PAGE_SIZE)}
              disabled={offset + PAGE_SIZE >= totalSubmissions || loadingSubmissions}
            >
              <span>Próxima</span>
              <ChevronRight size={15} aria-hidden="true" />
            </button>
          </div>
        </div>
      </section>

      {/* ====================================================================
          SEÇÃO 2: BACKUP, EXPORTAÇÃO & RESTAURAÇÃO COM SHA-256
         ==================================================================== */}
      <section className="card section-stack">
        <div className="section-heading-row" style={{ marginBlockEnd: 0 }}>
          <div>
            <h2 className="card-title">
              <DatabaseBackup size={18} aria-hidden="true" className="text-emerald" />
              <span>Backup &amp; Restauração</span>
            </h2>
            <p className="text-secondary" style={{ fontSize: '0.88rem' }}>
              Exportação consistente via <code>sqlite3.Connection.backup()</code> e JSON assinado
              com SHA-256 canônico. Toda restauração cria automaticamente um snapshot prévio de
              segurança.
            </p>
          </div>
        </div>

        {restoreError ? (
          <div className="status-banner status-banner--error" role="alert">
            <ShieldAlert size={18} aria-hidden="true" />
            <div>
              <strong>Erro na verificação ou restauração do backup</strong>
              <p className="text-secondary">{restoreError}</p>
            </div>
          </div>
        ) : null}

        {restoreSummary ? (
          <div className="status-banner status-banner--success" role="status">
            <ShieldCheck size={18} aria-hidden="true" />
            <div>
              <strong>{restoreSummary.message}</strong>
              <p className="text-secondary mono" style={{ fontSize: '0.8rem' }}>
                Origem: {restoreSummary.source} · SHA-256:{' '}
                {restoreSummary.checksum_sha256.slice(0, 16)}… · Snapshot de segurança:{' '}
                {restoreSummary.safety_snapshot_id}
              </p>
            </div>
          </div>
        ) : null}

        <div className="backup-actions-grid">
          {/* Exportação + Criar Snapshot Local */}
          <div className="backup-box">
            <div>
              <h3>Exportar Estado Atual</h3>
              <p className="text-secondary" style={{ fontSize: '0.85rem', marginBlockStart: '0.25rem' }}>
                Baixe uma cópia completa do banco SQLite ou um arquivo JSON verificável com
                assinatura SHA-256 das 8 tabelas.
              </p>
            </div>

            <div className="backup-export-buttons">
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => void handleExportDb()}
                disabled={exportingDb}
              >
                <Download size={15} aria-hidden="true" />
                <span>{exportingDb ? 'Exportando .db...' : 'Baixar Backup .db'}</span>
              </button>

              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => void handleExportJson()}
                disabled={exportingJson}
              >
                <FileJson size={15} aria-hidden="true" />
                <span>{exportingJson ? 'Exportando .json...' : 'Baixar Backup .json'}</span>
              </button>
            </div>

            <hr style={{ border: 0, borderBlockStart: '1px solid var(--border-subtle)', margin: 0 }} />

            <form
              className="section-stack"
              style={{ gap: 'var(--space-3)' }}
              onSubmit={(e) => void handleCreateSnapshot(e)}
            >
              <h3>Criar Snapshot Local</h3>
              <div className="form-field">
                <label htmlFor={notesInputId} className="form-label">
                  Notas do snapshot (opcional)
                </label>
                <input
                  id={notesInputId}
                  name="notes"
                  type="text"
                  className="form-input"
                  value={snapshotNotes}
                  onChange={(e) => setSnapshotNotes(e.target.value)}
                  maxLength={500}
                  placeholder="Ex.: Antes de iniciar o Módulo 06"
                />
              </div>

              <div className="form-actions-row">
                <button
                  type="submit"
                  className="btn btn-emerald btn-sm"
                  disabled={creatingSnapshot}
                >
                  <Plus size={15} aria-hidden="true" />
                  <span>{creatingSnapshot ? 'Gerando...' : 'Criar Snapshot'}</span>
                </button>
              </div>
            </form>
          </div>

          {/* Upload para Restaurar (.db ou .json) */}
          <form className="backup-box" onSubmit={handleUploadSubmit} noValidate>
            <div>
              <h3>Restaurar a partir de Arquivo</h3>
              <p className="text-secondary" style={{ fontSize: '0.85rem', marginBlockStart: '0.25rem' }}>
                Envie um arquivo <code>.db</code> ou <code>.json</code>. A rota e a verificação de
                integridade (<code>PRAGMA integrity_check</code> ou SHA-256) são selecionadas
                automaticamente.
              </p>
            </div>

            <div className="form-field">
              <label htmlFor={uploadInputId} className="form-label">
                Arquivo de backup (<code>.db</code> ou <code>.json</code>){' '}
                <span aria-hidden="true">*</span>
              </label>
              <span id={uploadHintId} className="form-hint">
                Arquivos adulterados ou com checksum divergente serão rejeitados com erro HTTP 422.
              </span>
              <input
                ref={fileInputRef}
                id={uploadInputId}
                name="backup_file"
                type="file"
                accept=".db,.sqlite,.sqlite3,.json,application/json,application/octet-stream"
                className={`form-file-input${uploadMissingError ? ' user-invalid-fallback' : ''}`}
                onChange={handleFileChange}
                required
                aria-invalid={uploadMissingError ? 'true' : 'false'}
                aria-describedby={
                  uploadMissingError ? `${uploadHintId} ${uploadErrorId}` : uploadHintId
                }
              />
              {uploadMissingError ? (
                <p id={uploadErrorId} className="form-error">
                  <AlertTriangle size={14} aria-hidden="true" />
                  <span>{uploadMissingError}</span>
                </p>
              ) : null}
            </div>

            {selectedFile ? (
              <div className="status-banner status-banner--info">
                <Upload size={16} aria-hidden="true" />
                <div className="mono" style={{ fontSize: '0.8rem' }}>
                  <strong>{selectedFile.name}</strong> ({formatBytesPtBr(selectedFile.size)})
                  <div className="text-secondary">
                    Rota detectada:{' '}
                    <code>
                      {selectedUploadMode === 'json'
                        ? 'POST /api/backup/restore/json'
                        : 'POST /api/backup/restore'}
                    </code>
                  </div>
                </div>
              </div>
            ) : null}

            <div className="form-actions-row" style={{ marginBlockStart: 'auto' }}>
              <button
                type="submit"
                className="btn btn-danger btn-sm"
                disabled={restoring}
              >
                <DatabaseBackup size={15} aria-hidden="true" />
                <span>{restoring ? 'Restaurando...' : 'Restaurar Arquivo'}</span>
              </button>
            </div>
          </form>
        </div>

        {snapshotsError ? (
          <div className="status-banner status-banner--warning" role="status">
            <AlertCircle size={18} aria-hidden="true" />
            <div>
              <strong>Endpoint <code>/api/backup/snapshots</code> indisponível no momento.</strong>
              <p className="text-secondary">{snapshotsError}</p>
            </div>
          </div>
        ) : null}

        {/* Tabela de Snapshots Locais */}
        <div
          className="table-scroll table-scroll--bounded"
          tabIndex={0}
          role="region"
          aria-labelledby={snapsCaptionId}
        >
          <table className="data-table">
            <caption id={snapsCaptionId}>
              Snapshots Locais Registrados em <code>data/backups</code> ({snapshots.length})
            </caption>
            <thead>
              <tr>
                <th scope="col">ID</th>
                <th scope="col">Arquivo</th>
                <th scope="col">Checksum SHA-256</th>
                <th scope="col">Tamanho</th>
                <th scope="col">Notas</th>
                <th scope="col">Em Disco</th>
                <th scope="col">Criado em</th>
                <th scope="col">Ação</th>
              </tr>
            </thead>
            <tbody>
              {snapshots.length > 0 ? (
                snapshots.map((snap) => (
                  <tr key={snap.id}>
                    <td className="mono text-muted" style={{ fontSize: '0.78rem' }}>
                      {snap.id}
                    </td>
                    <td className="mono">{snap.filename}</td>
                    <td className="mono" style={{ fontSize: '0.78rem', overflowWrap: 'anywhere', maxInlineSize: '15rem' }}>
                      {snap.checksum_sha256}
                    </td>
                    <td className="mono">{formatBytesPtBr(snap.size_bytes)}</td>
                    <td>{snap.notes || '—'}</td>
                    <td>
                      {snap.exists_on_disk ? (
                        <span className="badge difficulty-badge--easy">
                          <HardDrive size={13} aria-hidden="true" />
                          <span>Disponível</span>
                        </span>
                      ) : (
                        <span className="badge badge--rose">
                          <XCircle size={13} aria-hidden="true" />
                          <span>Ausente</span>
                        </span>
                      )}
                    </td>
                    <td className="mono text-secondary">{formatDateTimePtBr(snap.created_at)}</td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-danger btn-sm"
                        onClick={() => setPendingRestore({ kind: 'snapshot', snapshot: snap })}
                        disabled={!snap.exists_on_disk || restoring}
                      >
                        <DatabaseBackup size={14} aria-hidden="true" />
                        <span>
                          Restaurar Snapshot
                          <span className="visually-hidden"> {snap.filename}</span>
                        </span>
                      </button>
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={8} className="text-secondary">
                    {loadingSnapshots
                      ? 'Consultando snapshots...'
                      : 'Nenhum snapshot local registrado ainda.'}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* ====================================================================
          MODAL <dialog> NATIVO DE INSPEÇÃO DE SUBMISSÃO
         ==================================================================== */}
      <dialog
        ref={detailDialogRef}
        className="inspection-dialog"
        aria-labelledby={detailTitleId}
        {...({ closedby: 'any' } as Record<string, unknown>)}
      >
        <div className="inspection-dialog__header">
          <div>
            <p className="page-eyebrow">Auditoria de Submissão · {inspectedId ?? '—'}</p>
            <h1 id={detailTitleId} className="dialog-title">
              {inspectedDetail
                ? inspectedDetail.exercise_title ?? inspectedDetail.exercise_id
                : 'Detalhes da Submissão'}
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
                Fechar<span className="visually-hidden"> inspeção da submissão</span>
              </span>
            </button>
          </form>
        </div>

        <div className="inspection-dialog__body">
          {loadingDetail ? (
            <div className="section-stack">
              <p className="text-secondary">Carregando código, logs e diagnóstico pedagógico...</p>
              <progress className="xp-progress" aria-label="Carregando detalhes da submissão" />
            </div>
          ) : detailError ? (
            <div className="status-banner status-banner--error" role="alert">
              <AlertCircle size={18} aria-hidden="true" />
              <div>
                <strong>Não foi possível carregar os detalhes da submissão</strong>
                <p className="text-secondary">{detailError}</p>
              </div>
            </div>
          ) : inspectedDetail ? (
            <>
              <div className="workspace-console__telemetry">
                <span
                  className={`badge ${
                    inspectedDetail.passed ? 'difficulty-badge--easy' : 'badge--rose'
                  }`}
                >
                  {inspectedDetail.passed ? (
                    <CheckCircle2 size={13} aria-hidden="true" />
                  ) : (
                    <XCircle size={13} aria-hidden="true" />
                  )}
                  <span>
                    {inspectedDetail.passed ? 'Aprovado' : inspectedDetail.error_type || 'Falhou'} ·{' '}
                    {Math.round(inspectedDetail.score * 100)}%
                  </span>
                </span>
                <span className="badge mono">
                  Públicos {inspectedDetail.public_passed}/{inspectedDetail.public_total} · Ocultos{' '}
                  {inspectedDetail.hidden_passed}/{inspectedDetail.hidden_total}
                </span>
                <span className="badge mono">
                  {inspectedDetail.execution_time_ms.toFixed(0)} ms ·{' '}
                  {inspectedDetail.sandbox_engine}
                </span>
                <span className="badge badge--amber mono">+{inspectedDetail.xp_awarded} XP</span>
                <span className="badge mono">
                  {formatDateTimePtBr(inspectedDetail.created_at)}
                </span>
              </div>

              {/* Código Submetido */}
              <div className="code-example-card">
                <div className="code-example-card__header">
                  <span className="code-example-card__title">Código Submetido</span>
                  <CopyCodeButton
                    text={inspectedDetail.code}
                    ariaLabel="Copiar código submetido"
                  />
                </div>
                <pre className="code-example-card__pre" tabIndex={0}>
                  <code>{inspectedDetail.code}</code>
                </pre>
              </div>

              {/* Streams stdout & stderr */}
              <div className="terminal-streams">
                <div className="terminal-stream">
                  <div className="terminal-stream__label">stdout</div>
                  <pre className="terminal-stream__pre" tabIndex={0}>
                    <code>{inspectedDetail.stdout || '(sem saída padrão)'}</code>
                  </pre>
                </div>
                {inspectedDetail.stderr ? (
                  <div className="terminal-stream terminal-stream--stderr">
                    <div className="terminal-stream__label">stderr</div>
                    <pre className="terminal-stream__pre" tabIndex={0}>
                      <code>{inspectedDetail.stderr}</code>
                    </pre>
                  </div>
                ) : null}
              </div>

              {/* Testes e Feedback Pedagógico */}
              <PedagogicalFeedback
                passed={inspectedDetail.passed}
                score={inspectedDetail.score}
                errorType={inspectedDetail.error_type}
                timedOut={inspectedDetail.timed_out}
                publicPassed={inspectedDetail.public_passed}
                publicTotal={inspectedDetail.public_total}
                hiddenPassed={inspectedDetail.hidden_passed}
                hiddenTotal={inspectedDetail.hidden_total}
                testResults={inspectedDetail.test_results}
                feedback={inspectedDetail.feedback}
                isDryRun={false}
              />
            </>
          ) : null}
        </div>

        <div className="inspection-dialog__footer">
          {inspectedDetail ? (
            <Link
              to={`/exercises/${encodeURIComponent(inspectedDetail.exercise_id)}`}
              className="btn btn-primary btn-sm"
              onClick={() => detailDialogRef.current?.close()}
            >
              <span>Abrir no Workspace</span>
            </Link>
          ) : null}
          <form method="dialog">
            <button type="submit" value="close" className="btn btn-secondary btn-sm">
              Fechar
            </button>
          </form>
        </div>
      </dialog>

      {/* ====================================================================
          CONFIRMAÇÃO NATIVA PARA RESTAURAÇÃO DE SNAPSHOT OU UPLOAD
         ==================================================================== */}
      <ConfirmDialog
        open={pendingRestore !== null}
        title={
          pendingRestore?.kind === 'upload'
            ? 'Confirmar restauração por arquivo enviado'
            : 'Confirmar restauração de snapshot'
        }
        description={
          pendingRestore?.kind === 'upload'
            ? `O banco atual será substituído pelo arquivo "${pendingRestore.file.name}" (${
                pendingRestore.mode === 'json'
                  ? 'validação SHA-256 JSON'
                  : 'validação SQLite integrity_check'
              }). Um snapshot automático de segurança será criado antes da operação. Deseja prosseguir?`
            : pendingRestore?.kind === 'snapshot'
              ? `Um snapshot automático de segurança será criado antes de restaurar "${pendingRestore.snapshot.filename}". Deseja prosseguir?`
              : undefined
        }
        confirmLabel={
          pendingRestore?.kind === 'upload' ? 'Restaurar arquivo' : 'Restaurar snapshot'
        }
        cancelLabel="Cancelar"
        variant="danger"
        onConfirm={() => void handleConfirmRestore()}
        onCancel={() => setPendingRestore(null)}
      />
    </>
  );
}
