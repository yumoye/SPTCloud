import { useEffect, useState } from 'react';
import { type JobName, type JobStatus, type TaskState, api } from '../api';
import type { Polled } from '../hooks/usePolling';
import { t } from '../i18n';
import { isOff } from './Example';
import { Alert } from './ui/alert';
import { Badge, type Tone } from './ui/badge';
import { Button } from './ui/button';
import { Empty } from './ui/card';

const TONES: Record<TaskState, Tone> = {
  queued: 'neutral',
  idle: 'neutral',
  running: 'blue',
  finished: 'green',
  failed: 'red',
  stopped: 'amber',
};

export function StateBadge({ state }: { state: TaskState | undefined }) {
  if (!state) return null;
  return <Badge tone={TONES[state]}>{t(`state.${state}`)}</Badge>;
}

export function LoadError({ error, onRetry }: { error: Error; onRetry: () => void }) {
  // Not a failure: the notice above the page says how to start the server.
  if (isOff(error)) {
    return <Empty>{t('instance.waiting')}</Empty>;
  }
  return (
    <Alert
      tone="warning"
      title={t('app.loadError')}
      action={
        <Button size="sm" onClick={onRetry}>
          {t('app.retry')}
        </Button>
      }
    >
      {error.message}
    </Alert>
  );
}

/** Says that a task has failed, with the last line that its program printed. */
export function JobProblem({ name, job }: { name: JobName; job: Polled<JobStatus> }) {
  const failed = job.data?.state === 'failed';
  const [reason, setReason] = useState<string>();
  useEffect(() => {
    if (!failed) return undefined;
    let active = true;
    api.log(name, 20).then(
      (log) => active && setReason(log.trim().split('\n').pop()?.trim().slice(0, 300)),
      () => undefined, // The notice helps without the reason too.
    );
    return () => {
      active = false;
      setReason(undefined);
    };
  }, [name, failed]);

  if (isOff(job.error)) return null; // The notice above the page says it already.
  if (job.error) return <LoadError error={job.error} onRetry={job.reload} />;
  if (!failed) return null;
  return (
    <Alert tone="error" title={t(`failed.${name}`)}>
      {reason}
    </Alert>
  );
}
