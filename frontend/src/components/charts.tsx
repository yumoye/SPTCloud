import { toPng } from 'html-to-image';
import { useId, useRef } from 'react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { t } from '../i18n';
import { Button } from './ui/button';
import { Panel } from './ui/card';

/** Checked for color vision deficiency, and for contrast on white. */
const SERIES = ['#2563eb', '#c2410c'] as const;
const GRID = '#e2e8f0';
/** Recharts takes pixels: this makes them follow the size of the interface, see index.css. */
const px = (size: number) =>
  (size * (parseFloat(getComputedStyle(document.documentElement).fontSize) || 16)) / 16;
const AXIS = { fontSize: '0.75rem', fill: '#5b6b84' };
const TOOLTIP = {
  contentStyle: {
    padding: '0.625rem 0.875rem',
    fontSize: '0.8125rem',
    border: '1px solid #e2e8f0',
    borderRadius: '0.75rem',
    boxShadow: '0 12px 32px -8px rgb(11 27 63 / 22%)',
  },
  labelStyle: { marginBottom: 4, fontWeight: 600 },
  cursor: { stroke: '#94a3b8', strokeDasharray: '4 4' },
};

export async function exportPng(element: HTMLElement, name: string) {
  const link = document.createElement('a');
  link.download = `${__DEMO__ ? 'illustrative_' : ''}${name}.png`;
  link.href = await toPng(element, {
    pixelRatio: 4,
    backgroundColor: '#ffffff',
    // Buttons do not belong in a picture.
    filter: (node) => !(node instanceof HTMLButtonElement),
  });
  link.click();
}

/** At most four significant digits, without trailing zeros. */
export const compact = (value: number) =>
  Math.abs(value) >= 1e4
    ? Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 }).format(value)
    : String(Number(value.toPrecision(4)));

/** useId() with only the characters that work inside url(#...). */
const useGradientId = () => `fill${useId().replace(/\W/g, '')}`;

/** A plain function, because Recharts ignores components that it does not know. */
function gradientDefs(id: string) {
  return (
    <defs>
      <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor={SERIES[0]} stopOpacity={0.2} />
        <stop offset="1" stopColor={SERIES[0]} stopOpacity={0} />
      </linearGradient>
    </defs>
  );
}

interface LineCardProps {
  title: string;
  data: object[];
  x: string;
  xLabel?: string;
  formatX?: (value: string) => string;
  formatY?: (value: number) => string;
  /** One or two curves */
  series: { key: string; name: string }[];
  height?: number;
  /** An example is not for export. */
  example?: boolean;
}

