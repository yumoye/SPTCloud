import { useEffect, useRef, useState } from 'react';
import { FormProvider, useForm } from 'react-hook-form';
import { type GpuStatus, type LossKey, type LossRow, type Step, type TrainingParameters, api } from '../api';
import { ExampleBadge, ExampleNote, isOff } from '../components/Example';
import { LineCard, MetricCard, compact, exportPng } from '../components/charts';
import { Batch } from '../components/Batch';
import { Page } from '../components/Page';
import { JobProblem, LoadError, StateBadge } from '../components/Status';
import { Badge } from '../components/ui/badge';
import { Button } from '../components/ui/button';
import { Card, Group, Skeleton } from '../components/ui/card';
import { Confirm } from '../components/ui/confirm';
import { NumberField, SelectField, SwitchField, TextField } from '../components/ui/form';
import { exampleGpuHistory, exampleLosses } from '../examples';
import { usePolling } from '../hooks/usePolling';
import { useStop } from '../hooks/useStop';
import { useSubmit } from '../hooks/useSubmit';
import { t } from '../i18n';
import { TaskButton } from '../instance';

const PATHS = ['training_data_path', 'path_saved_model', 'save_model_name'] as const;
const NUMBERS = [
  'momentum',
  'learning_rate',
  'batch_size',
  'image_size',
  'number_of_frame',
  'num_queries',
] as const;
const FRACTIONS: ReadonlySet<string> = new Set(['momentum', 'learning_rate']);
const OPTIMIZERS = ['AdamW', 'Adam', 'SGD'].map((value) => ({ value, label: value }));
const LOSSES: LossKey[] = ['loss', 'cls_loss', 'coor_loss', 'hurst_loss', 'diff_loss'];
const SPLITS = ['train', 'val'] as const;

const POLL = 30_000;
const HISTORY = 40;
const MIB_PER_GIB = 1024;

function GpuCard() {
  const [history, setHistory] = useState<GpuStatus[]>([]);
  const { data, error, reload } = usePolling(api.gpu, POLL, (reading) =>
    setHistory((old) => [...old, reading].slice(-HISTORY)),
  );

  // The demonstration has no past readings to wait for.
  useEffect(() => {
    if (!__DEMO__) return;
    Promise.all(Array.from({ length: HISTORY }, () => api.gpu())).then(setHistory);
  }, []);

  // Without a reading, an example shows what will be here. Old readings of a server that is off
  // would look like live ones.
  const example = isOff(error) || (data ? !data.gpus.length : !!error);
  const shown = example ? exampleGpuHistory : history;
  const gpu = example ? shown.at(-1)?.gpus[0] : data?.gpus[0];
  const curve = (read: (gpu: GpuStatus['gpus'][number]) => number | null) =>
    shown.map(({ time, gpus }) => ({ time, value: gpus[0] ? read(gpus[0]) : null }));
  const gib = (mib: number | null) => (mib === null ? null : mib / MIB_PER_GIB);

  return (
    <Card
      title={t('training.gpu')}
      extra={
        example ? (
          <ExampleBadge />
        ) : (
          <>
            {gpu && <Badge tone="blue">{gpu.name}</Badge>}
            <Badge>{['AWS EC2', data?.instance_type].filter(Boolean).join(' ')}</Badge>
          </>
        )
      }
    >
      <div className="space-y-4">
        {error && !isOff(error) && <LoadError error={error} onRetry={reload} />}
        {!data && !error && <Skeleton className="h-80" />}
        {example && <ExampleNote>{t('example.gpu')}</ExampleNote>}
        {gpu && (
          <div className="grid gap-4 sm:grid-cols-2">
            <MetricCard
              title={t('training.utilization')}
              value={gpu.utilization}
              unit="%"
              max={100}
              history={curve((g) => g.utilization)}
            />
            <MetricCard
              title={t('training.memory')}
              value={gib(gpu.memory_used)}
              unit="GiB"
              digits={1}
              max={gib(gpu.memory_total)}
              history={curve((g) => gib(g.memory_used))}
            />
            <MetricCard
              title={t('training.temperature')}
              value={gpu.temperature}
              unit="°C"
              max={100}
              bar={false}
              history={curve((g) => g.temperature)}
            />
            <MetricCard
              title={t('training.power')}
              value={gpu.power}
              unit="W"
              max={gpu.power_limit}
              history={curve((g) => g.power)}
            />
          </div>
        )}
      </div>
    </Card>
  );
}

