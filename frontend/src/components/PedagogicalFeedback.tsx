import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  BookMarked,
  BookOpen,
  Bot,
  CheckCircle2,
  Clock,
  Compass,
  HelpCircle,
  KeyRound,
  Lightbulb,
  Lock,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  XCircle,
} from 'lucide-react';
import type {
  PedagogicalConceptCard,
  PedagogicalFeedbackData,
  PedagogicalHiddenSummary,
  PedagogicalHintRecommendation,
  PedagogicalSolutionNotice,
  ReinforcementExerciseItem,
  TestCaseResult,
  TutorResponse,
} from '../api/types';
import { MarkdownView } from './MarkdownView';

export interface PedagogicalFeedbackProps {
  passed: boolean;
  score: number;
  errorType: string | null;
  timedOut?: boolean;
  publicPassed: number;
  publicTotal: number;
  hiddenPassed?: number;
  hiddenTotal?: number;
  testResults: TestCaseResult[];
  feedback?: PedagogicalFeedbackData | Record<string, unknown> | null;
  failedAttemptsCount?: number;
  solutionAvailable?: boolean;
  hintsUnlocked?: number;
  totalHints?: number;
  isDryRun?: boolean;
  onUnlockNextHint?: () => void;
  unlockingHint?: boolean;
  onOpenSolutionTab?: () => void;
}

interface NormalizedConcept {
  key: string;
  name: string;
  domain: string | null;
  description: string | null;
  formula: string | null;
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
}

function pickString(...candidates: unknown[]): string | null {
  for (const item of candidates) {
    if (typeof item === 'string' && item.trim().length > 0) {
      return item.trim();
    }
  }
  return null;
}

function pickStringList(...candidates: unknown[]): string[] {
  for (const item of candidates) {
    if (Array.isArray(item)) {
      const clean = item
        .filter((entry): entry is string => typeof entry === 'string' && entry.trim().length > 0)
        .map((entry) => entry.trim());
      if (clean.length > 0) return clean;
    }
    if (typeof item === 'string' && item.trim().length > 0) {
      return [item.trim()];
    }
  }
  return [];
}

function normalizeKatexMarkdown(rawFormula: string): string {
  const trimmed = rawFormula.trim();
  if (!trimmed) return '';
  if (trimmed.includes('$')) {
    return trimmed;
  }
  return `$$\n${trimmed}\n$$`;
}

function sanitizeHiddenError(rawError: string | null | undefined): string {
  if (!rawError || !rawError.trim()) {
    return 'Falha na verificação do caso de teste oculto.';
  }
  const text = rawError.trim();
  if (/\bassert\b/i.test(text) || /<test:hid/i.test(text)) {
    return 'Falha na verificação do caso de teste oculto (assertiva protegida).';
  }
  return text;
}

function normalizeConcepts(raw: unknown): NormalizedConcept[] {
  if (!Array.isArray(raw)) return [];
  const items: NormalizedConcept[] = [];
  raw.forEach((entry, index) => {
    if (typeof entry === 'string' && entry.trim()) {
      items.push({
        key: `${entry.trim()}-${index}`,
        name: entry.trim(),
        domain: null,
        description: null,
        formula: null,
      });
      return;
    }
    const obj = asRecord(entry) as PedagogicalConceptCard | null;
    if (!obj) return;
    const name =
      pickString(obj.name, obj.title, obj.concept, obj.id) ?? `Conceito ${index + 1}`;
    const key = pickString(obj.id, obj.concept, name) ?? `concept-${index}`;
    items.push({
      key: `${key}-${index}`,
      name,
      domain: pickString(obj.domain),
      description: pickString(obj.description, obj.explanation, obj.summary),
      formula: pickString(obj.katex_formula, obj.formula),
    });
  });
  return items;
}

