import { useMemo } from 'react';
import { Link } from 'react-router-dom';
import { type Infrastructure, type InfrastructureMetric, api } from '../api';
import { LineCard } from '../components/charts';
import { ExampleBadge, ExampleNote } from '../components/Example';
import { LoadError } from '../components/Status';
import { Tracks } from '../components/Tracks';
import { Badge } from '../components/ui/badge';
import { Button } from '../components/ui/button';
import { Card, Skeleton } from '../components/ui/card';
import { exampleInfrastructure } from '../examples';
import { usePolling } from '../hooks/usePolling';
import { t } from '../i18n';

const MODULES = [
  { key: 'simulation', to: '/simulation', runtime: 'MATLAB' },
  { key: 'training', to: '/training', runtime: 'PyTorch' },
  { key: 'inference', to: '/inference', runtime: 'PyTorch' },
  { key: 'visualization', to: '/inference', runtime: 'MATLAB' },
] as const;

function merge(data: Infrastructure, metrics: InfrastructureMetric[]) {
  const rows = new Map<string, Record<string, string | number>>();
  for (const metric of metrics) {
    for (const { time, value } of data.metrics[metric]) {
      rows.set(time, { ...rows.get(time), time, [metric]: value });
    }
  }
  return [...rows.values()].sort((a, b) => String(a.time).localeCompare(String(b.time)));
}

const clock = (time: string) =>
  new Date(time).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
const bytes = (value: number) =>
  value >= 1e6 ? `${(value / 1e6).toFixed(1)}\u00a0MB` : `${(value / 1e3).toFixed(0)}\u00a0kB`;

const Hero = () => (
  <section className="grid items-center gap-10 overflow-hidden rounded-3xl surface-navy p-7 shadow-pop sm:p-12 lg:grid-cols-[1fr_21.25rem]">
    <div>
      <h1 className="max-w-2xl text-4xl leading-[1.08] font-extrabold tracking-[-0.03em] sm:text-[3.375rem]">
        {t('overview.hero')}
      </h1>
      <p className="mt-5 max-w-xl text-lg text-blue-100/85 sm:text-xl">{t('overview.heroText')}</p>
      <div className="mt-8 flex flex-wrap gap-3">
        <Button asChild variant="light" size="lg">
          <Link to="/simulation">{t('overview.begin')}</Link>
        </Button>
        <Button asChild variant="glass" size="lg">
          <Link to="/explorer">{t('overview.explore')}</Link>
        </Button>
      </div>
    </div>
    <Tracks className="hidden lg:block" label={t('home.figure')} />
  </section>
);

const Workflow = () => (
  <section>
    <h2 className="mb-4 text-2xl font-bold tracking-tight">{t('overview.workflow')}</h2>
    <ol className="grid overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-card sm:grid-cols-2 xl:grid-cols-4">
      {MODULES.map(({ key, to, runtime }, i) => (
        <li key={key} className="-mr-px -mb-px border-r border-b border-slate-200/80">
          <Link
            to={to}
            className="group flex h-full flex-col p-7 transition-colors outline-none hover:bg-blue-50/70 focus-visible:bg-blue-50"
          >
            <span className="flex items-center justify-between">
              <span className="text-4xl font-extrabold tracking-tight text-primary/25 tabular-nums transition-colors group-hover:text-primary">
                0{i + 1}
              </span>
              <Badge>{runtime}</Badge>
            </span>
            <span className="mt-5 text-xl font-bold">{t(`overview.module.${key}`)}</span>
            <span className="mt-2 mb-6 text-[0.9375rem] leading-relaxed text-muted">
              {t(`overview.${key}`)}
            </span>
            <span className="mt-auto font-semibold text-primary underline-offset-4 group-hover:underline">
              {t('overview.open')}
            </span>
          </Link>
        </li>
      ))}
    </ol>
  </section>
);

function InfrastructureCard() {
  const { data, error, reload } = usePolling(api.infrastructure, 60_000);
  const example = data ? !Object.values(data.metrics).some((values) => values.length) : !!error;
  const shown = example ? exampleInfrastructure : data;
  const charts = useMemo(
    () =>
      shown && {
        cpu: merge(shown, ['CPUUtilization']),
        network: merge(shown, ['NetworkIn', 'NetworkOut']),
        disk: merge(shown, ['DiskReadOps', 'DiskWriteOps']),
      },
    [shown],
  );
  return (
    <Card
      title={t('overview.infrastructure')}
      extra={
        <>
          {example && <ExampleBadge />}
          {__DEMO__ && <Badge tone="amber">{t('app.illustrative')}</Badge>}
          {data && data.instance_state !== 'running' && (
            <Badge>{t('overview.instance', { state: data.instance_state })}</Badge>
          )}
        </>
      }
    >
      <div className="space-y-4">
        {error && <LoadError error={error} onRetry={reload} />}
        {!charts && !error && <Skeleton className="h-64" />}
        {example && !error && <ExampleNote>{t('example.infrastructure')}</ExampleNote>}
        {charts && (
          <div className="grid gap-4 xl:grid-cols-3">
            <LineCard
              title={t('overview.CPUUtilization')}
              data={charts.cpu}
              example={example}
              x="time"
              formatX={clock}
              formatY={(v) => `${Number(v.toFixed(1))}%`}
              series={[{ key: 'CPUUtilization', name: 'CPU' }]}
            />
            <LineCard
              title={t('overview.network')}
              data={charts.network}
              example={example}
              x="time"
              formatX={clock}
              formatY={bytes}
              series={[
                { key: 'NetworkIn', name: t('overview.in') },
                { key: 'NetworkOut', name: t('overview.out') },
              ]}
            />
            <LineCard
              title={t('overview.disk')}
              data={charts.disk}
              example={example}
              x="time"
              formatX={clock}
              series={[
                { key: 'DiskReadOps', name: t('overview.read') },
                { key: 'DiskWriteOps', name: t('overview.write') },
              ]}
            />
          </div>
        )}
      </div>
    </Card>
  );
}

export default function Overview() {
  return (
    <div className="mx-auto max-w-[95rem] space-y-9 px-4 py-9 sm:px-8">
      <Hero />
      <Workflow />
      <InfrastructureCard />
    </div>
  );
}
