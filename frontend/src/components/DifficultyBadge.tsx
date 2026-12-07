import {
  Check,
  Compass,
  Cpu,
  Flame,
  Layers,
  Sparkles,
  type LucideIcon,
} from 'lucide-react';
import type { Difficulty } from '../api/types';

interface DifficultyMeta {
  label: string;
  Icon: LucideIcon;
}

const DIFFICULTY_META: Record<Difficulty, DifficultyMeta> = {
  very_easy: { label: 'Muito Fácil', Icon: Check },
  easy: { label: 'Fácil', Icon: Sparkles },
  intermediate: { label: 'Intermediário', Icon: Compass },
  hard: { label: 'Difícil', Icon: Flame },
  advanced: { label: 'Avançado', Icon: Cpu },
  challenge: { label: 'Desafio', Icon: Flame },
  project: { label: 'Projeto', Icon: Layers },
};

export interface DifficultyBadgeProps {
  difficulty: Difficulty | string;
  xp?: number;
}

export function DifficultyBadge({ difficulty, xp }: DifficultyBadgeProps) {
  const normalized = difficulty in DIFFICULTY_META ? (difficulty as Difficulty) : null;
  const meta = normalized ? DIFFICULTY_META[normalized] : { label: difficulty, Icon: Layers };
  const Icon = meta.Icon;

  return (
    <span className={`badge ${normalized ? `difficulty-badge--${normalized}` : ''}`}>
      <Icon size={13} aria-hidden="true" />
      <span>{meta.label}</span>
      {xp !== undefined ? <span aria-hidden="true">·</span> : null}
      {xp !== undefined ? <span>{xp} XP</span> : null}
    </span>
  );
}
