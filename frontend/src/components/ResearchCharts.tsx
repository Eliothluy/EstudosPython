import { useId, useMemo, useState, type ReactNode } from 'react';
import { BarChart3, Table2 } from 'lucide-react';
import type {
  PlaygroundChartMarker,
  PlaygroundChartPayload,
  PlaygroundChartPoint,
  PlaygroundChartSeries,
} from '../api/types';

const SERIES_PALETTE = [
  { color: '#38bdf8', dash: undefined, shape: 'circle' },
  { color: '#34d399', dash: '6 4', shape: 'diamond' },
  { color: '#fbbf24', dash: '2 3', shape: 'square' },
  { color: '#a78bfa', dash: '8 3 2 3', shape: 'triangle' },
  { color: '#fb7185', dash: '4 4', shape: 'circle' },
] as const;

function getSeriesStyle(index: number) {
  return SERIES_PALETTE[index % SERIES_PALETTE.length] ?? SERIES_PALETTE[0];
}

const SVG_WIDTH = 720;
const SVG_HEIGHT = 310;
const PAD = { top: 28, right: 26, bottom: 48, left: 62 };
const PLOT_W = SVG_WIDTH - PAD.left - PAD.right;
const PLOT_H = SVG_HEIGHT - PAD.top - PAD.bottom;

export interface ResearchChartProps {
  title: string;
  subtitle?: string;
  xLabel: string;
  yLabel: string;
  series: PlaygroundChartSeries[];
  markers?: PlaygroundChartMarker[];
  slaThreshold?: PlaygroundChartMarker;
}

export interface MetricBarChartProps extends ResearchChartProps {
  orientation?: 'vertical' | 'horizontal';
  unitSuffix?: string;
}

interface InspectedPoint {
  seriesName: string;
  xDisplay: string;
  yDisplay: string;
  label?: string;
  pareto?: boolean;
  svgX: number;
  svgY: number;
}

function formatNumber(val: number): string {
  if (!Number.isFinite(val)) return '—';
  const abs = Math.abs(val);
  if (abs === 0) return '0';
  if (abs >= 10000) {
    return val.toLocaleString('pt-BR', { maximumFractionDigits: 1 });
  }
  if (abs >= 100) {
    return val.toLocaleString('pt-BR', { maximumFractionDigits: 1 });
  }
  if (abs >= 1) {
    return val.toLocaleString('pt-BR', { maximumFractionDigits: 2 });
  }
  return val.toLocaleString('pt-BR', { maximumFractionDigits: 4 });
}

function formatXValue(x: number | string): string {
  return typeof x === 'number' ? formatNumber(x) : x;
}

function computeNiceRange(rawMin: number, rawMax: number, tickCount = 5): {
  min: number;
  max: number;
  ticks: number[];
} {
  let min = Number.isFinite(rawMin) ? rawMin : 0;
  let max = Number.isFinite(rawMax) ? rawMax : 1;

  if (min === max) {
    const pad = min === 0 ? 1 : Math.abs(min) * 0.2;
    min -= pad;
    max += pad;
  }

  const span = max - min;
  const roughStep = span / Math.max(1, tickCount - 1);
  const mag = 10 ** Math.floor(Math.log10(roughStep));
  const norm = roughStep / mag;
  const niceNorm = norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 5 ? 5 : 10;
  const step = niceNorm * mag;

  const niceMin = Math.floor(min / step) * step;
  const niceMax = Math.ceil(max / step) * step;
  const ticks: number[] = [];
  for (let v = niceMin; v <= niceMax + step * 0.001; v += step) {
    ticks.push(Number(v.toPrecision(10)));
    if (ticks.length > 12) break;
  }
  return { min: niceMin, max: niceMax, ticks };
}

function toNumericPoints(
  points: PlaygroundChartPoint[],
): Array<{ x: number; y: number; raw: PlaygroundChartPoint }> {
  const out: Array<{ x: number; y: number; raw: PlaygroundChartPoint }> = [];
  points.forEach((pt, idx) => {
    const xNum = typeof pt.x === 'number' ? pt.x : idx + 1;
    if (Number.isFinite(xNum) && Number.isFinite(pt.y)) {
      out.push({ x: xNum, y: pt.y, raw: pt });
    }
  });
  return out;
}

