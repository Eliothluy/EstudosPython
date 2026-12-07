import { useId } from 'react';
import { Award } from 'lucide-react';

export interface XpProgressBarProps {
  totalXp: number;
  level: number;
  levelTitle: string;
  currentLevelMinXp?: number;
  nextLevelXp: number | null;
  compact?: boolean;
}

export function XpProgressBar({
  totalXp,
  level,
  levelTitle,
  currentLevelMinXp = 0,
  nextLevelXp,
  compact = false,
}: XpProgressBarProps) {
  const labelId = useId();

  const isMaxLevel = nextLevelXp === null || nextLevelXp <= currentLevelMinXp;
  const span = isMaxLevel ? 1 : Math.max(1, nextLevelXp - currentLevelMinXp);
  const progressIntoLevel = isMaxLevel ? 1 : Math.max(0, Math.min(span, totalXp - currentLevelMinXp));
  const percentage = Math.round((progressIntoLevel / span) * 100);
  const remaining = isMaxLevel ? 0 : Math.max(0, nextLevelXp - totalXp);

  return (
    <div className="xp-progress-block">
      <div className="xp-progress-header">
        <span id={labelId} className="xp-progress-label">
          <Award size={16} aria-hidden="true" className="xp-progress-icon" />
          <span>
            Lv.{level} — {levelTitle}
          </span>
        </span>
        <span className="xp-progress-metrics">
          {totalXp.toLocaleString('pt-BR')} XP
          {nextLevelXp !== null ? ` / ${nextLevelXp.toLocaleString('pt-BR')} XP` : ' (Máximo)'}
        </span>
      </div>

      <progress
        className={`xp-progress${compact ? ' xp-progress--compact' : ''}`}
        value={progressIntoLevel}
        max={span}
        aria-labelledby={labelId}
      />

      {!compact ? (
        <div className="xp-progress-caption">
          <span className="mono">{percentage}% do nível atual</span>
          <span>
            {isMaxLevel
              ? 'Patamar máximo da academia atingido'
              : `Faltam ${remaining.toLocaleString('pt-BR')} XP para Lv.${level + 1}`}
          </span>
        </div>
      ) : null}
    </div>
  );
}
