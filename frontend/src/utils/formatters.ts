export interface AcademicTierMeta {
  key: string;
  order: number;
  badge: string;
  label: string;
  description: string;
}

export const ACADEMIC_TIERS: AcademicTierMeta[] = [
  {
    key: 'onboarding',
    order: 0,
    badge: 'Tier 0 · Onboarding',
    label: 'Primeiros Passos em Python',
    description:
      'Ponto de partida do absoluto zero: print(), variáveis, tipos int/float/str/bool, input(), aritmética e decisões com if/elif/else.',
  },
  {
    key: 'foundation',
    order: 1,
    badge: 'Tier I · Foundation',
    label: 'Fundamentos & Engenharia Python',
    description:
      'Base sólida em sintaxe científica, tipagem estática, estruturas de dados, orientação a objetos e arquitetura modular.',
  },
  {
    key: 'scientific',
    order: 2,
    badge: 'Tier II · Scientific',
    label: 'Computação Científica & Análise Estatística',
    description:
      'Vetorização NumPy/SciPy, álgebra linear numérica, inferência estatística e processamento de métricas KPM.',
  },
  {
    key: 'ai_ml',
    order: 3,
    badge: 'Tier III · AI & ML',
    label: 'Machine Learning & Deep Learning',
    description:
      'Modelagem supervisionada sem data leakage, validação cruzada, redes neurais profundas e treinamento em PyTorch.',
  },
  {
    key: 'rl_research',
    order: 4,
    badge: 'Tier IV · RL & Research',
    label: 'Reinforcement Learning & 5G/6G Open RAN',
    description:
      'MDPs, controle sequencial, xApps Near-RT RIC e experimentos reproduzíveis sobre traces NS-3 5G-LENA.',
  },
];

const TIER_MAP = new Map(ACADEMIC_TIERS.map((tier) => [tier.key, tier]));

export function getTierMeta(tierKey: string): AcademicTierMeta {
  return (
    TIER_MAP.get(tierKey) ?? {
      key: tierKey,
      order: 99,
      badge: `Tier · ${tierKey}`,
      label: tierKey,
      description: 'Módulos especializados da trilha científica.',
    }
  );
}

const dateTimeFormatter = new Intl.DateTimeFormat('pt-BR', {
  dateStyle: 'short',
  timeStyle: 'short',
});

const dateOnlyFormatter = new Intl.DateTimeFormat('pt-BR', {
  dateStyle: 'medium',
});

export function formatDateTimePtBr(raw: string | null | undefined): string {
  if (!raw) return '—';
  const parsed = new Date(raw);
  if (Number.isNaN(parsed.getTime())) {
    return raw;
  }
  return dateTimeFormatter.format(parsed);
}

export function formatDatePtBr(raw: string | null | undefined): string {
  if (!raw) return '—';
  const parsed = new Date(raw);
  if (Number.isNaN(parsed.getTime())) {
    return raw;
  }
  return dateOnlyFormatter.format(parsed);
}

export function formatBytesPtBr(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return '0 B';
  if (bytes < 1024) return `${bytes.toLocaleString('pt-BR')} B`;
  const kb = bytes / 1024;
  if (kb < 1024) return `${kb.toLocaleString('pt-BR', { maximumFractionDigits: 1 })} KB`;
  const mb = kb / 1024;
  return `${mb.toLocaleString('pt-BR', { maximumFractionDigits: 2 })} MB`;
}

export function normalizeKatexMarkdown(rawFormula: string): string {
  const trimmed = rawFormula.trim();
  if (!trimmed) return '';
  if (trimmed.includes('$')) {
    return trimmed;
  }
  return `$$\n${trimmed}\n$$`;
}