function ChartFrame({
  title,
  subtitle,
  xLabel,
  yLabel,
  series,
  chartType,
  inspected,
  legend,
  children,
}: {
  title: string;
  subtitle?: string;
  xLabel: string;
  yLabel: string;
  series: PlaygroundChartSeries[];
  chartType: string;
  inspected: InspectedPoint | null;
  legend?: ReactNode;
  children: ReactNode;
}) {
  const [showTable, setShowTable] = useState(false);
  const captionId = useId();

  const hasLabels = series.some((s) => s.points.some((p) => Boolean(p.label)));
  const hasPareto =
    chartType === 'pareto' ||
    series.some((s) => s.points.some((p) => typeof p.pareto === 'boolean'));

  return (
    <figure className="research-chart-card">
      <div className="research-chart-card__header">
        <figcaption className="research-chart-card__caption">
          <strong className="research-chart-card__title">{title}</strong>
          {subtitle ? <span className="text-muted research-chart-card__sub">{subtitle}</span> : null}
        </figcaption>

        <button
          type="button"
          className="btn btn-secondary btn-sm"
          aria-pressed={showTable}
          onClick={() => setShowTable((prev) => !prev)}
        >
          {showTable ? (
            <>
              <BarChart3 size={14} aria-hidden="true" />
              <span>Ver gráfico</span>
            </>
          ) : (
            <>
              <Table2 size={14} aria-hidden="true" />
              <span>Ver tabela de dados</span>
            </>
          )}
        </button>
      </div>

      {showTable ? (
        <div
          className="table-scroll table-scroll--bounded"
          tabIndex={0}
          role="region"
          aria-labelledby={captionId}
        >
          <table className="data-table">
            <caption id={captionId}>{title} — Tabela de dados</caption>
            <thead>
              <tr>
                <th scope="col">Série</th>
                <th scope="col">{xLabel || 'Eixo X'}</th>
                <th scope="col">{yLabel || 'Eixo Y'}</th>
                {hasLabels ? <th scope="col">Rótulo</th> : null}
                {hasPareto ? <th scope="col">Pareto</th> : null}
              </tr>
            </thead>
            <tbody>
              {series.flatMap((s, sIdx) =>
                s.points.map((pt, pIdx) => (
                  <tr key={`${s.name}-${sIdx}-${pIdx}`}>
                    <td>{s.name}</td>
                    <td className="mono">{formatXValue(pt.x)}</td>
                    <td className="mono">{formatNumber(pt.y)}</td>
                    {hasLabels ? <td>{pt.label ?? '—'}</td> : null}
                    {hasPareto ? (
                      <td>
                        {pt.pareto === true ? (
                          <span className="badge difficulty-badge--easy">Pareto-ótimo</span>
                        ) : pt.pareto === false ? (
                          <span className="badge">Dominada</span>
                        ) : (
                          '—'
                        )}
                      </td>
                    ) : null}
                  </tr>
                )),
              )}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="research-chart-body">
          {legend}
          <div className="research-chart-svg-wrap">{children}</div>
          <div className="research-chart-readout" aria-live="polite">
            {inspected ? (
              <span className="mono">
                <strong>{inspected.seriesName}</strong> · {xLabel || 'X'}:{' '}
                <strong>{inspected.xDisplay}</strong> · {yLabel || 'Y'}:{' '}
                <strong>{inspected.yDisplay}</strong>
                {inspected.label ? ` · ${inspected.label}` : ''}
                {inspected.pareto !== undefined
                  ? ` · ${inspected.pareto ? 'Pareto-ótimo' : 'Dominada'}`
                  : ''}
              </span>
            ) : (
              <span className="text-muted">
                Passe o cursor ou navegue com <kbd>Tab</kbd> pelos pontos do gráfico para
                inspecionar valores exatos.
              </span>
            )}
          </div>
        </div>
      )}
    </figure>
  );
}

function SvgHoverCallout({ inspected }: { inspected: InspectedPoint | null }) {
  if (!inspected) return null;

  const textLine1 = `${inspected.seriesName}${inspected.label ? ` · ${inspected.label}` : ''}`;
  const textLine2 = `(${inspected.xDisplay}, ${inspected.yDisplay})`;
  const boxW = Math.min(260, Math.max(132, Math.max(textLine1.length, textLine2.length) * 6.8 + 20));
  const boxH = 44;

  const rawX = inspected.svgX + 10;
  const x = rawX + boxW > SVG_WIDTH - 8 ? Math.max(8, inspected.svgX - boxW - 10) : rawX;
  const y =
    inspected.svgY - boxH - 10 < 6
      ? Math.min(SVG_HEIGHT - boxH - 6, inspected.svgY + 12)
      : inspected.svgY - boxH - 10;

  return (
    <g className="research-chart-tooltip" pointerEvents="none">
      <rect
        x={x}
        y={y}
        width={boxW}
        height={boxH}
        rx={6}
        fill="#0b0f17"
        stroke="#38bdf8"
        strokeWidth={1.2}
      />
      <text x={x + 10} y={y + 17} fill="#e2e8f0" fontSize="11" fontWeight="600">
        {textLine1.slice(0, 34)}
      </text>
      <text x={x + 10} y={y + 34} fill="#38bdf8" fontSize="11" fontFamily="var(--font-mono)">
        {textLine2}
      </text>
    </g>
  );
}

function SeriesToggleLegend({
  series,
  hiddenIndices,
  onToggle,
}: {
  series: PlaygroundChartSeries[];
  hiddenIndices: Set<number>;
  onToggle: (index: number) => void;
}) {
  if (series.length === 0) return null;
  return (
    <div className="research-chart-legend" role="group" aria-label="Séries do gráfico">
      {series.map((s, idx) => {
        const style = getSeriesStyle(idx);
        const visible = !hiddenIndices.has(idx);
        return (
          <button
            key={`${s.name}-${idx}`}
            type="button"
            className={`chart-legend-item${visible ? ' chart-legend-item--active' : ''}`}
            aria-pressed={visible}
            onClick={() => onToggle(idx)}
          >
            <svg width="18" height="10" aria-hidden="true" className="chart-legend-swatch">
              <line
                x1="1"
                y1="5"
                x2="17"
                y2="5"
                stroke={style.color}
                strokeWidth="2.5"
                strokeDasharray={style.dash}
              />
              <circle cx="9" cy="5" r="2.8" fill={style.color} />
            </svg>
            <span>{s.name}</span>
          </button>
        );
      })}
    </div>
  );
}