function ConceptCardsGrid({ concepts }: { concepts: NormalizedConcept[] }) {
  if (concepts.length === 0) return null;
  return (
    <div className="pedagogical-section">
      <h4 className="pedagogical-section__title">
        <BookMarked size={15} aria-hidden="true" />
        <span>Conceitos Relacionados &amp; Formulação</span>
      </h4>
      <div className="concept-cards-grid">
        {concepts.map((concept) => (
          <article key={concept.key} className="concept-card">
            <div className="concept-card__header">
              <strong className="concept-card__name">{concept.name}</strong>
              {concept.domain ? (
                <span className="badge mono">{concept.domain}</span>
              ) : null}
            </div>
            {concept.description ? (
              <p className="text-secondary concept-card__desc">{concept.description}</p>
            ) : null}
            {concept.formula ? (
              <div className="concept-card__formula">
                <MarkdownView content={normalizeKatexMarkdown(concept.formula)} />
              </div>
            ) : null}
          </article>
        ))}
      </div>
    </div>
  );
}

function defaultErrorExplanation(errorType: string | null, timedOut?: boolean): string {
  if (timedOut || errorType === 'TimeoutError') {
    return 'A execução excedeu o tempo limite do sandbox. Verifique laços sem condição de parada, complexidade assintótica excessiva ou recursões profundas.';
  }
  switch (errorType) {
    case 'SyntaxError':
    case 'IndentationError':
      return 'O código possui erro de sintaxe ou indentação e não pôde ser compilado pelo interpretador Python 3.12.';
    case 'NameError':
      return 'Um identificador, função ou variável foi referenciado antes de ser definido ou importado no escopo.';
    case 'TypeError':
      return 'Uma operação ou chamada de função recebeu tipos incompatíveis com a assinatura esperada.';
    case 'ValueError':
      return 'O tipo do argumento está correto, mas o valor fornecido viola o domínio esperado pela função ou algoritmo.';
    case 'ZeroDivisionError':
      return 'Ocorreu divisão por zero. Proteja denominadores nulos ou intervalos degenerados (ex.: max == min ou vetor vazio).';
    case 'IndexError':
    case 'KeyError':
      return 'Acesso fora dos limites da coleção ou chave inexistente. Valide comprimentos mínimos e entradas vazias.';
    case 'AssertionError':
      return 'O código executou sem exceções, mas o valor retornado divergiu do esperado nos casos de verificação.';
    default:
      return 'Revise a especificação, os casos de borda e os requisitos matemáticos descritos no enunciado.';
  }
}

