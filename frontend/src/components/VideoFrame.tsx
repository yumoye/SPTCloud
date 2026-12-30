import { type ReactNode, useEffect, useState } from 'react';
import { t } from '../i18n';
import { Button } from './ui/button';
import { Spinner } from './ui/spinner';

/** The dark square where an image or a video will appear. */
export const Frame = ({ children }: { children: ReactNode }) => (
  <div className="flex aspect-square w-full flex-col items-center justify-center gap-4 rounded-xl bg-radial-[at_50%_35%] from-[#1a3264] to-navy p-6 text-center text-[0.9375rem] text-blue-100/80">
    {children}
  </div>
);

interface VideoFrameProps {
  /** Returns the address of the video. A new `id` loads a new video. */
  load: () => Promise<string>;
  id: string;
  /** An image to show until the video plays */
  poster?: string;
}

/** A square video that loads on its own, with a retry when that fails. */
export function VideoFrame({ load, id, poster }: VideoFrameProps) {
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<{ url?: string; error?: string }>({});

  useEffect(() => {
    let active = true;
    setState({});
    load().then(
      (url) => active && setState({ url }),
      (error: Error) => active && setState({ error: error.message }),
    );
    return () => {
      active = false;
    };
    // `load` is a new function on every render; `id` says when the video really changes.
  }, [id, attempt]);

  if (state.error) {
    return (
      <Frame>
        <p className="text-red-200">{state.error}</p>
        <Button variant="glass" size="sm" onClick={() => setAttempt((n) => n + 1)}>
          {t('app.retry')}
        </Button>
      </Frame>
    );
  }
  if (!state.url) {
    return (
      <Frame>
        <Spinner />
        {t('common.rendering')}
      </Frame>
    );
  }
  return (
    <video
      className="pixels"
      src={state.url}
      poster={poster}
      controls
      loop
      muted
      playsInline
      onError={() => setState({ error: t('common.videoFailed') })}
    />
  );
}