function renderMarkerLines({
  markers,
  slaThreshold,
  scaleX,
  scaleY,
}: {
  markers?: PlaygroundChartMarker[];
  slaThreshold?: PlaygroundChartMarker;
  scaleX: (x: number) => number;
  scaleY: (y: number) => number;
}) {
  return (
    <>
      {markers?.map((m, idx) => {
        if (m.x === undefined && m.y === undefined) return null;
        if (m.x !== undefined) {
          const px = scaleX(m.x);
          const labelY = PAD.top + 12 + (idx % 2) * 14;
          return (
            <g key={`marker-${idx}-${m.label}`}>
              <line
                x1={px}
                y1={PAD.top}
                x2={px}
                y2={PAD.top + PLOT_H}
                stroke="#a78bfa"
                strokeWidth="1.3"
                strokeDasharray="4 4"
              />
              {m.label ? (
                <text
                  x={Math.min(SVG_WIDTH - PAD.right - 4, Math.max(PAD.left + 4, px + 4))}
                  y={labelY}
                  fill="#ddd6fe"
                  fontSize="10.5"
                  fontFamily="var(--font-mono)"
                >
                  {m.label}
                </text>
              ) : null}
            </g>
          );
        }
        const py = scaleY(m.y!);
        return (
          <g key={`marker-y-${idx}-${m.label}`}>
            <line
              x1={PAD.left}
              y1={py}
              x2={PAD.left + PLOT_W}
              y2={py}
              stroke="#a78bfa"
              strokeWidth="1.3"
              strokeDasharray="4 4"
            />
            {m.label ? (
              <text
                x={PAD.left + 6}
                y={Math.max(PAD.top + 11, py - 4)}
                fill="#ddd6fe"
                fontSize="10.5"
                fontFamily="var(--font-mono)"
              >
                {m.label}
              </text>
            ) : null}
          </g>
        );
      })}

      {slaThreshold ? (
        slaThreshold.x !== undefined ? (
          <g>
            <line
              x1={scaleX(slaThreshold.x)}
              y1={PAD.top}
              x2={scaleX(slaThreshold.x)}
              y2={PAD.top + PLOT_H}
              stroke="#fb7185"
              strokeWidth="2"
              strokeDasharray="6 3"
            />
            {slaThreshold.label ? (
              <text
                x={Math.min(SVG_WIDTH - PAD.right - 4, scaleX(slaThreshold.x) + 5)}
                y={PAD.top + PLOT_H - 8}
                fill="#fecdd3"
                fontSize="11"
                fontWeight="600"
                fontFamily="var(--font-mono)"
              >
                {slaThreshold.label}
              </text>
            ) : null}
          </g>
        ) : slaThreshold.y !== undefined ? (
          <g>
            <line
              x1={PAD.left}
              y1={scaleY(slaThreshold.y)}
              x2={PAD.left + PLOT_W}
              y2={scaleY(slaThreshold.y)}
              stroke="#fb7185"
              strokeWidth="2"
              strokeDasharray="6 3"
            />
            {slaThreshold.label ? (
              <text
                x={PAD.left + 8}
                y={Math.max(PAD.top + 12, scaleY(slaThreshold.y) - 5)}
                fill="#fecdd3"
                fontSize="11"
                fontWeight="600"
                fontFamily="var(--font-mono)"
              >
                {slaThreshold.label}
              </text>
            ) : null}
          </g>
        ) : null
      ) : null}
    </>
  );
}

function renderCartesianAxes({
  xTicks,
  yTicks,
  scaleX,
  scaleY,
  xLabel,
  yLabel,
}: {
  xTicks: number[];
  yTicks: number[];
  scaleX: (x: number) => number;
  scaleY: (y: number) => number;
  xLabel: string;
  yLabel: string;
}) {
  return (
    <g className="research-chart-axes">
      {/* Horizontal gridlines + Y ticks */}
      {yTicks.map((tick) => {
        const py = scaleY(tick);
        return (
          <g key={`ytick-${tick}`}>
            <line
              x1={PAD.left}
              y1={py}
              x2={PAD.left + PLOT_W}
              y2={py}
              stroke="#233044"
              strokeWidth="1"
            />
            <text
              x={PAD.left - 8}
              y={py + 4}
              textAnchor="end"
              fill="#94a3b8"
              fontSize="10.5"
              fontFamily="var(--font-mono)"
            >
              {formatNumber(tick)}
            </text>
          </g>
        );
      })}

      {/* Vertical gridlines + X ticks */}
      {xTicks.map((tick) => {
        const px = scaleX(tick);
        return (
          <g key={`xtick-${tick}`}>
            <line
              x1={px}
              y1={PAD.top}
              x2={px}
              y2={PAD.top + PLOT_H}
              stroke="#192436"
              strokeWidth="1"
            />
            <text
              x={px}
              y={PAD.top + PLOT_H + 17}
              textAnchor="middle"
              fill="#94a3b8"
              fontSize="10.5"
              fontFamily="var(--font-mono)"
            >
              {formatNumber(tick)}
            </text>
          </g>
        );
      })}

      {/* Axis borders */}
      <line
        x1={PAD.left}
        y1={PAD.top}
        x2={PAD.left}
        y2={PAD.top + PLOT_H}
        stroke="#475569"
        strokeWidth="1.2"
      />
      <line
        x1={PAD.left}
        y1={PAD.top + PLOT_H}
        x2={PAD.left + PLOT_W}
        y2={PAD.top + PLOT_H}
        stroke="#475569"
        strokeWidth="1.2"
      />

      {/* Axis labels */}
      {xLabel ? (
        <text
          x={PAD.left + PLOT_W / 2}
          y={SVG_HEIGHT - 8}
          textAnchor="middle"
          fill="#cbd5e1"
          fontSize="11.5"
          fontWeight="600"
        >
          {xLabel}
        </text>
      ) : null}
      {yLabel ? (
        <text
          transform={`translate(16, ${PAD.top + PLOT_H / 2}) rotate(-90)`}
          textAnchor="middle"
          fill="#cbd5e1"
          fontSize="11.5"
          fontWeight="600"
        >
          {yLabel}
        </text>
      ) : null}
    </g>
  );
}