export function LineCard({
  title,
  data,
  x,
  xLabel,
  formatX,
  formatY = compact,
  series,
  height = 210,
  example = false,
}: LineCardProps) {
  const panel = useRef<HTMLDivElement>(null);
  const gradient = useGradientId();
  return (
    <Panel className="h-full">
      <div ref={panel}>
        <div className="flex h-9 items-center justify-between gap-3">
          <h3 className="truncate font-bold">{title}</h3>
          {!example && (
            <Button
              size="sm"
              variant="ghost"
              className="-mr-2 px-2 text-[0.8125rem]"
              aria-label={`${t('training.export')}: ${title}`}
              onClick={() => panel.current && exportPng(panel.current, title.replace(/\W+/g, '_'))}
            >
              PNG
            </Button>
          )}
        </div>
        {/* Keeps its height without a legend, so that charts side by side stay level. */}
        <ul className="mb-3 flex h-5 gap-4 text-[0.8125rem] font-medium text-muted">
          {series.length > 1 &&
            series.map(({ key, name }, i) => (
              <li key={key} className="flex items-center gap-1.5">
                <span
                  className="h-[0.1875rem] w-4 rounded-full"
                  style={{ background: SERIES[i] }}
                />
                {name}
              </li>
            ))}
        </ul>
        <ResponsiveContainer width="100%" height={px(height)}>
          <ComposedChart
            data={data}
            margin={{ top: px(6), right: px(14), bottom: xLabel ? px(14) : 0, left: 0 }}
          >
            {gradientDefs(gradient)}
            <CartesianGrid stroke={GRID} vertical={false} />
            <XAxis
              dataKey={x}
              tick={AXIS}
              tickLine={false}
              tickMargin={px(6)}
              axisLine={{ stroke: GRID }}
              tickFormatter={formatX}
              minTickGap={px(32)}
              label={
                xLabel && { value: xLabel, position: 'insideBottom', offset: px(-10), style: AXIS }
              }
            />
            <YAxis
              tick={AXIS}
              tickLine={false}
              axisLine={false}
              width={px(56)}
              interval={0}
              tickFormatter={formatY}
            />
            <Tooltip
              {...TOOLTIP}
              formatter={(value) => formatY(Number(value))}
              labelFormatter={(value) =>
                `${xLabel ? `${xLabel} ` : ''}${formatX ? formatX(value) : value}`
              }
            />
            {series.map(({ key, name }, i) => {
              const shared = {
                dataKey: key,
                name,
                stroke: SERIES[i],
                strokeWidth: px(2.25),
                dot: data.length === 1,
                activeDot: { r: px(5), strokeWidth: 2, stroke: '#fff' },
                isAnimationActive: false,
                connectNulls: true,
              };
              // A single curve gets a soft area. With two, the areas would cover each other.
              return series.length === 1 ? (
                <Area key={key} {...shared} fill={`url(#${gradient})`} />
              ) : (
                <Line key={key} {...shared} />
              );
            })}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </Panel>
  );
}

interface MetricCardProps {
  title: string;
  value: number | null;
  unit: string;
  digits?: number;
  /** Gives the bar its full length and the curve its top. */
  max: number | null;
  /** Draws the bar. A temperature has no meaningful share of a maximum. */
  bar?: boolean;
  history: { time: string; value: number | null }[];
}

export function MetricCard({
  title,
  value,
  unit,
  digits = 0,
  max,
  bar = true,
  history,
}: MetricCardProps) {
  const gradient = useGradientId();
  const share = bar && value !== null && max ? Math.min(1, value / max) : undefined;
  return (
    <Panel>
      <h3 className="text-sm font-semibold text-muted">{title}</h3>
      <p className="mt-1 text-[2rem] leading-10 font-bold tracking-tight tabular-nums">
        {value === null ? '–' : value.toFixed(digits)}
        <span className="ml-1.5 text-[0.9375rem] font-medium tracking-normal text-muted">
          {unit}
          {bar && max !== null && unit !== '%' && ` / ${max.toFixed(digits)} ${unit}`}
        </span>
      </p>
      <div className="my-2.5 h-1.5">
        {share !== undefined && (
          <div className="h-full overflow-hidden rounded-full bg-slate-200">
            <div
              role="progressbar"
              aria-label={title}
              aria-valuenow={Math.round(share * 100)}
              className="h-full rounded-full bg-primary transition-[width]"
              style={{ width: `${share * 100}%` }}
            />
          </div>
        )}
      </div>
      <ResponsiveContainer width="100%" height={px(76)}>
        <AreaChart data={history} margin={{ top: 4, right: 0, bottom: 0, left: 0 }}>
          {gradientDefs(gradient)}
          <YAxis hide domain={[0, max ?? 'auto']} />
          <XAxis dataKey="time" hide />
          <Tooltip
            {...TOOLTIP}
            formatter={(v) => [`${Number(v).toFixed(digits)} ${unit}`, title]}
            labelFormatter={(time) => new Date(time).toLocaleTimeString('en')}
          />
          <Area
            dataKey="value"
            stroke={SERIES[0]}
            strokeWidth={px(2)}
            fill={`url(#${gradient})`}
            isAnimationActive={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </Panel>
  );
}
