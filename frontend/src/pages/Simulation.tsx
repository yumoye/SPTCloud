import { type ReactNode, useRef, useState } from 'react';
import { FormProvider, useForm, useWatch } from 'react-hook-form';
import { Link } from 'react-router-dom';
import { toast } from 'sonner';
import { type PreviewFile, type SimulationParameters, type Step, api } from '../api';
import { Batch } from '../components/Batch';
import { Page } from '../components/Page';
import { JobProblem, LoadError, StateBadge } from '../components/Status';
import { ExampleBadge } from '../components/Example';
import { Frame } from '../components/VideoFrame';
import { Button } from '../components/ui/button';
import { Card, Group, Skeleton } from '../components/ui/card';
import { Confirm } from '../components/ui/confirm';
import { NumberCell, NumberField, RangeField } from '../components/ui/form';
import { Spinner } from '../components/ui/spinner';
import { usePolling } from '../hooks/usePolling';
import { exampleImages } from '../examples';
import { usePreview } from '../hooks/usePreview';
import { useStop } from '../hooks/useStop';
import { useSubmit } from '../hooks/useSubmit';
import { t } from '../i18n';
import { TaskButton } from '../instance';

const OPTICS = ['NA', 'Lambda', 'RefractiveIndex', 'nMed'] as const;
const PSF = ['OTFscale_SigmaX', 'OTFscale_SigmaY', 'Pixelsize', 'PSFsize'] as const;
const RANGES = ['Photon_Range', 'Bg_Range', 'Perlin_Bg_Range'] as const;
const DATASET = ['Num_file', 'Videos_per_file', 'Frames', 'Image_dims', 'Max_particles'] as const;
const INTEGERS: ReadonlySet<string> = new Set(['PSFsize', ...DATASET]);
const IMAGES = ['psf_clean', 'psf_noise', 'pupil_mag', 'pupil_phase'] as const;

const POLL_JOB = 15_000;

const numberField = (name: (typeof OPTICS | typeof PSF | typeof DATASET)[number]) => (
  <NumberField<SimulationParameters>
    key={name}
    name={name}
    label={t(`simulation.${name}`)}
    min={0}
    integer={INTEGERS.has(name)}
  />
);

/** The number of videos that the simulation will write. */
function Total() {
  const [files, perFile] = useWatch<SimulationParameters, ['Num_file', 'Videos_per_file']>({
    name: ['Num_file', 'Videos_per_file'],
  });
  return (
    <div>
      <p className="text-sm font-semibold text-slate-700">{t('simulation.total')}</p>
      <p className="mt-1.5 text-3xl font-extrabold tracking-tight text-primary tabular-nums">
        {((files ?? 0) * (perFile ?? 0)).toLocaleString('en')}
      </p>
    </div>
  );
}