/* ============================================================================
   1. EcdfChart (Step-line empirical CDF + vertical markers + SLA threshold)
   ============================================================================ */
export function EcdfChart({
  title,
  subtitle,
  xLabel,
  yLabel,
  series,
  markers,
  slaThreshold,
}: ResearchChartProps) {
  const [hiddenIndices, setHiddenIndices] = useState<Set<number>>(new Set());
  const [inspected, setInspected] = useState<InspectedPoint | null>(null);

  const toggleSeries = (idx: number) => {
    setHiddenIndices((prev) => {
      const next = new Set(prev);
      if (next.has(idx)) next.delete(idx);
      else next.add(idx);
      return next;
    });
  };

  const parsedSeries = useMemo(
    () =>
      series.map((s) => ({
        name: s.name,
        points: toNumericPoints(s.points).sort((a, b) => a.x - b.x),
      })),
    [series],
  );

  const xValues: number[] = [];
  parsedSeries.forEach((s, idx) => {
    if (!hiddenIndices.has(idx)) {
      s.points.forEach((pt) => xValues.push(pt.x));
    }
  });
  markers?.forEach((m) => {
    if (m.x !== undefined) xValues.push(m.x);
  });
  if (slaThreshold?.x !== undefined) xValues.push(slaThreshold.x);

  const rawMinX = xValues.length > 0 ? Math.min(...xValues) : 0;
  const rawMaxX = xValues.length > 0 ? Math.max(...xValues) : 1;
  const xRange = computeNiceRange(rawMinX, rawMaxX, 6);
  const yTicks = [0, 0.25, 0.5, 0.75, 1.0];

  const scaleX = (x: number) =>
    PAD.left + ((x - xRange.min) / Math.max(1e-9, xRange.max - xRange.min)) * PLOT_W;
  const scaleY = (y: number) => PAD.top + (1 - Math.max(0, Math.min(1, y))) * PLOT_H;

  return (
    <ChartFrame
      title={title}
      subtitle={subtitle}
      xLabel={xLabel}
      yLabel={yLabel}
      series={series}
      chartType="ecdf"
      inspected={inspected}
      legend={
        <SeriesToggleLegend
          series={series}
          hiddenIndices={hiddenIndices}
          onToggle={toggleSeries}
        />
      }
    >
      <svg
        role="img"
        aria-label={title}
        viewBox={`0 0 ${SVG_WIDTH} ${SVG_HEIGHT}`}
        className="research-chart-svg"
      >
        <title>{title}</title>
        {renderCartesianAxes({
          xTicks: xRange.ticks,
          yTicks,
          scaleX,
          scaleY,
          xLabel,
          yLabel,
        })}

        {renderMarkerLines({ markers, slaThreshold, scaleX, scaleY })}

        {parsedSeries.map((s, sIdx) => {
          if (hiddenIndices.has(sIdx) || s.points.length === 0) return null;
          const style = getSeriesStyle(sIdx);
          const first = s.points[0]!;
          let pathD = `M ${scaleX(first.x)} ${scaleY(0)} V ${scaleY(first.y)}`;
          for (let i = 1; i < s.points.length; i += 1) {
            const pt = s.points[i]!;
            pathD += ` H ${scaleX(pt.x)} V ${scaleY(pt.y)}`;
          }

          return (
            <g key={`ecdf-series-${sIdx}-${s.name}`}>
              <path
                d={pathD}
                fill="none"
                stroke={style.color}
                strokeWidth="2.3"
                strokeDasharray={style.dash}
              />
              {s.points.map((pt, pIdx) => {
                const cx = scaleX(pt.x);
                const cy = scaleY(pt.y);
                const info: InspectedPoint = {
                  seriesName: s.name,
                  xDisplay: formatNumber(pt.x),
                  yDisplay: formatNumber(pt.y),
                  label: pt.raw.label,
                  svgX: cx,
                  svgY: cy,
                };
                return (
                  <circle
                    key={`ecdf-pt-${sIdx}-${pIdx}`}
                    cx={cx}
                    cy={cy}
                    r={3.8}
                    fill={style.color}
                    stroke="#0b0f17"
                    strokeWidth="1.2"
                    tabIndex={0}
                    className="chart-focus-point"
                    aria-label={`${s.name}: ${xLabel || 'X'} ${info.xDisplay}, ${
                      yLabel || 'F(x)'
                    } ${info.yDisplay}`}
                    onMouseEnter={() => setInspected(info)}
                    onMouseLeave={() => setInspected(null)}
                    onFocus={() => setInspected(info)}
                    onBlur={() => setInspected(null)}
                  />
                );
              })}
            </g>
          );
        })}

        <SvgHoverCallout inspected={inspected} />
        {parsedSeries.every((s, idx) => hiddenIndices.has(idx) || s.points.length === 0) ? (
          <text
            x={PAD.left + PLOT_W / 2}
            y={PAD.top + PLOT_H / 2}
            textAnchor="middle"
            fill="#94a3b8"
            fontSize="12"
          >
            Selecione ao menos uma série na legenda para visualizar.
          </text>
        ) : null}
      </svg>
    </ChartFrame>
  );
}

