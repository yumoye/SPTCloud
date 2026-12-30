import { useEffect, useState } from 'react';
import { type Preview, api } from '../api';

const POLL = 3_000;
/** The last preview, so that it is still there after a visit to another page */
const LAST = 'sptcloud-preview';

/** Follows one preview until its program ends. */
export function usePreview() {
  // The demonstration opens with its example, so that the page is not empty.
  const [preview, setPreview] = useState<Preview | undefined>(
    __DEMO__ ? { id: 'demo', state: 'running', files: {} } : undefined,
  );
  const [error, setError] = useState<Error>();
  const [restoring, setRestoring] = useState(!__DEMO__ && !!localStorage.getItem(LAST));
  const id = preview?.id;
  const running = preview?.state === 'running';

  useEffect(() => {
    if (!id || !running) return undefined;
    let active = true;
    let timer: number;
    const tick = async () => {
      try {
        const next = await api.preview(id);
        if (!active) return;
        setError(undefined);
        setPreview(next);
        if (next.state !== 'running') return;
      } catch (reason) {
        if (!active) return;
        setError(reason as Error);
      }
      timer = window.setTimeout(tick, POLL);
    };
    tick();
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [id, running]);

  useEffect(() => {
    const last = localStorage.getItem(LAST);
    if (__DEMO__ || !last) return undefined;
    let active = true;
    api
      .preview(last)
      .then((found) => {
        const useful = found.state === 'running' || Object.keys(found.files).length > 0;
        // The user may have started a new one in the meantime.
        if (active && useful) setPreview((current) => current ?? found);
      })
      .catch(() => undefined) // The example takes its place.
      .finally(() => active && setRestoring(false));
    return () => {
      active = false;
    };
  }, []);

  return {
    preview,
    error,
    running,
    restoring,
    begin: (started: string) => {
      setError(undefined);
      localStorage.setItem(LAST, started);
      setPreview({ id: started, state: 'running', files: {} });
    },
  };
}
