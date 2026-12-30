import { useState } from 'react';
import { toast } from 'sonner';
import { type JobName, api } from '../api';

/** Stops a task and reports the result. */
export function useStop(job: JobName, done: string, after: () => void) {
  const [stopping, setStopping] = useState(false);
  const stop = async () => {
    setStopping(true);
    try {
      await api.stop(job);
      toast.success(done);
    } catch (error) {
      toast.error((error as Error).message);
    } finally {
      setStopping(false);
      after();
    }
  };
  return { stop, stopping };
}
