import { useEffect, useRef } from 'react';
import { FormProvider, useForm } from 'react-hook-form';
import { type RemoteFile, type Step, type TrainingParameters, api } from '../api';
import { ExampleBadge, ExampleNote, isOff } from '../components/Example';
import { Batch } from '../components/Batch';
import { Page } from '../components/Page';
import { JobProblem, LoadError, StateBadge } from '../components/Status';
import { VideoFrame } from '../components/VideoFrame';
import { Card, Skeleton } from '../components/ui/card';
import { NumberField, SelectField } from '../components/ui/form';
import { exampleResults } from '../examples';
import { usePolling } from '../hooks/usePolling';
import { useSubmit } from '../hooks/useSubmit';
import { type MessageId, t } from '../i18n';
import { TaskButton } from '../instance';

const FILE_FIELDS = [
  ['trained_model_path', 'models'],
  ['test_data_path', 'testing'],
  ['test_data_file', 'testing'],
  ['inference_output_file', 'inference'],
] as const;

const POLL = 30_000;
/** A training may leave a new model behind at any time. */
const POLL_FILES = 60_000;

function ResultsCard({ version }: { version: number }) {
  const { data, error, reload } = usePolling(api.results);
  useEffect(() => {
    if (version) reload();
  }, [version, reload]);
  const example = data ? !data.length : !!error;
  return (
    <Card title={t('inference.results')} extra={example && <ExampleBadge />}>
      <div className="flex grow flex-col gap-4">
        {error && !isOff(error) && <LoadError error={error} onRetry={reload} />}
        {!data && !error && <Skeleton />}
        {example && <ExampleNote>{t('example.results')}</ExampleNote>}
        <div className="grid gap-6 empty:hidden sm:grid-cols-2">
          {example &&
            exampleResults.map(({ url, poster }) => (
              <VideoFrame key={url} id={url} poster={poster} load={async () => url} />
            ))}
          {/* Newest first. Each video is rendered on request, so do not ask for all of them. */}
          {data?.slice(0, 6).map((file) => (
            <VideoFrame
              key={file.name}
              id={`${file.name}/${file.modified}`}
              load={() => api.resultVideo(file)}
            />
          ))}
        </div>
      </div>
    </Card>
  );
}

const loadFiles = async () => {
  const [models, testing, inference] = await Promise.all([
    api.files('models'),
    api.files('testing'),
    api.files('inference'),
  ]);
  return { models, testing, inference };
};

const fileOptions = (list: RemoteFile[] | undefined, current: string) => {
  const options = (list ?? []).map(({ name, path }) => ({
    value: path,
    label: name.replace(/\.(pth|pt|ckpt)$/i, ''),
  }));
  // A default file that does not exist is shown too, because the server will complain about it.
  if (current && !options.some(({ value }) => value === current)) {
    options.unshift({ value: current, label: current.split('/').pop() || current });
  }
  return options;
};

// Inference reads only the files. The other values belong to the training, and keep their defaults.
function Workspace({ defaults }: { defaults: TrainingParameters }) {
  const form = useForm<TrainingParameters>({ defaultValues: defaults });
  const { submit, pending } = useSubmit(form);
  const files = usePolling(loadFiles, POLL_FILES);
  const inference = usePolling(() => api.status('inference'), POLL);
  const visualization = usePolling(() => api.status('visualization'), POLL);
  const chosen = form.watch(FILE_FIELDS.map(([field]) => field));

  // Select the newest file of each kind, and follow new files unless the user chose another one.
  const selected = useRef<Partial<TrainingParameters>>({});
  useEffect(() => {
    if (!files.data) return;
    for (const [field, kind] of FILE_FIELDS) {
      const newest = files.data[kind][0]?.path;
      const current = form.getValues(field);
      if (newest && (!current || current === selected.current[field])) {
        form.setValue(field, newest);
        selected.current[field] = newest;
      }
    }
  }, [files.data, form]);

  // A finished task leaves new files behind.
  const finished = [inference, visualization].filter(
    ({ data }) => data?.state === 'finished',
  ).length;
  useEffect(() => {
    if (finished) files.reload();
  }, [finished, files.reload]);

  const start = async (step: 'inference' | 'visualization', done: MessageId) => {
    await submit(step, (values) => api.startStep(step, values), t(done));
    ({ inference, visualization })[step].reload();
  };
  const save = () =>
    submit(
      'save',
      // "training" checks the values only; the files are checked when a task starts.
      (values) => api.saveParameters('training', values),
      t('common.submitted'),
    );
  const submitTask = (step: Step) =>
    submit('batch', (values) => api.submitTask(step, values), t('batch.submitted'));

  return (
    <FormProvider {...form}>
      <div className="grid gap-6 lg:grid-cols-[5fr_7fr]">
        <Card
          title={t('inference.configuration')}
          extra={
            <StateBadge
              state={visualization.data?.state === 'running' ? 'running' : inference.data?.state}
            />
          }
        >
          <div className="mb-6 space-y-4 empty:hidden">
            <JobProblem name="inference" job={inference} />
            <JobProblem name="visualization" job={visualization} />
            {files.error && !isOff(files.error) && (
              <LoadError error={files.error} onRetry={files.reload} />
            )}
          </div>
          <div className="grid gap-5">
            {FILE_FIELDS.map(([name, kind], i) => (
              <SelectField<TrainingParameters>
                key={name}
                name={name}
                label={t(`inference.${name}`)}
                options={fileOptions(files.data?.[kind], String(chosen[i] ?? ''))}
                placeholder={t('inference.noFile')}
              />
            ))}
            <NumberField<TrainingParameters>
              name="number_of_test_videos"
              label={t('inference.number_of_test_videos')}
              min={1}
              integer
            />
          </div>
          <p className="mt-6 text-[0.9375rem] text-muted">{t('inference.submitHint')}</p>
          <div className="mt-4 flex flex-wrap gap-3">
            <TaskButton
              variant="primary"
              loading={pending === 'inference'}
              disabled={inference.data?.state === 'running'}
              onClick={() => start('inference', 'inference.started')}
            >
              {t('inference.start')}
            </TaskButton>
            <TaskButton
              loading={pending === 'visualization'}
              disabled={visualization.data?.state === 'running'}
              onClick={() => start('visualization', 'inference.visualizationStarted')}
            >
              {t('inference.visualize')}
            </TaskButton>
            <TaskButton loading={pending === 'save'} onClick={save}>
              {t('common.submit')}
            </TaskButton>
          </div>
          <Batch steps={['inference', 'visualization']} submit={submitTask} />
        </Card>
        <ResultsCard version={finished} />
      </div>
    </FormProvider>
  );
}

export default function Inference() {
  const { data, error, reload } = usePolling(api.defaults);
  return (
    <Page title={t('inference.title')} description={t('inference.description')}>
      {data && <Workspace defaults={data.training} />}
      {!data && error && <LoadError error={error} onRetry={reload} />}
      {!data && !error && <Skeleton className="h-96" />}
    </Page>
  );
}