/* ============================================================================
   2. TrainingCurveChart (Multi-series line chart with legend toggle)
   ============================================================================ */
export function TrainingCurveChart({
  title,
  subtitle,
  xLabel,
  yLabel,
  series,
  markers,
  slaThreshold,
}: ResearchChartProps) {
  const [hiddenIndices, setHiddenIndices] = useState<Set<number>>(new Set());
  const [inspected, setInspected] = useState<InspectedPoint | null>(null);

  const toggleSeries = (idx: number) => {
    setHiddenIndices((prev) => {
      const next = new Set(prev);
      if (next.has(idx)) next.delete(idx);
      else next.add(idx);
      return next;
    });
  };

  const parsedSeries = useMemo(
    () =>
      series.map((s) => ({
        name: s.name,
        points: toNumericPoints(s.points),
      })),
    [series],
  );

  const xValues: number[] = [];
  const yValues: number[] = [];
  parsedSeries.forEach((s, idx) => {
    if (!hiddenIndices.has(idx)) {
      s.points.forEach((pt) => {
        xValues.push(pt.x);
        yValues.push(pt.y);
      });
    }
  });
  markers?.forEach((m) => {
    if (m.x !== undefined) xValues.push(m.x);
    if (m.y !== undefined) yValues.push(m.y);
  });
  if (slaThreshold?.x !== undefined) xValues.push(slaThreshold.x);
  if (slaThreshold?.y !== undefined) yValues.push(slaThreshold.y);

  const xRange = computeNiceRange(
    xValues.length > 0 ? Math.min(...xValues) : 0,
    xValues.length > 0 ? Math.max(...xValues) : 10,
    6,
  );
  const yRange = computeNiceRange(
    yValues.length > 0 ? Math.min(...yValues) : 0,
    yValues.length > 0 ? Math.max(...yValues) : 1,
    5,
  );

  const scaleX = (x: number) =>
    PAD.left + ((x - xRange.min) / Math.max(1e-9, xRange.max - xRange.min)) * PLOT_W;
  const scaleY = (y: number) =>
    PAD.top + (1 - (y - yRange.min) / Math.max(1e-9, yRange.max - yRange.min)) * PLOT_H;

  return (
    <ChartFrame
      title={title}
      subtitle={subtitle}
      xLabel={xLabel}
      yLabel={yLabel}
      series={series}
      chartType="training_curve"
      inspected={inspected}
      legend={
        <SeriesToggleLegend
          series={series}
          hiddenIndices={hiddenIndices}
          onToggle={toggleSeries}
        />
      }
    >
      <svg
        role="img"
        aria-label={title}
        viewBox={`0 0 ${SVG_WIDTH} ${SVG_HEIGHT}`}
        className="research-chart-svg"
      >
        <title>{title}</title>
        {renderCartesianAxes({
          xTicks: xRange.ticks,
          yTicks: yRange.ticks,
          scaleX,
          scaleY,
          xLabel,
          yLabel,
        })}

        {renderMarkerLines({ markers, slaThreshold, scaleX, scaleY })}

        {parsedSeries.map((s, sIdx) => {
          if (hiddenIndices.has(sIdx) || s.points.length === 0) return null;
          const style = getSeriesStyle(sIdx);
          const pathPoints = s.points
            .map((pt) => `${scaleX(pt.x)},${scaleY(pt.y)}`)
            .join(' ');
          const step = s.points.length > 90 ? Math.ceil(s.points.length / 45) : 1;

          return (
            <g key={`curve-series-${sIdx}-${s.name}`}>
              {s.points.length > 1 ? (
                <polyline
                  fill="none"
                  stroke={style.color}
                  strokeWidth="2.2"
                  strokeDasharray={style.dash}
                  points={pathPoints}
                />
              ) : null}
              {s.points.map((pt, pIdx) => {
                if (step > 1 && pIdx % step !== 0 && pIdx !== s.points.length - 1) {
                  return null;
                }
                const cx = scaleX(pt.x);
                const cy = scaleY(pt.y);
                const info: InspectedPoint = {
                  seriesName: s.name,
                  xDisplay: formatXValue(pt.raw.x),
                  yDisplay: formatNumber(pt.y),
                  label: pt.raw.label,
                  svgX: cx,
                  svgY: cy,
                };
                return (
                  <circle
                    key={`curve-pt-${sIdx}-${pIdx}`}
                    cx={cx}
                    cy={cy}
                    r={s.points.length > 35 ? 3.2 : 4.2}
                    fill={style.color}
                    stroke="#0b0f17"
                    strokeWidth="1.2"
                    tabIndex={0}
                    className="chart-focus-point"
                    aria-label={`${s.name}: ${xLabel || 'X'} ${info.xDisplay}, ${
                      yLabel || 'Y'
                    } ${info.yDisplay}${info.label ? `, ${info.label}` : ''}`}
                    onMouseEnter={() => setInspected(info)}
                    onMouseLeave={() => setInspected(null)}
                    onFocus={() => setInspected(info)}
                    onBlur={() => setInspected(null)}
                  />
                );
              })}
            </g>
          );
        })}

        <SvgHoverCallout inspected={inspected} />
      </svg>
    </ChartFrame>
  );
}

/* ============================================================================
   3. ParetoScatterChart (2D scatter highlighting Pareto-optimal frontier)
   ============================================================================ */
