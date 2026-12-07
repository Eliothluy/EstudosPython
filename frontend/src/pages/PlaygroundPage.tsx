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
import {
  AlertCircle,
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  Clock,
  Cpu,
  FileCode2,
  FilePlus2,
  FileText,
  FlaskConical,
  Play,
  RefreshCw,
  Terminal,
  Trash2,
  Upload,
  XCircle,
} from 'lucide-react';
import { ApiError, getPlaygroundTemplates, runPlayground } from '../api/client';
import type {
  PlaygroundFileItem,
  PlaygroundRunResponse,
  PlaygroundTemplateView,
} from '../api/types';
import { CodeEditor } from '../components/CodeEditor';
import { CopyCodeButton } from '../components/CopyCodeButton';
import { DynamicResearchChart } from '../components/ResearchCharts';
import { useToast } from '../components/ToastHost';
import { formatBytesPtBr } from '../utils/formatters';
import { useDocumentTitle } from '../utils/useDocumentTitle';

const MAX_TRACE_FILES = 5;
const MAX_FILE_BYTES = 2 * 1024 * 1024;
const MAX_TOTAL_BYTES = 5 * 1024 * 1024;
const VALID_FILENAME_RE = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/;

const utf8Encoder = new TextEncoder();

function byteLengthOf(text: string): number {
  return utf8Encoder.encode(text).length;
}

function sanitizeTraceFilename(rawName: string): string {
  const base = rawName.split(/[\\/]/).pop() ?? rawName;
  return base.trim().replace(/\s+/g, '_').slice(0, 64);
}

