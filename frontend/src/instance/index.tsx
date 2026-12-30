import { createContext, useContext, useMemo, useState, type ReactNode } from 'react';
import { toast } from 'sonner';
import { api, type InstanceState } from '../api';
import { useSession } from '../auth';
import { Alert } from '../components/ui/alert';
import { Button, type ButtonProps } from '../components/ui/button';
import { Tooltip } from '../components/ui/tooltip';
import { usePolling } from '../hooks/usePolling';
import { t } from '../i18n';

const POLL = 30_000;

interface Instance {
  /** undefined until the server has answered, and when it cannot tell */
  state: InstanceState | undefined;
  starting: boolean;
  start: () => Promise<void>;
}

const Context = createContext<Instance | null>(null);

/** Follows the GPU server for all pages. */
export function InstanceProvider({ children }: { children: ReactNode }) {
  const { data, reload } = usePolling(api.instance, POLL);
  const [starting, setStarting] = useState(false);
  const state = data?.state;
  const value = useMemo(
    () => ({
      state,
      starting,
      start: async () => {
        setStarting(true);
        try {
          await api.startInstance();
        } catch (error) {
          toast.error((error as Error).message);
        } finally {
          setStarting(false);
          reload();
        }
      },
    }),
    [state, starting, reload],
  );
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function useInstance() {
  const value = useContext(Context);
  if (!value) throw new Error('useInstance needs an InstanceProvider');
  return value;
}

export function StartInstance(props: ButtonProps) {
  const { user } = useSession();
  const { state, starting, start } = useInstance();
  if (state !== 'stopped' || !user?.canRun) return null;
  return (
    <Button variant="primary" loading={starting} onClick={start} {...props}>
      {t('instance.start')}
    </Button>
  );
}

/** Says above a page why its tasks cannot start at the moment. */
export function TaskNotice() {
  const { user } = useSession();
  const { state } = useInstance();
  if (!user?.canRun) {
    return (
      <Alert tone="info" title={t('access.title')}>
        {t('access.text')}
      </Alert>
    );
  }
  if (state === 'stopped' || state === 'pending' || state === 'stopping') {
    return (
      <Alert
        tone={state === 'pending' ? 'info' : 'warning'}
        title={t(`instance.${state}.title`)}
        action={<StartInstance />}
      >
        {t(`instance.${state}.text`)}
      </Alert>
    );
  }
  return null;
}

interface TaskButtonProps extends ButtonProps {
  /** false for tasks that do not use the GPU server */
  needsServer?: boolean;
}

/** A button that starts or stops a task. It explains itself when it cannot be used. */
export function TaskButton({ disabled, needsServer = true, ...props }: TaskButtonProps) {
  const { user } = useSession();
  const { state } = useInstance();
  const off = needsServer && state !== undefined && state !== 'running' && state !== 'unknown';
  const reason = !user?.canRun ? t('access.title') : off ? t('instance.needed') : undefined;
  if (!reason) return <Button disabled={disabled} {...props} />;
  return (
    <Tooltip text={reason}>
      {/* A disabled button receives neither hover nor focus. */}
      <span tabIndex={0} className="inline-flex rounded-xl">
        <Button disabled {...props} />
      </span>
    </Tooltip>
  );
}