function LossTable({ rows, keys }: { rows: LossRow[]; keys: LossKey[] }) {
  const head = 'border-b border-slate-200 bg-slate-50 px-4 font-semibold whitespace-nowrap';
  return (
    <div className="max-h-[40rem] overflow-auto rounded-xl border border-slate-200" tabIndex={0}>
      <table className="w-full border-separate border-spacing-0 text-right text-sm tabular-nums">
        <thead className="sticky top-0 text-slate-600">
          <tr>
            <th rowSpan={2} className={`${head} text-left`}>
              {t('training.epoch')}
            </th>
            {keys.map((key) => (
              <th key={key} colSpan={2} className={`${head} h-10`}>
                {t(`training.${key}`)}
              </th>
            ))}
          </tr>
          <tr>
            {keys.flatMap((key) =>
              SPLITS.map((split) => (
                <th key={`${split}_${key}`} className={`${head} h-9 font-medium`}>
                  {t(`training.${split}`)}
                </th>
              )),
            )}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.epoch} className="hover:bg-blue-50/60">
              <td className="border-b border-slate-100 px-4 py-2.5 text-left font-semibold">
                {row.epoch}
              </td>
              {keys.flatMap((key) =>
                SPLITS.map((split) => {
                  const value = row[`${split}_${key}`];
                  return (
                    <td key={`${split}_${key}`} className="border-b border-slate-100 px-4">
                      {value === undefined ? '–' : compact(value)}
                    </td>
                  );
                }),
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function LossCard() {
  const { data, error, reload } = usePolling(api.losses, POLL);
  const [asTable, setAsTable] = useState(false);
  const board = useRef<HTMLDivElement>(null);
  const example = data ? !data.length : !!error;
  const rows = example ? exampleLosses : data;
  // A training script may print only some of the losses.
  const reported = LOSSES.filter((key) =>
    rows?.some((row) => SPLITS.some((split) => row[`${split}_${key}`] !== undefined)),
  );

  return (
    <Card
      className="grow"
      title={t('training.losses')}
      extra={
        <>
          {example && <ExampleBadge />}
          <Button size="sm" disabled={!rows} onClick={() => setAsTable(!asTable)}>
            {t(asTable ? 'training.chart' : 'training.table')}
          </Button>
          <Button
            size="sm"
            disabled={!rows || asTable || example}
            onClick={() => board.current && exportPng(board.current, 'training_losses')}
          >
            {t('training.export')}
          </Button>
        </>
      }
    >
      <div className="flex grow flex-col gap-4">
        {error && !isOff(error) && <LoadError error={error} onRetry={reload} />}
        {!data && !error && <Skeleton className="h-80" />}
        {example && <ExampleNote>{t('example.losses')}</ExampleNote>}
        {rows && asTable && <LossTable rows={rows} keys={reported} />}
        {rows && !asTable && (
          <div ref={board} className="grid gap-4 sm:grid-cols-2">
            {reported.map((key, i) => (
              <div key={key} className={i === 0 ? 'min-w-0 sm:col-span-2' : 'min-w-0'}>
                <LineCard
                  title={t(`training.${key}`)}
                  data={rows}
                  example={example}
                  x="epoch"
                  xLabel={t('training.epoch')}
                  height={i === 0 ? 260 : 200}
                  series={SPLITS.map((split) => ({
                    key: `${split}_${key}`,
                    name: t(`training.${split}`),
                  }))}
                />
              </div>
            ))}
          </div>
        )}
      </div>
    </Card>
  );
}

function Workspace({ defaults }: { defaults: TrainingParameters }) {
  const form = useForm<TrainingParameters>({ defaultValues: defaults });
  const { submit, pending } = useSubmit(form);
  const job = usePolling(() => api.status('training'), POLL);
  const { stop, stopping } = useStop('training', t('training.stopped'), job.reload);

  const start = async () => {
    await submit('start', (values) => api.startStep('training', values), t('training.started'));
    job.reload();
  };
  const save = () =>
    submit('save', (values) => api.saveParameters('training', values), t('common.submitted'));
  const submitTask = (step: Step) =>
    submit('batch', (values) => api.submitTask(step, values), t('batch.submitted'));

  return (
    <FormProvider {...form}>
      <div className="grid gap-6 lg:grid-cols-[5fr_7fr]">
        <div className="min-w-0">
          <Card title={t('training.configuration')} extra={<StateBadge state={job.data?.state} />}>
            <div className="mb-6 empty:hidden">
              <JobProblem name="training" job={job} />
            </div>
            <div className="mb-6 grid gap-5">
              {PATHS.map((name) => (
                <TextField<TrainingParameters>
                  key={name}
                  name={name}
                  label={t(`training.${name}`)}
                />
              ))}
            </div>
            <div className="border-t border-slate-100 pt-5">
              <Group title={t('training.group.model')}>
                {NUMBERS.map((name) => (
                  <NumberField<TrainingParameters>
                    key={name}
                    name={name}
                    label={t(`training.${name}`)}
                    min={0}
                    integer={!FRACTIONS.has(name)}
                  />
                ))}
                <SelectField<TrainingParameters>
                  name="optimizer"
                  label={t('training.optimizer')}
                  options={OPTIMIZERS}
                />
                <SwitchField<TrainingParameters> name="use_gpu" label={t('training.use_gpu')} />
              </Group>
            </div>
            <div className="mt-7 flex flex-wrap gap-3">
              <TaskButton
                variant="primary"
                loading={pending === 'start'}
                disabled={job.data?.state === 'running'}
                onClick={start}
              >
                {t('training.start')}
              </TaskButton>
              <TaskButton loading={pending === 'save'} onClick={save}>
                {t('common.submit')}
              </TaskButton>
              <Confirm title={t('training.stopConfirm')} action={t('common.stop')} onConfirm={stop}>
                <TaskButton variant="danger" loading={stopping}>
                  {t('training.stop')}
                </TaskButton>
              </Confirm>
            </div>
            <Batch steps={['training']} submit={submitTask} />
          </Card>
        </div>
        <div className="flex min-w-0 flex-col gap-6">
          <GpuCard />
          <LossCard />
        </div>
      </div>
    </FormProvider>
  );
}

export default function Training() {
  const { data, error, reload } = usePolling(api.defaults);
  return (
    <Page title={t('training.title')} description={t('training.description')}>
      {data && <Workspace defaults={data.training} />}
      {!data && error && <LoadError error={error} onRetry={reload} />}
      {!data && !error && <Skeleton className="h-96" />}
    </Page>
  );
}