export function ParetoScatterChart({
  title,
  subtitle,
  xLabel,
  yLabel,
  series,
  markers,
  slaThreshold,
}: ResearchChartProps) {
  const [hiddenIndices, setHiddenIndices] = useState<Set<number>>(new Set());
  const [inspected, setInspected] = useState<InspectedPoint | null>(null);

  const toggleSeries = (idx: number) => {
    setHiddenIndices((prev) => {
      const next = new Set(prev);
      if (next.has(idx)) next.delete(idx);
      else next.add(idx);
      return next;
    });
  };

  const parsedSeries = useMemo(
    () =>
      series.map((s) => ({
        name: s.name,
        points: toNumericPoints(s.points),
      })),
    [series],
  );

  const xValues: number[] = [];
  const yValues: number[] = [];
  const paretoFrontier: Array<{ x: number; y: number }> = [];

  parsedSeries.forEach((s, idx) => {
    if (!hiddenIndices.has(idx)) {
      s.points.forEach((pt) => {
        xValues.push(pt.x);
        yValues.push(pt.y);
        if (pt.raw.pareto === true) {
          paretoFrontier.push({ x: pt.x, y: pt.y });
        }
      });
    }
  });
  markers?.forEach((m) => {
    if (m.x !== undefined) xValues.push(m.x);
    if (m.y !== undefined) yValues.push(m.y);
  });
  if (slaThreshold?.x !== undefined) xValues.push(slaThreshold.x);
  if (slaThreshold?.y !== undefined) yValues.push(slaThreshold.y);

  paretoFrontier.sort((a, b) => a.x - b.x);

  const xRange = computeNiceRange(
    xValues.length > 0 ? Math.min(...xValues) : 0,
    xValues.length > 0 ? Math.max(...xValues) : 10,
    6,
  );
  const yRange = computeNiceRange(
    yValues.length > 0 ? Math.min(...yValues) : 0,
    yValues.length > 0 ? Math.max(...yValues) : 10,
    5,
  );

  const scaleX = (x: number) =>
    PAD.left + ((x - xRange.min) / Math.max(1e-9, xRange.max - xRange.min)) * PLOT_W;
  const scaleY = (y: number) =>
    PAD.top + (1 - (y - yRange.min) / Math.max(1e-9, yRange.max - yRange.min)) * PLOT_H;

  return (
    <ChartFrame
      title={title}
      subtitle={subtitle}
      xLabel={xLabel}
      yLabel={yLabel}
      series={series}
      chartType="pareto"
      inspected={inspected}
      legend={
        <SeriesToggleLegend
          series={series}
          hiddenIndices={hiddenIndices}
          onToggle={toggleSeries}
        />
      }
    >
      <svg
        role="img"
        aria-label={title}
        viewBox={`0 0 ${SVG_WIDTH} ${SVG_HEIGHT}`}
        className="research-chart-svg"
      >
        <title>{title}</title>
        {renderCartesianAxes({
          xTicks: xRange.ticks,
          yTicks: yRange.ticks,
          scaleX,
          scaleY,
          xLabel,
          yLabel,
        })}

        {renderMarkerLines({ markers, slaThreshold, scaleX, scaleY })}

        {/* Frontier connecting line across Pareto-optimal points */}
        {paretoFrontier.length > 1 ? (
          <polyline
            fill="none"
            stroke="#34d399"
            strokeWidth="2.2"
            strokeDasharray="6 3"
            points={paretoFrontier.map((pt) => `${scaleX(pt.x)},${scaleY(pt.y)}`).join(' ')}
          />
        ) : null}

        {parsedSeries.map((s, sIdx) => {
          if (hiddenIndices.has(sIdx)) return null;
          return (
            <g key={`pareto-series-${sIdx}-${s.name}`}>
              {s.points.map((pt, pIdx) => {
                const cx = scaleX(pt.x);
                const cy = scaleY(pt.y);
                const isPareto = pt.raw.pareto === true;
                const info: InspectedPoint = {
                  seriesName: s.name,
                  xDisplay: formatNumber(pt.x),
                  yDisplay: formatNumber(pt.y),
                  label: pt.raw.label,
                  pareto: pt.raw.pareto,
                  svgX: cx,
                  svgY: cy,
                };
                const ariaDesc = `${s.name}: ${pt.raw.label ? `${pt.raw.label}, ` : ''}${
                  xLabel || 'X'
                } ${info.xDisplay}, ${yLabel || 'Y'} ${info.yDisplay}, ${
                  isPareto ? 'Pareto-ótimo' : 'Dominada'
                }`;

                if (isPareto) {
                  return (
                    <g
                      key={`pareto-opt-${sIdx}-${pIdx}`}
                      tabIndex={0}
                      className="chart-focus-point"
                      role="img"
                      aria-label={ariaDesc}
                      onMouseEnter={() => setInspected(info)}
                      onMouseLeave={() => setInspected(null)}
                      onFocus={() => setInspected(info)}
                      onBlur={() => setInspected(null)}
                    >
                      <circle cx={cx} cy={cy} r={8.5} fill="rgb(52 211 153 / 0.18)" stroke="#34d399" strokeWidth="1.2" />
                      <circle cx={cx} cy={cy} r={4.8} fill="#34d399" stroke="#07111e" strokeWidth="1.4" />
                    </g>
                  );
                }

                return (
                  <rect
                    key={`pareto-dom-${sIdx}-${pIdx}`}
                    x={cx - 4}
                    y={cy - 4}
                    width={8}
                    height={8}
                    rx={1.5}
                    fill="#182234"
                    stroke="#8b9cb5"
                    strokeWidth="1.5"
                    tabIndex={0}
                    className="chart-focus-point"
                    aria-label={ariaDesc}
                    onMouseEnter={() => setInspected(info)}
                    onMouseLeave={() => setInspected(null)}
                    onFocus={() => setInspected(info)}
                    onBlur={() => setInspected(null)}
                  />
                );
              })}
            </g>
          );
        })}

        <SvgHoverCallout inspected={inspected} />
      </svg>
    </ChartFrame>
  );
}