function Zernike({ count }: { count: number }) {
  return (
    <table className="w-full border-separate border-spacing-y-2.5 text-left">
      <thead className="text-sm text-muted">
        <tr>
          <th className="w-16 font-semibold">{t('simulation.index')}</th>
          <th className="font-semibold">{t('simulation.phase')}</th>
          <th className="pl-4 font-semibold">{t('simulation.magnitude')}</th>
        </tr>
      </thead>
      <tbody>
        {Array.from({ length: count }, (_, i) => (
          <tr key={i}>
            <td className="text-lg font-bold tabular-nums">{i + 1}</td>
            <td>
              <NumberCell<SimulationParameters>
                name={`Zernike_Phase.${i}`}
                label={`${t('simulation.phase')} ${i + 1}`}
              />
            </td>
            <td className="pl-4">
              <NumberCell<SimulationParameters>
                name={`Zernike_Magnitude.${i}`}
                label={`${t('simulation.magnitude')} ${i + 1}`}
              />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Workspace({ defaults }: { defaults: SimulationParameters }) {
  const form = useForm<SimulationParameters>({ defaultValues: defaults });
  const { submit, pending } = useSubmit(form);
  const job = usePolling(() => api.status('simulation'), POLL_JOB);
  const { stop, stopping } = useStop('simulation', t('simulation.stopped'), job.reload);
  const { preview, error: previewError, running, restoring, begin } = usePreview();
  const [archiving, setArchiving] = useState(false);
  const videoCard = useRef<HTMLDivElement>(null);
  // The parameters of the shown preview, to know whether it is still up to date
  const previewed = useRef('');
  const previewing = running || pending === 'preview';

  const runPreview = () =>
    submit('preview', async (values) => {
      previewed.current = JSON.stringify(values);
      begin((await api.startPreview(values)).id);
    });

  const previewVideo = async () => {
    const isCurrent = previewed.current === JSON.stringify(form.getValues());
    const shown = preview?.files.video && (isCurrent || __DEMO__);
    if (!shown && !(await runPreview())) return;
    videoCard.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    videoCard.current?.querySelector('video')?.play();
  };

  const run = async () => {
    await submit('run', api.startSimulation, t('simulation.started'));
    job.reload();
  };

  const submitTask = (step: Step) =>
    submit('batch', (values) => api.submitTask(step, values), t('batch.submitted'));

  const download = async () => {
    if (!preview) return;
    setArchiving(true);
    try {
      const url = URL.createObjectURL(await api.previewArchive(preview.id));
      const link = document.createElement('a');
      link.href = url;
      link.download = 'simulation_preview.zip';
      link.click();
      URL.revokeObjectURL(url);
    } catch (error) {
      toast.error((error as Error).message);
    } finally {
      setArchiving(false);
    }
  };

  // Until the first preview, an example shows what it will look like.
  const example = !running && !restoring && !Object.keys(preview?.files ?? {}).length;
  const tile = (key: PreviewFile, content: (url: string) => ReactNode) => {
    const url = preview?.files[key] ?? (example ? exampleImages[key] : undefined);
    if (url) return content(url);
    return <Frame>{running || restoring ? <Spinner /> : t('simulation.missing')}</Frame>;
  };

  const problem =
    previewError ??
    (preview && ['failed', 'stopped'].includes(preview.state)
      ? new Error(t('simulation.previewFailed'))
      : undefined);

  return (
    <FormProvider {...form}>
      <Card title={t('simulation.execution')} extra={<StateBadge state={job.data?.state} />}>
        <div className="flex flex-wrap items-center gap-x-10 gap-y-5">
          <p className="min-w-60 flex-1 text-[0.9375rem] text-muted">
            {t('simulation.actionHint')}
          </p>
          <div className="flex flex-wrap gap-3">
            <TaskButton
              variant="primary"
              loading={pending === 'run'}
              disabled={job.data?.state === 'running'}
              onClick={run}
            >
              {t('simulation.run')}
            </TaskButton>
            <TaskButton
              loading={pending === 'save'}
              onClick={() =>
                submit(
                  'save',
                  (values) => api.saveParameters('simulation', values),
                  t('common.submitted'),
                )
              }
            >
              {t('common.submit')}
            </TaskButton>
            <Confirm title={t('simulation.stopConfirm')} action={t('common.stop')} onConfirm={stop}>
              <TaskButton variant="danger" loading={stopping}>
                {t('simulation.stop')}
              </TaskButton>
            </Confirm>
            <Button asChild variant="ghost">
              <Link to="/explorer">{t('menu.explorer')}</Link>
            </Button>
            <Button asChild variant="ghost">
              <Link to="/training">{t('overview.module.training')}</Link>
            </Button>
          </div>
        </div>
        <div className="mt-5 empty:hidden">
          <JobProblem name="simulation" job={job} />
        </div>
        <Batch steps={['simulation']} submit={submitTask} />
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="flex min-w-0 flex-col gap-6">
          <Card title={t('simulation.optics')}>
            <Group title={t('simulation.group.optics')}>{OPTICS.map(numberField)}</Group>
            <Group title={t('simulation.group.psf')}>{PSF.map(numberField)}</Group>
            <Group title={t('simulation.group.signal')}>
              {RANGES.map((name) => (
                <RangeField<SimulationParameters>
                  key={name}
                  name={name}
                  label={t(`simulation.${name}`)}
                />
              ))}
            </Group>
          </Card>
          <Card title={t('simulation.zernike')}>
            <Zernike count={defaults.Zernike_Phase.length} />
            <div className="mt-4 flex flex-wrap gap-3">
              <TaskButton variant="primary" onClick={runPreview} loading={previewing}>
                {t('simulation.previewPsf')}
              </TaskButton>
              <TaskButton onClick={previewVideo} disabled={previewing}>
                {t('simulation.previewVideo')}
              </TaskButton>
            </div>
          </Card>
          <Card title={t('simulation.dataset')} className="grow">
            <div className="grid gap-5 sm:grid-cols-2">
              {DATASET.map(numberField)}
              <Total />
            </div>
          </Card>
        </div>

        <div className="flex min-w-0 flex-col gap-6">
          <Card
            title={t('simulation.visualization')}
            extra={
              <>
                {example && <ExampleBadge />}
                <Button
                  size="sm"
                  loading={archiving}
                  disabled={!Object.keys(preview?.files ?? {}).length || __DEMO__}
                  onClick={download}
                >
                  {t('simulation.download')}
                </Button>
              </>
            }
          >
            {problem && (
              <div className="mb-5">
                <LoadError error={problem} onRetry={runPreview} />
              </div>
            )}
            <div className="grid grid-cols-2 gap-5">
              {IMAGES.map((key) => (
                <figure key={key}>
                  {tile(key, (url) => (
                    <img className="pixels" src={url} alt={t(`simulation.${key}`)} />
                  ))}
                  <figcaption className="mt-2.5 text-[0.9375rem] font-semibold">
                    {t(`simulation.${key}`)}
                  </figcaption>
                </figure>
              ))}
            </div>
          </Card>
          <div ref={videoCard} className="flex grow flex-col">
            <Card
              title={t('simulation.video')}
              extra={example && <ExampleBadge />}
              className="grow"
            >
              {tile('video', (url) => (
                <video key={url} className="pixels" src={url} controls loop muted playsInline />
              ))}
            </Card>
          </div>
        </div>
      </div>
    </FormProvider>
  );
}

export default function Simulation() {
  const { data, error, reload } = usePolling(api.defaults);
  return (
    <Page title={t('simulation.title')} description={t('simulation.description')}>
      {data && <Workspace defaults={data.simulation} />}
      {!data && error && <LoadError error={error} onRetry={reload} />}
      {!data && !error && <Skeleton className="h-96" />}
    </Page>
  );
}
