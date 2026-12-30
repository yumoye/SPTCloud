import { useState } from 'react';
import { Link } from 'react-router-dom';
import { type DatasetShape, api } from '../api';
import { ExampleBadge } from '../components/Example';
import { Page } from '../components/Page';
import { LoadError } from '../components/Status';
import { VideoFrame } from '../components/VideoFrame';
import { Button } from '../components/ui/button';
import { Card, Empty, Skeleton } from '../components/ui/card';
import { Field } from '../components/ui/form';
import { NumberInput } from '../components/ui/input';
import { Select } from '../components/ui/select';
import { exampleShape, exampleVideos } from '../examples';
import { usePolling } from '../hooks/usePolling';
import { t } from '../i18n';

const DIMENSIONS = ['videos', 'frames', 'height', 'width'] as const;

/** Where the videos come from: a dataset on the GPU server, or the example */
interface Source {
  id: string;
  example?: boolean;
  shape: () => Promise<DatasetShape>;
  /** `index` counts from 0. */
  video: (index: number) => Promise<string>;
}

const EXAMPLE: Source = {
  id: 'example',
  example: true,
  shape: async () => exampleShape,
  video: async (index) => exampleVideos[index]!,
};

function Viewer({ n, source, shape }: { n: number; source: Source; shape: DatasetShape }) {
  const [number, setNumber] = useState(Math.min(n, shape.videos));
  const go = (next: number | null) => {
    if (next && Number.isInteger(next) && next >= 1 && next <= shape.videos) setNumber(next);
  };
  return (
    <Card title={t('explorer.viewer', { n })} extra={source.example && <ExampleBadge />}>
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div className="min-w-40 flex-1">
          <Field label={t('explorer.video', { total: shape.videos.toLocaleString('en') })}>
            <NumberInput integer min={1} max={shape.videos} value={number} onChange={go} />
          </Field>
        </div>
        <Button disabled={number <= 1} onClick={() => go(number - 1)}>
          {t('explorer.previous')}
        </Button>
        <Button disabled={number >= shape.videos} onClick={() => go(number + 1)}>
          {t('explorer.next')}
        </Button>
      </div>
      <VideoFrame id={`${source.id}/${number}`} load={() => source.video(number - 1)} />
      <p className="mt-4 text-[0.9375rem] text-muted">
        {t('explorer.size', { frames: shape.frames, height: shape.height, width: shape.width })}
      </p>
    </Card>
  );
}

function Dataset({ source }: { source: Source }) {
  const { data, error, reload } = usePolling(source.shape);
  if (error && !data) return <LoadError error={error} onRetry={reload} />;
  return (
    <>
      <dl className="grid grid-cols-2 overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-card lg:grid-cols-4">
        {DIMENSIONS.map((key, i) => (
          <div key={key} className="-mr-px -mb-px border-r border-b border-slate-200/80 px-7 py-6">
            <dt className="flex items-center justify-between text-sm font-semibold text-muted">
              {t(`explorer.${key}`)}
              {source.example && i === 0 && <ExampleBadge />}
            </dt>
            <dd className="mt-1 text-4xl font-extrabold tracking-tight tabular-nums">
              {data?.[key].toLocaleString('en') ?? '–'}
            </dd>
          </div>
        ))}
      </dl>
      <div className="grid gap-6 lg:grid-cols-2">
        {[1, 2].map((n) =>
          data ? (
            <Viewer key={n} n={n} source={source} shape={data} />
          ) : (
            <Skeleton key={n} className="h-96" />
          ),
        )}
      </div>
    </>
  );
}

export default function Explorer() {
  const { data: files, error, reload } = usePolling(api.datasets);
  const [name, setName] = useState<string>();
  const file = files?.find((item) => item.name === name) ?? files?.[0];

  const source: Source | undefined = file
    ? {
        id: `${file.name}/${file.modified}`,
        shape: () => api.dataset(file.name),
        video: (index) => api.datasetVideo(file, index),
      }
    : files || error
      ? EXAMPLE
      : undefined;

  return (
    <Page title={t('explorer.title')} description={t('explorer.description')}>
      <Card title={t('explorer.dataset')}>
        {error && <LoadError error={error} onRetry={reload} />}
        {!files && !error && <Skeleton className="h-11" />}
        {files &&
          (files.length ? (
            <Select
              aria-label={t('explorer.select')}
              value={file?.name}
              onChange={setName}
              options={files.map((item) => ({ value: item.name, label: item.name }))}
            />
          ) : (
            <Empty>
              {t('explorer.empty')}
              <Button asChild variant="primary">
                <Link to="/simulation">{t('explorer.goSimulate')}</Link>
              </Button>
            </Empty>
          ))}
      </Card>
      {source && <Dataset key={source.id} source={source} />}
    </Page>
  );
}
