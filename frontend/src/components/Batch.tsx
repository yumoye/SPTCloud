import { useState } from 'react';
import { type Step, api } from '../api';
import { useSession } from '../auth';
import { usePolling } from '../hooks/usePolling';
import { t } from '../i18n';
import { TaskButton } from '../instance';
import { LoadError, StateBadge } from './Status';

const POLL = 15_000;
const SHOWN = 5;

const time = (text: string) =>
  new Date(text).toLocaleString('en', { dateStyle: 'medium', timeStyle: 'short' });

interface BatchProps {
  steps: Step[];
  /** Sends the values of the form. Reports a problem itself and returns whether it worked. */
  submit: (step: Step) => Promise<boolean>;
}

function Tasks({ steps, submit }: BatchProps) {
  const [pending, setPending] = useState<Step>();
  const { data, error, reload } = usePolling(api.tasks, POLL);
  const tasks = data?.filter(({ task_type }) => steps.includes(task_type)).slice(0, SHOWN);

  const start = async (step: Step) => {
    setPending(step);
    if (await submit(step)) reload();
    setPending(undefined);
  };

  return (
    <section aria-label={t('batch.title')} className="mt-7 border-t border-slate-100 pt-5">
      <h3 className="text-xs font-bold tracking-[0.09em] text-primary uppercase">
        {t('batch.title')}
      </h3>
      <p className="mt-2 text-[0.9375rem] text-muted">{t('batch.hint')}</p>
      <div className="mt-4 flex flex-wrap gap-3">
        {steps.map((step) => (
          <TaskButton
            key={step}
            needsServer={false}
            loading={pending === step}
            disabled={!!pending}
            onClick={() => start(step)}
          >
            {t(`batch.${step}`)}
          </TaskButton>
        ))}
      </div>
      {error && (
        <div className="mt-4">
          <LoadError error={error} onRetry={reload} />
        </div>
      )}
      {!!tasks?.length && (
        <ul className="mt-4 divide-y divide-slate-100 text-[0.9375rem]">
          {tasks.map((task) => (
            <li key={task.task_id} className="flex items-center justify-between gap-4 py-2.5">
              <span className="min-w-0">
                <span className="font-semibold">{t(`overview.module.${task.task_type}`)}</span>{' '}
                <span className="text-muted">{time(task.created_time)}</span>
                {task.status === 'failed' && task.reason && (
                  <span className="block break-words text-red-700">{task.reason}</span>
                )}
              </span>
              <StateBadge state={task.status} />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** Submits tasks to AWS Batch and lists them. Shows nothing in a deployment without AWS Batch. */
export function Batch(props: BatchProps) {
  const { user } = useSession();
  return user?.batch ? <Tasks {...props} /> : null;
}