/* ============================================================================
   4. MetricBarChart (Vertical or Horizontal bars with keyboard focus & table)
   ============================================================================ */
export function MetricBarChart({
  title,
  subtitle,
  xLabel,
  yLabel,
  series,
  orientation,
  unitSuffix = '',
}: MetricBarChartProps) {
  const [inspected, setInspected] = useState<InspectedPoint | null>(null);
  const firstSeries = series[0];
  const points = firstSeries?.points ?? [];

  const resolvedOrientation = useMemo<'vertical' | 'horizontal'>(() => {
    if (orientation) return orientation;
    const hasLongLabel = points.some((p) => String(p.x).length > 10);
    return points.length > 8 || hasLongLabel ? 'horizontal' : 'vertical';
  }, [orientation, points]);

  const yValues = points.map((p) => p.y).filter((v) => Number.isFinite(v));
  const valMin = Math.min(0, ...(yValues.length > 0 ? yValues : [0]));
  const valMax = Math.max(1, ...(yValues.length > 0 ? yValues : [1]));
  const valRange = computeNiceRange(valMin, valMax, 5);

  if (resolvedOrientation === 'horizontal') {
    const leftMargin = 175;
    const rightMargin = 48;
    const rowHeight = 32;
    const topMargin = 20;
    const bottomMargin = 42;
    const chartH = Math.max(180, topMargin + bottomMargin + points.length * rowHeight);
    const barPlotW = SVG_WIDTH - leftMargin - rightMargin;

    const scaleBarX = (v: number) =>
      leftMargin + ((v - valRange.min) / Math.max(1e-9, valRange.max - valRange.min)) * barPlotW;
    const zeroX = scaleBarX(0);

    return (
      <ChartFrame
        title={title}
        subtitle={subtitle}
        xLabel={xLabel}
        yLabel={yLabel}
        series={series}
        chartType="bar"
        inspected={inspected}
      >
        <svg
          role="img"
          aria-label={title}
          viewBox={`0 0 ${SVG_WIDTH} ${chartH}`}
          className="research-chart-svg"
        >
          <title>{title}</title>
          {valRange.ticks.map((tick) => {
            const px = scaleBarX(tick);
            return (
              <g key={`hbar-tick-${tick}`}>
                <line
                  x1={px}
                  y1={topMargin}
                  x2={px}
                  y2={chartH - bottomMargin}
                  stroke="#233044"
                  strokeWidth="1"
                />
                <text
                  x={px}
                  y={chartH - bottomMargin + 16}
                  textAnchor="middle"
                  fill="#94a3b8"
                  fontSize="10.5"
                  fontFamily="var(--font-mono)"
                >
                  {formatNumber(tick)}
                  {unitSuffix}
                </text>
              </g>
            );
          })}

          <line
            x1={zeroX}
            y1={topMargin}
            x2={zeroX}
            y2={chartH - bottomMargin}
            stroke="#475569"
            strokeWidth="1.2"
          />

          {yLabel ? (
            <text
              x={leftMargin + barPlotW / 2}
              y={chartH - 8}
              textAnchor="middle"
              fill="#cbd5e1"
              fontSize="11.5"
              fontWeight="600"
            >
              {yLabel}
            </text>
          ) : null}

          {points.map((pt, idx) => {
            const rowY = topMargin + idx * rowHeight + 5;
            const barH = Math.max(14, rowHeight - 11);
            const endX = scaleBarX(pt.y);
            const barX = Math.min(zeroX, endX);
            const barW = Math.max(2, Math.abs(endX - zeroX));
            const color = getSeriesStyle(idx).color;
            const categoryText = String(pt.x);
            const shortCategory =
              categoryText.length > 22 ? `${categoryText.slice(0, 21)}…` : categoryText;

            const info: InspectedPoint = {
              seriesName: firstSeries?.name ?? 'Métrica',
              xDisplay: categoryText,
              yDisplay: `${formatNumber(pt.y)}${unitSuffix}`,
              label: pt.label,
              svgX: endX,
              svgY: rowY + barH / 2,
            };

            return (
              <g key={`hbar-${idx}-${categoryText}`}>
                <text
                  x={leftMargin - 8}
                  y={rowY + barH / 2 + 4}
                  textAnchor="end"
                  fill="#e2e8f0"
                  fontSize="11"
                >
                  {shortCategory}
                </text>
                <rect
                  x={barX}
                  y={rowY}
                  width={barW}
                  height={barH}
                  rx={4}
                  fill={color}
                  fillOpacity={0.85}
                  stroke={color}
                  strokeWidth="1"
                  tabIndex={0}
                  className="chart-focus-point"
                  aria-label={`${categoryText}: ${info.yDisplay}${
                    pt.label ? `, ${pt.label}` : ''
                  }`}
                  onMouseEnter={() => setInspected(info)}
                  onMouseLeave={() => setInspected(null)}
                  onFocus={() => setInspected(info)}
                  onBlur={() => setInspected(null)}
                />
                <text
                  x={Math.min(SVG_WIDTH - 6, barX + barW + 6)}
                  y={rowY + barH / 2 + 4}
                  fill="#cbd5e1"
                  fontSize="10.5"
                  fontFamily="var(--font-mono)"
                >
                  {formatNumber(pt.y)}
                  {unitSuffix}
                </text>
              </g>
            );
          })}
        </svg>
      </ChartFrame>
    );
  }

  // Vertical bars
  const scaleVBarY = (v: number) =>
    PAD.top + (1 - (v - valRange.min) / Math.max(1e-9, valRange.max - valRange.min)) * PLOT_H;
  const zeroY = scaleVBarY(0);
  const slotW = PLOT_W / Math.max(1, points.length);
  const barW = Math.min(54, Math.max(14, slotW * 0.58));

  return (
    <ChartFrame
      title={title}
      subtitle={subtitle}
      xLabel={xLabel}
      yLabel={yLabel}
      series={series}
      chartType="bar"
      inspected={inspected}
    >
      <svg
        role="img"
        aria-label={title}
        viewBox={`0 0 ${SVG_WIDTH} ${SVG_HEIGHT}`}
        className="research-chart-svg"
      >
        <title>{title}</title>
        {valRange.ticks.map((tick) => {
          const py = scaleVBarY(tick);
          return (
            <g key={`vbar-ytick-${tick}`}>
              <line
                x1={PAD.left}
                y1={py}
                x2={PAD.left + PLOT_W}
                y2={py}
                stroke="#233044"
                strokeWidth="1"
              />
              <text
                x={PAD.left - 8}
                y={py + 4}
                textAnchor="end"
                fill="#94a3b8"
                fontSize="10.5"
                fontFamily="var(--font-mono)"
              >
                {formatNumber(tick)}
                {unitSuffix}
              </text>
            </g>
          );
        })}

        <line
          x1={PAD.left}
          y1={PAD.top}
          x2={PAD.left}
          y2={PAD.top + PLOT_H}
          stroke="#475569"
          strokeWidth="1.2"
        />
        <line
          x1={PAD.left}
          y1={zeroY}
          x2={PAD.left + PLOT_W}
          y2={zeroY}
          stroke="#475569"
          strokeWidth="1.2"
        />

        {xLabel ? (
          <text
            x={PAD.left + PLOT_W / 2}
            y={SVG_HEIGHT - 8}
            textAnchor="middle"
            fill="#cbd5e1"
            fontSize="11.5"
            fontWeight="600"
          >
            {xLabel}
          </text>
        ) : null}
        {yLabel ? (
          <text
            transform={`translate(16, ${PAD.top + PLOT_H / 2}) rotate(-90)`}
            textAnchor="middle"
            fill="#cbd5e1"
            fontSize="11.5"
            fontWeight="600"
          >
            {yLabel}
          </text>
        ) : null}

        {points.map((pt, idx) => {
          const cx = PAD.left + slotW * (idx + 0.5);
          const barX = cx - barW / 2;
          const endY = scaleVBarY(pt.y);
          const barY = Math.min(zeroY, endY);
          const barH = Math.max(2, Math.abs(zeroY - endY));
          const color = getSeriesStyle(idx).color;
          const cat = String(pt.x);
          const shortCat = cat.length > 12 ? `${cat.slice(0, 11)}…` : cat;

          const info: InspectedPoint = {
            seriesName: firstSeries?.name ?? 'Métrica',
            xDisplay: cat,
            yDisplay: `${formatNumber(pt.y)}${unitSuffix}`,
            label: pt.label,
            svgX: cx,
            svgY: barY,
          };

          return (
            <g key={`vbar-${idx}-${cat}`}>
              <rect
                x={barX}
                y={barY}
                width={barW}
                height={barH}
                rx={4}
                fill={color}
                fillOpacity={0.85}
                stroke={color}
                strokeWidth="1"
                tabIndex={0}
                className="chart-focus-point"
                aria-label={`${cat}: ${info.yDisplay}${pt.label ? `, ${pt.label}` : ''}`}
                onMouseEnter={() => setInspected(info)}
                onMouseLeave={() => setInspected(null)}
                onFocus={() => setInspected(info)}
                onBlur={() => setInspected(null)}
              />
              <text
                x={cx}
                y={Math.max(PAD.top + 10, barY - 5)}
                textAnchor="middle"
                fill="#cbd5e1"
                fontSize="10"
                fontFamily="var(--font-mono)"
              >
                {formatNumber(pt.y)}
                {unitSuffix}
              </text>
              <text
                x={cx}
                y={PAD.top + PLOT_H + 17}
                textAnchor="middle"
                fill="#94a3b8"
                fontSize="10.5"
              >
                {shortCat}
              </text>
            </g>
          );
        })}

        <SvgHoverCallout inspected={inspected} />
      </svg>
    </ChartFrame>
  );
}

/* ============================================================================
   5. DynamicResearchChart (Dispatches PlaygroundChartPayload by chart.type)
   ============================================================================ */
export function DynamicResearchChart({ chart }: { chart: PlaygroundChartPayload }) {
  const title = chart.title || chart.id;
  const props: ResearchChartProps = {
    title,
    xLabel: chart.x_label,
    yLabel: chart.y_label,
    series: chart.series,
    markers: chart.markers,
    slaThreshold: chart.sla_threshold,
  };

  switch (chart.type) {
    case 'ecdf':
      return <EcdfChart {...props} />;
    case 'pareto':
      return <ParetoScatterChart {...props} />;
    case 'bar':
      return <MetricBarChart {...props} />;
    case 'training_curve':
    default:
      return <TrainingCurveChart {...props} />;
  }
}