export function PlaygroundPage() {
  useDocumentTitle('Laboratório NS-3 / PyTorch');
  const { showToast } = useToast();
  const baseId = useId();

  const [templates, setTemplates] = useState<PlaygroundTemplateView[]>([]);
  const [selectedTemplateId, setSelectedTemplateId] = useState<string | null>(null);
  const [loadingTemplates, setLoadingTemplates] = useState(true);
  const [templatesError, setTemplatesError] = useState<string | null>(null);

  const [code, setCode] = useState('');
  const [files, setFiles] = useState<PlaygroundFileItem[]>([]);
  const [timeoutSeconds, setTimeoutSeconds] = useState(10);
  const [memoryLimitMb, setMemoryLimitMb] = useState(384);

  const [fileError, setFileError] = useState<string | null>(null);
  const [showCustomFileForm, setShowCustomFileForm] = useState(false);
  const [customFileName, setCustomFileName] = useState('custom_trace.csv');
  const [customFileContent, setCustomFileContent] = useState('');
  const [editingFileName, setEditingFileName] = useState<string | null>(null);

  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const [result, setResult] = useState<PlaygroundRunResponse | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const hasInitializedRef = useRef(false);

  const applyTemplate = useCallback(
    (tpl: PlaygroundTemplateView, notify = true) => {
      setSelectedTemplateId(tpl.id);
      setCode(tpl.code);
      setFiles(tpl.sample_files.map((f) => ({ ...f })));
      setTimeoutSeconds(tpl.timeout_seconds);
      setMemoryLimitMb(tpl.memory_limit_mb);
      setFileError(null);
      setRunError(null);
      setEditingFileName(null);
      if (notify) {
        showToast({
          title: 'Template carregado',
          description: `${tpl.title} (${tpl.sample_files.length} arquivo(s) de trace anexado(s)).`,
          variant: 'info',
        });
      }
    },
    [showToast],
  );

  const loadTemplates = useCallback(
    async (signal?: AbortSignal) => {
      setLoadingTemplates(true);
      setTemplatesError(null);
      try {
        const res = await getPlaygroundTemplates(signal);
        if (signal?.aborted) return;
        setTemplates(res.templates);
        if (!hasInitializedRef.current && res.templates.length > 0) {
          hasInitializedRef.current = true;
          applyTemplate(res.templates[0]!, false);
        }
      } catch (error) {
        if (signal?.aborted) return;
        setTemplates([]);
        setTemplatesError(
          error instanceof ApiError
            ? error.detail
            : 'Não foi possível carregar os templates do playground.',
        );
      } finally {
        if (!signal?.aborted) {
          setLoadingTemplates(false);
        }
      }
    },
    [applyTemplate],
  );

  useEffect(() => {
    const controller = new AbortController();
    void loadTemplates(controller.signal);
    return () => controller.abort();
  }, [loadTemplates]);

  const totalBytes = useMemo(
    () => files.reduce((sum, f) => sum + byteLengthOf(f.content), 0),
    [files],
  );

  const handleUploadTraceFiles = async (event: ChangeEvent<HTMLInputElement>) => {
    const pickedList = event.target.files ? Array.from(event.target.files) : [];
    event.target.value = '';
    if (pickedList.length === 0) return;

    setFileError(null);
    const nextFiles = [...files];
    let runningBytes = totalBytes;

    for (const file of pickedList) {
      const safeName = sanitizeTraceFilename(file.name);
      if (!VALID_FILENAME_RE.test(safeName)) {
        setFileError(
          `Nome de arquivo inválido (${file.name}). Use apenas letras, números, '.', '_' ou '-' (máx. 64 caracteres).`,
        );
        return;
      }

      if (file.size > MAX_FILE_BYTES) {
        setFileError(
          `O arquivo "${safeName}" excede o limite de 2 MiB (${formatBytesPtBr(file.size)}).`,
        );
        return;
      }

      let textContent: string;
      try {
        textContent = await file.text();
      } catch {
        setFileError(`Falha ao ler conteúdo UTF-8 de "${safeName}".`);
        return;
      }

      const contentBytes = byteLengthOf(textContent);
      if (contentBytes > MAX_FILE_BYTES) {
        setFileError(
          `O conteúdo UTF-8 de "${safeName}" excede 2 MiB (${formatBytesPtBr(contentBytes)}).`,
        );
        return;
      }

      const existingIdx = nextFiles.findIndex((item) => item.name === safeName);
      if (existingIdx >= 0) {
        const prevBytes = byteLengthOf(nextFiles[existingIdx]!.content);
        if (runningBytes - prevBytes + contentBytes > MAX_TOTAL_BYTES) {
          setFileError('Limite total de 5 MiB por execução excedido.');
          return;
        }
        runningBytes = runningBytes - prevBytes + contentBytes;
        nextFiles[existingIdx] = { name: safeName, content: textContent };
      } else {
        if (nextFiles.length >= MAX_TRACE_FILES) {
          setFileError(`Limite máximo de ${MAX_TRACE_FILES} arquivos por execução atingido.`);
          return;
        }
        if (runningBytes + contentBytes > MAX_TOTAL_BYTES) {
          setFileError('Limite total de 5 MiB por execução excedido.');
          return;
        }
        runningBytes += contentBytes;
        nextFiles.push({ name: safeName, content: textContent });
      }
    }

    setFiles(nextFiles);
    showToast({
      title: 'Trace(s) anexado(s)',
      description: `${nextFiles.length} arquivo(s) pronto(s) para montagem em /workspace/traces/.`,
      variant: 'success',
    });
  };

  const handleAddCustomFile = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFileError(null);
    const safeName = sanitizeTraceFilename(customFileName);
    if (!VALID_FILENAME_RE.test(safeName)) {
      setFileError(
        'Nome de arquivo inválido. Use letras, dígitos, ".", "_" ou "-" começando por letra/dígito.',
      );
      return;
    }

    const contentBytes = byteLengthOf(customFileContent);
    if (contentBytes > MAX_FILE_BYTES) {
      setFileError('O arquivo customizado excede o limite de 2 MiB.');
      return;
    }

    const existingIdx = files.findIndex((f) => f.name === safeName);
    if (existingIdx < 0 && files.length >= MAX_TRACE_FILES) {
      setFileError(`Máximo de ${MAX_TRACE_FILES} arquivos por execução.`);
      return;
    }

    const prevBytes = existingIdx >= 0 ? byteLengthOf(files[existingIdx]!.content) : 0;
    if (totalBytes - prevBytes + contentBytes > MAX_TOTAL_BYTES) {
      setFileError('Soma total dos arquivos excede 5 MiB.');
      return;
    }

    setFiles((prev) => {
      if (existingIdx >= 0) {
        return prev.map((f, idx) =>
          idx === existingIdx ? { name: safeName, content: customFileContent } : f,
        );
      }
      return [...prev, { name: safeName, content: customFileContent }];
    });
    setShowCustomFileForm(false);
    setCustomFileName('custom_trace.csv');
    setCustomFileContent('');
    setEditingFileName(safeName);
  };

  const handleUpdateFileContent = (name: string, nextContent: string) => {
    const contentBytes = byteLengthOf(nextContent);
    if (contentBytes > MAX_FILE_BYTES) {
      setFileError(`"${name}" excede o limite de 2 MiB.`);
      return;
    }
    const current = files.find((f) => f.name === name);
    const prevBytes = current ? byteLengthOf(current.content) : 0;
    if (totalBytes - prevBytes + contentBytes > MAX_TOTAL_BYTES) {
      setFileError('Soma total dos arquivos excede 5 MiB.');
      return;
    }
    setFileError(null);
    setFiles((prev) =>
      prev.map((f) => (f.name === name ? { ...f, content: nextContent } : f)),
    );
  };

  const handleRemoveFile = (name: string) => {
    setFiles((prev) => prev.filter((f) => f.name !== name));
    if (editingFileName === name) {
      setEditingFileName(null);
    }
    setFileError(null);
  };

  const handleRun = useCallback(async () => {
    if (running) return;
    if (!code.trim()) {
      showToast({
        title: 'Script vazio',
        description: 'Escreva código Python ou carregue um template antes de executar.',
        variant: 'warning',
      });
      return;
    }

    const clampedTimeout = Math.max(1, Math.min(15, Math.round(timeoutSeconds)));
    const clampedMemory = Math.max(128, Math.min(768, Math.round(memoryLimitMb)));

    setRunning(true);
    setRunError(null);
    try {
      const response = await runPlayground({
        code,
        timeout_seconds: clampedTimeout,
        memory_limit_mb: clampedMemory,
        files,
      });
      setResult(response);
      showToast({
        title: response.ok
          ? 'Execução concluída no sandbox'
          : response.timed_out
            ? 'Tempo limite excedido (Timeout)'
            : `Execução encerrada com ${response.error_type ?? 'erro'}`,
        description: `${response.execution_time_ms.toFixed(0)} ms · ${response.sandbox_engine} · ${response.charts.length} gráfico(s)`,
        variant: response.ok ? 'success' : 'warning',
      });
    } catch (error) {
      const detail =
        error instanceof ApiError
          ? error.detail
          : 'Erro ao executar código no sandbox do playground.';
      setRunError(detail);
      showToast({
        title: 'Falha ao executar no Playground',
        description: detail,
        variant: 'error',
      });
    } finally {
      setRunning(false);
    }
  }, [code, files, memoryLimitMb, running, showToast, timeoutSeconds]);

  const uploadInputId = `${baseId}-trace-upload`;
  const uploadHintId = `${baseId}-trace-hint`;
  const timeoutInputId = `${baseId}-timeout`;
  const memoryInputId = `${baseId}-memory`;
  const customNameId = `${baseId}-custom-name`;
  const customContentId = `${baseId}-custom-content`;

  return (
    <>
      <header className="page-header">
        <div>
          <p className="page-eyebrow">Sandbox Científico Livre · Traces Read-Only &amp; Gráficos SVG</p>
          <h1>Laboratório Científico NS-3 / 5G-LENA &amp; PyTorch</h1>
          <p className="page-subtitle">
            Execute análises sobre traces 5G-LENA/NS-3, treinos PyTorch RL e trade-offs Open RAN
            em container isolado com montagem <code>/workspace/traces/</code> e renderização
            automática de gráficos ECDF, curvas e Pareto.
          </p>
        </div>

        <button
          type="button"
          className="btn btn-secondary btn-sm"
          onClick={() => void loadTemplates()}
          disabled={loadingTemplates}
        >
          <RefreshCw size={15} aria-hidden="true" />
          <span>{loadingTemplates ? 'Carregando...' : 'Recarregar Templates'}</span>
        </button>
      </header>

      {templatesError ? (
        <div className="status-banner status-banner--warning" role="status">
          <AlertCircle size={18} aria-hidden="true" />
          <div>
            <strong>Endpoint <code>/api/playground/templates</code> indisponível.</strong>
            <p className="text-secondary">{templatesError}</p>
          </div>
        </div>
      ) : null}

      {/* Templates Científicos */}
      <section className="card section-stack">
        <div className="section-heading-row" style={{ marginBlockEnd: 0 }}>
          <div>
            <h2 className="card-title">
              <FlaskConical size={18} aria-hidden="true" className="text-cyan" />
              <span>Templates Científicos Prontos</span>
            </h2>
            <p className="text-secondary" style={{ fontSize: '0.88rem' }}>
              Selecione um experimento base para preencher o editor e anexar automaticamente os
              traces de exemplo.
            </p>
          </div>
          <span className="badge mono">{templates.length} template(s)</span>
        </div>

        {templates.length > 0 ? (
          <div className="playground-templates-grid">
            {templates.map((tpl) => {
              const active = tpl.id === selectedTemplateId;
              return (
                <article
                  key={tpl.id}
                  className={`template-card${active ? ' template-card--active' : ''}`}
                >
                  <div className="section-stack" style={{ gap: 'var(--space-2)' }}>
                    <div className="template-card__top">
                      <span className="badge badge--cyan mono" style={{ fontSize: '0.72rem' }}>
                        {tpl.category}
                      </span>
                      {active ? (
                        <span className="badge difficulty-badge--easy">Selecionado</span>
                      ) : null}
                    </div>
                    <h3 className="template-card__title">{tpl.title}</h3>
                    <p className="text-secondary" style={{ fontSize: '0.84rem' }}>
                      {tpl.description}
                    </p>
                  </div>

                  <div className="template-card__footer">
                    <span className="mono text-muted" style={{ fontSize: '0.75rem' }}>
                      {tpl.sample_files.length} trace(s) · {tpl.timeout_seconds}s ·{' '}
                      {tpl.memory_limit_mb} MB
                    </span>
                    <button
                      type="button"
                      className={`btn btn-sm ${active ? 'btn-secondary' : 'btn-primary'}`}
                      onClick={() => applyTemplate(tpl, true)}
                    >
                      <span>{active ? 'Restaurar Template' : 'Carregar Template'}</span>
                    </button>
                  </div>
                </article>
              );
            })}
          </div>
        ) : loadingTemplates ? (
          <p className="text-secondary">Carregando catálogo de templates científicos...</p>
        ) : null}
      </section>

      {/* Split Principal: Arquivos + Parâmetros à esquerda | Editor + Saída à direita */}
      <div className="playground-split">
        {/* Coluna Esquerda: Gerenciador de Traces & Recursos */}
        <aside className="section-stack" aria-label="Gerenciador de arquivos de trace e parâmetros">
          <section className="card section-stack">
            <div className="section-heading-row" style={{ marginBlockEnd: 0 }}>
              <h2 className="card-title">
                <FileText size={17} aria-hidden="true" className="text-emerald" />
                <span>Arquivos de Trace</span>
              </h2>
              <span className="badge mono">
                {files.length}/{MAX_TRACE_FILES} · {formatBytesPtBr(totalBytes)}/5 MB
              </span>
            </div>

            <p className="text-secondary" style={{ fontSize: '0.84rem' }}>
              Montados somente leitura em <code>/workspace/traces/&lt;nome&gt;</code> dentro do
              sandbox.
            </p>

            <div className="form-field">
              <label htmlFor={uploadInputId} className="form-label">
                Anexar arquivos locais
              </label>
              <span id={uploadHintId} className="form-hint">
                Máx. {MAX_TRACE_FILES} arquivos (≤ 2 MiB cada, ≤ 5 MiB total). Aceita{' '}
                <code>.txt</code>, <code>.csv</code>, <code>.tsv</code>, <code>.json</code>,{' '}
                <code>.jsonl</code>, <code>.log</code>.
              </span>
              <input
                ref={fileInputRef}
                id={uploadInputId}
                type="file"
                multiple
                accept=".txt,.csv,.tsv,.json,.jsonl,.log"
                className="form-file-input"
                aria-describedby={uploadHintId}
                onChange={(e) => void handleUploadTraceFiles(e)}
              />
            </div>

            <div>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                aria-expanded={showCustomFileForm}
                onClick={() => setShowCustomFileForm((v) => !v)}
              >
                <FilePlus2 size={14} aria-hidden="true" />
                <span>
                  {showCustomFileForm ? 'Cancelar novo arquivo' : 'Novo arquivo customizado'}
                </span>
              </button>
            </div>

            {showCustomFileForm ? (
              <form className="profile-edit-panel" onSubmit={handleAddCustomFile}>
                <div className="form-field">
                  <label htmlFor={customNameId} className="form-label">
                    Nome do arquivo
                  </label>
                  <input
                    id={customNameId}
                    type="text"
                    className="form-input"
                    value={customFileName}
                    onChange={(e) => setCustomFileName(e.target.value)}
                    required
                    maxLength={64}
                    autoCorrect="off"
                    autoCapitalize="none"
                    spellCheck={false}
                  />
                </div>
                <div className="form-field">
                  <label htmlFor={customContentId} className="form-label">
                    Conteúdo UTF-8 (opcional)
                  </label>
                  <textarea
                    id={customContentId}
                    className="form-input form-textarea mono"
                    rows={4}
                    value={customFileContent}
                    onChange={(e) => setCustomFileContent(e.target.value)}
                    placeholder="Cole linhas CSV/trace aqui..."
                  />
                </div>
                <div className="form-actions-row">
                  <button type="submit" className="btn btn-primary btn-sm">
                    <Upload size={14} aria-hidden="true" />
                    <span>Anexar Trace</span>
                  </button>
                </div>
              </form>
            ) : null}

            {fileError ? (
              <div className="status-banner status-banner--error" role="alert">
                <AlertTriangle size={16} aria-hidden="true" />
                <span>{fileError}</span>
              </div>
            ) : null}

            {files.length > 0 ? (
              <ul className="trace-files-list">
                {files.map((file) => {
                  const bytes = byteLengthOf(file.content);
                  const isEditing = editingFileName === file.name;
                  const mountPath = `/workspace/traces/${file.name}`;
                  return (
                    <li key={file.name} className="trace-file-item">
                      <div className="trace-file-item__top">
                        <div style={{ minInlineSize: 0 }}>
                          <strong className="mono">{file.name}</strong>
                          <div className="mono text-muted" style={{ fontSize: '0.74rem' }}>
                            {bytes.toLocaleString('pt-BR')} B ({formatBytesPtBr(bytes)})
                          </div>
                        </div>
                        <div className="form-actions-row" style={{ gap: 'var(--space-2)' }}>
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            aria-expanded={isEditing}
                            onClick={() =>
                              setEditingFileName(isEditing ? null : file.name)
                            }
                          >
                            <span>{isEditing ? 'Fechar edição' : 'Editar'}</span>
                          </button>
                          <button
                            type="button"
                            className="btn btn-danger btn-sm"
                            onClick={() => handleRemoveFile(file.name)}
                            aria-label={`Remover arquivo ${file.name}`}
                          >
                            <Trash2 size={14} aria-hidden="true" />
                          </button>
                        </div>
                      </div>

                      <div className="trace-file-item__path">
                        <code className="mono">{mountPath}</code>
                        <CopyCodeButton
                          text={mountPath}
                          label="Copiar caminho"
                          ariaLabel={`Copiar caminho ${mountPath}`}
                        />
                      </div>

                      {isEditing ? (
                        <div className="form-field">
                          <label
                            htmlFor={`${baseId}-edit-${file.name}`}
                            className="visually-hidden"
                          >
                            Conteúdo de {file.name}
                          </label>
                          <textarea
                            id={`${baseId}-edit-${file.name}`}
                            className="form-input form-textarea mono"
                            rows={6}
                            value={file.content}
                            onChange={(e) => handleUpdateFileContent(file.name, e.target.value)}
                          />
                        </div>
                      ) : null}
                    </li>
                  );
                })}
              </ul>
            ) : (
              <p className="text-secondary" style={{ fontSize: '0.84rem' }}>
                Nenhum arquivo anexado. Seu script ainda executa normalmente sem traces externos.
              </p>
            )}
          </section>

          {/* Parâmetros de Execução */}
          <section className="card section-stack">
            <h2 className="card-title">
              <Cpu size={17} aria-hidden="true" className="text-cyan" />
              <span>Limites do Sandbox</span>
            </h2>
            <div className="form-grid">
              <div className="form-field">
                <label htmlFor={timeoutInputId} className="form-label">
                  Timeout (1–15 s)
                </label>
                <input
                  id={timeoutInputId}
                  type="number"
                  min={1}
                  max={15}
                  className="form-input mono"
                  value={timeoutSeconds}
                  onChange={(e) =>
                    setTimeoutSeconds(Number(e.target.value) || 1)
                  }
                />
              </div>

              <div className="form-field">
                <label htmlFor={memoryInputId} className="form-label">
                  Memória (128–768 MB)
                </label>
                <input
                  id={memoryInputId}
                  type="number"
                  min={128}
                  max={768}
                  step={64}
                  className="form-input mono"
                  value={memoryLimitMb}
                  onChange={(e) =>
                    setMemoryLimitMb(Number(e.target.value) || 128)
                  }
                />
              </div>
            </div>
          </section>
        </aside>

        {/* Coluna Direita: Editor + Saída + Gráficos Científicos */}
        <section className="section-stack" aria-label="Editor Python e resultados do laboratório">
          <div className="card workspace-editor-card">
            <div className="editor-toolbar">
              <div className="editor-toolbar__info">
                <span className="badge mono">
                  <FileCode2 size={14} aria-hidden="true" />
                  <span>experiment.py</span>
                </span>
                <span className="editor-shortcut-hint text-muted">
                  <kbd>Ctrl</kbd>+<kbd>Enter</kbd> executar
                </span>
              </div>

              <div className="editor-toolbar__actions">
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => void handleRun()}
                  disabled={running}
                >
                  <Play size={14} aria-hidden="true" />
                  <span>{running ? 'Executando no Sandbox...' : 'Executar no Sandbox'}</span>
                </button>
              </div>
            </div>

            <CodeEditor
              value={code}
              onChange={setCode}
              onRunShortcut={() => void handleRun()}
              headerLabel="experiment.py · Sandbox Científico Isolado"
              ariaLabel="Editor Python do Laboratório Científico"
              minHeight="24rem"
            />
          </div>

          {runError ? (
            <div className="status-banner status-banner--error" role="alert">
              <AlertCircle size={18} aria-hidden="true" />
              <div>
                <strong>Erro ao executar no Playground</strong>
                <p className="text-secondary">{runError}</p>
              </div>
            </div>
          ) : null}

          {result ? (
            <>
              <div className="card workspace-console-card" aria-live="polite">
                <div className="card-header" style={{ marginBlockEnd: 0 }}>
                  <h2 className="card-title">
                    <Terminal size={17} aria-hidden="true" />
                    <span>Resultado da Execução</span>
                  </h2>

                  <div className="workspace-console__telemetry">
                    <span
                      className={`badge ${
                        result.ok ? 'difficulty-badge--easy' : 'badge--rose'
                      }`}
                    >
                      {result.ok ? (
                        <CheckCircle2 size={13} aria-hidden="true" />
                      ) : (
                        <XCircle size={13} aria-hidden="true" />
                      )}
                      <span>
                        {result.ok
                          ? 'Sucesso'
                          : result.timed_out
                            ? 'Timeout'
                            : result.error_type || 'Erro'}
                      </span>
                    </span>
                    <span className="badge mono">
                      <Clock size={13} aria-hidden="true" />
                      <span>{result.execution_time_ms.toFixed(0)} ms</span>
                    </span>
                    <span className="badge mono">
                      <Cpu size={13} aria-hidden="true" />
                      <span>{result.sandbox_engine}</span>
                    </span>
                  </div>
                </div>

                {result.mounted_files.length > 0 ? (
                  <div className="concept-pills-row">
                    {result.mounted_files.map((fname) => (
                      <span key={fname} className="badge mono" style={{ fontSize: '0.74rem' }}>
                        /workspace/traces/{fname}
                      </span>
                    ))}
                  </div>
                ) : null}

                <div className="terminal-streams">
                  <div className="terminal-stream">
                    <p className="terminal-stream__label">stdout</p>
                    <pre className="terminal-stream__pre" tabIndex={0}>
                      <code>{result.stdout || '(sem saída padrão)'}</code>
                    </pre>
                  </div>

                  {result.stderr ? (
                    <div className="terminal-stream terminal-stream--stderr">
                      <p className="terminal-stream__label">stderr</p>
                      <pre className="terminal-stream__pre" tabIndex={0}>
                        <code>{result.stderr}</code>
                      </pre>
                    </div>
                  ) : null}
                </div>
              </div>

              <section className="section-stack">
                <div className="section-heading-row" style={{ marginBlockEnd: 0 }}>
                  <h2 className="card-title">
                    <BarChart3 size={18} aria-hidden="true" className="text-cyan" />
                    <span>Visualizações Científicas ({result.charts.length})</span>
                  </h2>
                </div>

                {result.charts.length > 0 ? (
                  <div className="section-stack">
                    {result.charts.map((chart, idx) => (
                      <DynamicResearchChart
                        key={`${chart.id}-${idx}`}
                        chart={chart}
                      />
                    ))}
                  </div>
                ) : (
                  <div className="card">
                    <p className="text-secondary">
                      Nenhum bloco de gráfico (<code>__PRA_CHART_JSON__</code>) emitido nesta
                      execução. Experimente um dos templates acima para gerar ECDFs, curvas de
                      treino ou fronteiras de Pareto.
                    </p>
                  </div>
                )}
              </section>
            </>
          ) : (
            <section className="card">
              <h2 className="card-title">
                <Terminal size={17} aria-hidden="true" />
                <span>Console &amp; Visualizações Científicas</span>
              </h2>
              <p className="text-secondary" style={{ marginBlockStart: 'var(--space-2)' }}>
                Pressione <strong>Executar no Sandbox</strong> (<code>Ctrl+Enter</code>) para
                rodar o script Python com NumPy, SciPy, Pandas, Scikit-Learn e PyTorch e renderizar
                automaticamente tabelas e gráficos SVG interativos.
              </p>
            </section>
          )}
        </section>
      </div>
    </>
  );
}
