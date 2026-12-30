import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError } from '../api';

/** How soon to ask again while the GPU server is off or starting */
const RETRY = 15_000;

export interface Polled<T> {
  data: T | undefined;
  error: Error | undefined;
  loading: boolean;
  reload: () => void;
}

/**
 * Loads data now, and again `interval` ms after each answer. Polling pauses while the browser tab
 * is hidden, because every request runs a command on the compute instance. While that instance is
 * off, every load is repeated, so that the page fills itself once it is up.
 */
export function usePolling<T>(
  load: () => Promise<T>,
  interval?: number,
  onData?: (data: T) => void,
): Polled<T> {
  const [state, setState] = useState<{ data?: T; error?: Error }>({});
  const [loading, setLoading] = useState(true);
  const latest = useRef({ load, onData });
  latest.current = { load, onData };
  const run = useRef<() => void>(() => undefined);

  useEffect(() => {
    let active = true;
    let timer: number | undefined;
    let busy = false;
    let off = false;

    const tick = async () => {
      window.clearTimeout(timer);
      if (busy) return;
      busy = true;
      setLoading(true);
      try {
        const data = await latest.current.load();
        off = false;
        if (!active) return;
        setState({ data });
        latest.current.onData?.(data);
      } catch (error) {
        off = error instanceof ApiError && error.code === 'instance_off';
        // The last good data stays visible next to the error.
        if (active) setState((old) => ({ ...old, error: error as Error }));
      } finally {
        busy = false;
        if (active) {
          setLoading(false);
          const wait = off ? RETRY : interval;
          if (wait && !document.hidden) timer = window.setTimeout(tick, wait);
        }
      }
    };
    const onVisible = () => {
      if ((interval || off) && !document.hidden) tick();
    };
    run.current = tick;
    tick();
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      active = false;
      window.clearTimeout(timer);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, [interval]);

  const reload = useCallback(() => run.current(), []);
  return { ...state, data: state.data, error: state.error, loading, reload };
}