export function PedagogicalFeedback({
  passed,
  score,
  errorType,
  timedOut = false,
  publicPassed,
  publicTotal,
  hiddenPassed = 0,
  hiddenTotal = 0,
  testResults,
  feedback,
  failedAttemptsCount = 0,
  solutionAvailable = false,
  hintsUnlocked = 0,
  totalHints = 3,
  isDryRun = false,
  onUnlockNextHint,
  unlockingHint = false,
  onOpenSolutionTab,
}: PedagogicalFeedbackProps) {
  const fb = asRecord(feedback) as PedagogicalFeedbackData | null;

  const resolvedErrorType = pickString(fb?.error_type, errorType);
  const errorCategoryLabel = pickString(fb?.error_category_label);
  const holdAdvancement = Boolean(fb?.hold_advancement);
  const reinforcementExercises = Array.isArray(fb?.reinforcement_exercises)
    ? (fb.reinforcement_exercises as ReinforcementExerciseItem[])
    : [];
  const headline =
    pickString(fb?.headline, fb?.diagnosis, fb?.title, fb?.summary, fb?.message) ??
    (passed
      ? isDryRun
        ? 'Todos os testes públicos passaram!'
        : 'Solução aprovada em todos os testes públicos e ocultos!'
      : timedOut || resolvedErrorType === 'TimeoutError'
        ? 'Tempo limite excedido no sandbox'
        : resolvedErrorType
          ? `Diagnóstico: ${resolvedErrorType}`
          : 'Alguns casos de teste ainda não passaram');

  const explanation =
    pickString(
      fb?.error_explanation,
      fb?.explanation,
      fb?.error_detail,
      fb?.cause,
      fb?.pedagogical_note,
    ) ?? (passed ? null : defaultErrorExplanation(resolvedErrorType, timedOut));

  const nextSteps = pickStringList(fb?.next_steps, fb?.recommendations, fb?.action_items);

  const conceptCards = normalizeConcepts(
    fb?.related_concepts ?? fb?.concept_cards ?? fb?.concepts,
  );

  const publicTests = testResults.filter((item) => item.visibility !== 'hidden');
  const hiddenTests = testResults.filter((item) => item.visibility === 'hidden');
  const effectiveHiddenTotal = hiddenTotal > 0 ? hiddenTotal : hiddenTests.length;
  const effectiveHiddenPassed =
    hiddenTotal > 0 ? hiddenPassed : hiddenTests.filter((item) => item.passed).length;

  const rawHiddenSummary = fb?.hidden_tests_summary ?? fb?.hidden_summary;
  const hiddenSummaryObj = asRecord(rawHiddenSummary) as PedagogicalHiddenSummary | null;
  const hiddenSummaryText =
    typeof rawHiddenSummary === 'string'
      ? rawHiddenSummary.trim()
      : pickString(hiddenSummaryObj?.summary, hiddenSummaryObj?.message);
  const hiddenSummaryHints = pickStringList(hiddenSummaryObj?.hints);

  const rawHintRec = fb?.recommended_hint ?? fb?.next_hint ?? fb?.hint_recommendation;
  const hintRecObj = asRecord(rawHintRec) as PedagogicalHintRecommendation | null;
  const hintRecommendationText =
    typeof rawHintRec === 'string'
      ? rawHintRec.trim()
      : pickString(hintRecObj?.message, hintRecObj?.recommendation);

  const nextHintLevel = Math.min(totalHints, hintsUnlocked + 1);
  const canUnlockMoreHints = !isDryRun && !passed && hintsUnlocked < totalHints;

  const rawSolutionNotice = fb?.solution_unlock_notice ?? fb?.solution_notice;
  const solutionNoticeObj = asRecord(rawSolutionNotice) as PedagogicalSolutionNotice | null;
  const solutionNoticeText =
    typeof rawSolutionNotice === 'string'
      ? rawSolutionNotice.trim()
      : pickString(solutionNoticeObj?.message);

  const remainingFailures = Math.max(0, 3 - failedAttemptsCount);
  const effectiveSolutionAvailable =
    solutionAvailable ||
    Boolean(fb?.solution_available) ||
    Boolean(solutionNoticeObj?.available) ||
    Boolean(solutionNoticeObj?.unlocked) ||
    failedAttemptsCount >= 3 ||
    passed;

  const scorePct = Math.round(Math.max(0, Math.min(1, score)) * 100);
  const HeaderIcon = passed ? CheckCircle2 : timedOut ? Clock : AlertTriangle;

  return (
    <section
      className={`pedagogical-feedback ${
        passed ? 'pedagogical-feedback--passed' : 'pedagogical-feedback--failed'
      }`}
      aria-label="Orientador Pedagógico"
    >
      {/* 1. Diagnóstico Principal */}
      <div className="pedagogical-feedback__header">
        <div className="pedagogical-feedback__title-row">
          <span
            className={`pedagogical-feedback__icon ${
              passed
                ? 'pedagogical-feedback__icon--passed'
                : 'pedagogical-feedback__icon--failed'
            }`}
            aria-hidden="true"
          >
            <HeaderIcon size={20} />
          </span>
          <div>
            <p className="pedagogical-feedback__eyebrow">Orientador Pedagógico</p>
            <h3 className="pedagogical-feedback__heading">{headline}</h3>
          </div>
        </div>

        <div className="pedagogical-feedback__badges">
          <span
            className={`badge ${
              passed ? 'difficulty-badge--easy' : 'difficulty-badge--hard'
            }`}
          >
            {passed ? (
              <CheckCircle2 size={13} aria-hidden="true" />
            ) : (
              <XCircle size={13} aria-hidden="true" />
            )}
            <span>
              {passed ? 'Aprovado' : 'Em revisão'} · {scorePct}%
            </span>
          </span>
          {!passed && errorCategoryLabel ? (
            <span className="badge difficulty-badge--hard">{errorCategoryLabel}</span>
          ) : null}
          {!passed && resolvedErrorType ? (
            <span className="badge badge--rose mono">{resolvedErrorType}</span>
          ) : null}
        </div>
      </div>

      {/* 2. Explicação do Erro & Próximos Passos */}
      {explanation || nextSteps.length > 0 ? (
        <div className="pedagogical-section">
          <h4 className="pedagogical-section__title">
            <Sparkles size={15} aria-hidden="true" />
            <span>{passed ? 'Análise da Submissão' : 'Explicação Diagnóstica'}</span>
          </h4>
          {explanation ? <MarkdownView content={explanation} /> : null}
          {nextSteps.length > 0 ? (
            <ul className="pedagogical-steps">
              {nextSteps.map((step, idx) => (
                <li key={`${idx}-${step.slice(0, 20)}`}>{step}</li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}

      {/* 3. Conceitos Relacionados com KaTeX */}
      <ConceptCardsGrid concepts={conceptCards} />

      {/* 4. Testes Públicos + Resumo Seguro de Testes Ocultos */}
      <div className="pedagogical-section">
        <h4 className="pedagogical-section__title">
          <CheckCircle2 size={15} aria-hidden="true" />
          <span>
            Resultados dos Testes Públicos ({publicPassed}/{publicTotal})
          </span>
        </h4>

        {publicTests.length > 0 ? (
          <ul className="test-results-list">
            {publicTests.map((tc) => (
              <li
                key={tc.id}
                className={`test-result-item ${
                  tc.passed ? 'test-result-item--pass' : 'test-result-item--fail'
                }`}
              >
                <div className="test-result-item__top">
                  <span className="test-result-item__name">
                    {tc.passed ? (
                      <CheckCircle2 size={15} aria-hidden="true" className="text-emerald" />
                    ) : (
                      <XCircle size={15} aria-hidden="true" className="text-rose" />
                    )}
                    <span>{tc.name}</span>
                  </span>
                  <span
                    className={`badge ${
                      tc.passed ? 'difficulty-badge--easy' : 'badge--rose'
                    }`}
                  >
                    {tc.passed ? 'Passou' : 'Falhou'}
                  </span>
                </div>

                {!tc.passed && tc.error ? (
                  <pre className="test-result-item__error" tabIndex={0}>
                    <code>{tc.error}</code>
                  </pre>
                ) : null}

                {!tc.passed && tc.hint_on_fail ? (
                  <p className="test-result-item__hint">
                    <Lightbulb size={14} aria-hidden="true" />
                    <span>{tc.hint_on_fail}</span>
                  </p>
                ) : null}
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-secondary">Nenhum caso de teste público reportado nesta execução.</p>
        )}
      </div>

      {!isDryRun && (effectiveHiddenTotal > 0 || hiddenSummaryText) ? (
        <div className="pedagogical-section">
          <h4 className="pedagogical-section__title">
            {effectiveHiddenPassed === effectiveHiddenTotal ? (
              <ShieldCheck size={15} aria-hidden="true" />
            ) : (
              <ShieldAlert size={15} aria-hidden="true" />
            )}
            <span>
              Resumo Seguro de Testes Ocultos ({effectiveHiddenPassed}/{effectiveHiddenTotal})
            </span>
          </h4>

          <div
            className={`status-banner ${
              effectiveHiddenPassed === effectiveHiddenTotal
                ? 'status-banner--success'
                : 'status-banner--warning'
            }`}
          >
            {effectiveHiddenPassed === effectiveHiddenTotal ? (
              <ShieldCheck size={17} aria-hidden="true" />
            ) : (
              <Lock size={17} aria-hidden="true" />
            )}
            <div className="hidden-summary-body">
              <p>
                <strong>
                  {effectiveHiddenPassed} de {effectiveHiddenTotal} testes ocultos aprovados.
                </strong>{' '}
                {hiddenSummaryText ??
                  'Por integridade da avaliação, o código e as assertivas dos testes ocultos não são exibidos.'}
              </p>

              {hiddenSummaryHints.length > 0 ? (
                <ul className="pedagogical-steps">
                  {hiddenSummaryHints.map((hint, idx) => (
                    <li key={`${idx}-${hint.slice(0, 16)}`}>{hint}</li>
                  ))}
                </ul>
              ) : null}

              {hiddenTests.some((t) => !t.passed) ? (
                <ul className="hidden-failures-list">
                  {hiddenTests
                    .filter((t) => !t.passed)
                    .map((t, idx) => (
                      <li key={t.id || `hidden-${idx}`} className="hidden-failure-item">
                        <span>
                          <strong>{t.name || `Caso oculto ${idx + 1}`}:</strong>{' '}
                          {sanitizeHiddenError(t.error)}
                        </span>
                        {t.hint_on_fail ? (
                          <span className="test-result-item__hint">
                            <Lightbulb size={13} aria-hidden="true" />
                            <span>{t.hint_on_fail}</span>
                          </span>
                        ) : null}
                      </li>
                    ))}
                </ul>
              ) : null}
            </div>
          </div>
        </div>
      ) : null}

      {/* Reforço pedagógico sem avanço automático em caso de dificuldades recorrentes */}
      {!isDryRun && !passed && (holdAdvancement || reinforcementExercises.length > 0) ? (
        <div className="guidance-callout guidance-callout--solution">
          <div className="guidance-callout__header">
            <BookOpen size={16} aria-hidden="true" />
            <strong>Consolide este conceito antes de avançar</strong>
          </div>
          <p className="text-secondary">
            Identificamos tentativas falhas repetidas neste assunto. Revise o conceito e pratique os
            exercícios de reforço abaixo antes de seguir para o próximo tópico:
          </p>
          {reinforcementExercises.length > 0 ? (
            <ul className="pedagogical-steps">
              {reinforcementExercises.map((rx) => (
                <li key={rx.id}>
                  <Link to={`/exercises/${encodeURIComponent(rx.id)}`} className="text-cyan">
                    {rx.id} — {rx.title}
                  </Link>
                  {rx.reason ? <span className="text-muted"> · {rx.reason}</span> : null}
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}

      {/* 5 & 6. Recomendação de Próxima Dica e Aviso de Solução Protegida (3 falhas) */}
      {!isDryRun && !passed ? (
        <div className="pedagogical-guidance-grid">
          <div className="guidance-callout guidance-callout--hint">
            <div className="guidance-callout__header">
              <Lightbulb size={16} aria-hidden="true" />
              <strong>Próxima Dica Progressiva</strong>
            </div>
            <p className="text-secondary">
              {hintRecommendationText ??
                (canUnlockMoreHints
                  ? `Você desbloqueou ${hintsUnlocked} de ${totalHints} dicas. Desbloqueie a Dica ${nextHintLevel} para receber orientação incremental sem perder o desafio.`
                  : `Todas as ${totalHints} dicas progressivas já estão desbloqueadas na aba Dicas Progressivas.`)}
            </p>
            {canUnlockMoreHints && onUnlockNextHint ? (
              <div>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={onUnlockNextHint}
                  disabled={unlockingHint}
                >
                  <Lightbulb size={14} aria-hidden="true" />
                  <span>
                    {unlockingHint
                      ? 'Desbloqueando...'
                      : `Desbloquear Dica ${nextHintLevel}`}
                  </span>
                </button>
              </div>
            ) : null}
          </div>

          <div className="guidance-callout guidance-callout--solution">
            <div className="guidance-callout__header">
              {effectiveSolutionAvailable ? (
                <KeyRound size={16} aria-hidden="true" />
              ) : (
                <Lock size={16} aria-hidden="true" />
              )}
              <strong>Solução de Referência Protegida</strong>
            </div>
            <p className="text-secondary">
              {solutionNoticeText ??
                (effectiveSolutionAvailable
                  ? 'Limite de 3 tentativas falhas atingido: a solução comentada está desbloqueada na aba Solução Protegida.'
                  : `Tentativas falhas: ${failedAttemptsCount}/3. Faltam ${remainingFailures} tentativa(s) falha(s) (ou aprovação nos testes) para liberar a solução comentada.`)}
            </p>
            {effectiveSolutionAvailable && onOpenSolutionTab ? (
              <div>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={onOpenSolutionTab}
                >
                  <KeyRound size={14} aria-hidden="true" />
                  <span>Ver Solução Protegida</span>
                </button>
              </div>
            ) : null}
          </div>
        </div>
      ) : null}
    </section>
  );
}

export interface SocraticTutorPanelProps {
  question: string;
  onQuestionChange: (nextValue: string) => void;
  onConsult: () => void;
  loading: boolean;
  error: string | null;
  response: TutorResponse | null;
  hasExecutionContext: boolean;
  beginnerMode?: boolean;
}

function formatFallbackNotice(reason: string): string {
  if (reason === 'disabled') {
    return 'Ollama local desabilitado no servidor; orientação gerada pelo motor socrático determinístico offline.';
  }
  return `Fallback offline acionado (${reason}); resposta socrática estruturada gerada localmente sem depender de IA externa.`;
}

export function SocraticTutorPanel({
  question,
  onQuestionChange,
  onConsult,
  loading,
  error,
  response,
  hasExecutionContext,
  beginnerMode = false,
}: SocraticTutorPanelProps) {
  const relatedConcepts = response ? normalizeConcepts(response.related_concepts) : [];
  const isOllama = response?.source === 'ollama';

  return (
    <section className="card socratic-tutor-card">
      <div className="card-header" style={{ marginBlockEnd: 0 }}>
        <div>
          <p className="pedagogical-feedback__eyebrow">
            {beginnerMode ? 'Professor de Python para Iniciantes' : 'Tutor Pedagógico Socrático'}
          </p>
          <h2 className="card-title">
            <Bot size={18} aria-hidden="true" className="text-cyan" />
            <span>
              {beginnerMode
                ? 'Orientador Passo a Passo (Sem Entregar Respostas)'
                : 'Orientador Socrático (IA Híbrida / Offline)'}
            </span>
          </h2>
        </div>

        <div className="header-hud">
          {response?.error_category_label ? (
            <span className="badge difficulty-badge--hard">{response.error_category_label}</span>
          ) : null}
          {response ? (
            <span
              className={`badge mono ${
                isOllama ? 'difficulty-badge--easy' : 'difficulty-badge--intermediate'
              }`}
            >
              <Bot size={13} aria-hidden="true" />
              <span>
                {isOllama ? `Ollama Local (${response.model})` : 'Motor Socrático Offline'}
              </span>
            </span>
          ) : null}
        </div>
      </div>

      <p className="text-secondary" style={{ fontSize: '0.86rem' }}>
        {beginnerMode
          ? 'Receba explicação simples do conceito, exemplo curto linha por linha e perguntas orientadoras sem revelar o código pronto.'
          : 'Receba perguntas orientadoras e explicação conceitual sem revelar o gabarito.'}
        {hasExecutionContext
          ? ' O último erro e a saída do console serão analisados automaticamente como contexto.'
          : ' O código atual do editor será analisado junto com sua dúvida.'}
      </p>

      <div className="form-field">
        <label htmlFor="socratic-question" className="form-label">
          Sua dúvida ou hipótese
        </label>
        <textarea
          id="socratic-question"
          name="socratic_question"
          className="form-input form-textarea"
          rows={2}
          maxLength={4000}
          value={question}
          onChange={(e) => onQuestionChange(e.target.value)}
          placeholder={
            beginnerMode
              ? 'Ex.: Por que input() juntou os números como texto em vez de somar?'
              : 'Ex.: Por que minha normalização está gerando ZeroDivisionError quando os valores são constantes?'
          }
        />
      </div>

      <div className="form-actions-row">
        <button
          type="button"
          className="btn btn-primary btn-sm"
          onClick={onConsult}
          disabled={loading}
        >
          <HelpCircle size={15} aria-hidden="true" />
          <span>
            {loading ? 'Consultando orientador...' : 'Consultar Orientador Socrático'}
          </span>
        </button>
      </div>

      {error ? (
        <div className="status-banner status-banner--error" role="alert">
          <AlertTriangle size={17} aria-hidden="true" />
          <span>{error}</span>
        </div>
      ) : null}

      {response ? (
        <div className="socratic-response" aria-live="polite">
          {response.fallback_reason ? (
            <p className="text-muted socratic-fallback-note">
              {formatFallbackNotice(response.fallback_reason)}
            </p>
          ) : null}

          <div className="pedagogical-section">
            <h3 className="pedagogical-section__title">
              <Sparkles size={15} aria-hidden="true" />
              <span>Explicação Conceitual</span>
            </h3>
            <MarkdownView content={response.conceptual_explanation} />
          </div>

          {response.socratic_questions.length > 0 ? (
            <div className="pedagogical-section">
              <h3 className="pedagogical-section__title">
                <HelpCircle size={15} aria-hidden="true" />
                <span>Perguntas Socráticas para Reflexão</span>
              </h3>
              <ol className="socratic-questions-list">
                {response.socratic_questions.map((q, idx) => (
                  <li key={`${idx}-${q.slice(0, 20)}`}>{q}</li>
                ))}
              </ol>
            </div>
          ) : null}

          {response.mini_example ? (
            <div className="pedagogical-section">
              <h3 className="pedagogical-section__title">
                <BookOpen size={15} aria-hidden="true" />
                <span>{response.mini_example.title}</span>
              </h3>
              <pre className="code-example-card__pre" tabIndex={0}>
                <code>{response.mini_example.code}</code>
              </pre>
              {response.mini_example.line_explanations.length > 0 ? (
                <ul className="pedagogical-steps">
                  {response.mini_example.line_explanations.map((lineText, idx) => (
                    <li key={`mini-line-${idx}`}>
                      <MarkdownView content={lineText} />
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          ) : null}

          {response.next_step ? (
            <div className="guidance-callout guidance-callout--hint">
              <div className="guidance-callout__header">
                <Compass size={16} aria-hidden="true" />
                <strong>Próximo Passo Sugerido</strong>
              </div>
              <MarkdownView content={response.next_step} />
            </div>
          ) : null}

          {response.hold_advancement ||
          (response.reinforcement_exercises && response.reinforcement_exercises.length > 0) ? (
            <div className="guidance-callout guidance-callout--solution">
              <div className="guidance-callout__header">
                <BookOpen size={16} aria-hidden="true" />
                <strong>
                  {response.hold_advancement
                    ? 'Reforço Recomendado (Sem Avanço Automático)'
                    : 'Exercícios Relacionados para Praticar'}
                </strong>
              </div>
              {response.reinforcement_exercises && response.reinforcement_exercises.length > 0 ? (
                <ul className="pedagogical-steps">
                  {response.reinforcement_exercises.map((rx) => (
                    <li key={`tutor-rx-${rx.id}`}>
                      <Link to={`/exercises/${encodeURIComponent(rx.id)}`} className="text-cyan">
                        <span>{rx.id} — {rx.title}</span>{' '}
                        <ArrowRight size={13} aria-hidden="true" style={{ verticalAlign: 'middle' }} />
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          ) : null}

          <ConceptCardsGrid concepts={relatedConcepts} />
        </div>
      ) : null}
    </section>
  );
}
