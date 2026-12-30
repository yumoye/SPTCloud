import { useEffect, useRef } from 'react';
import { cn } from '../lib/utils';

const SIZE = 64; // pixels of the simulated camera, as in the training videos
const FRAMES = 90;
const FRAME_MS = 90;
const COLORS = ['#5eead4', '#fbbf24', '#f472b6', '#7dd3fc', '#c4b5fd'];
/** Hurst exponent, step size in pixels, and start of each particle */
const PARTICLES = [
  { H: 0.75, step: 0.5, x: 14, y: 18 },
  { H: 0.5, step: 0.75, x: 45, y: 15 },
  { H: 0.25, step: 0.9, x: 33, y: 36 },
  { H: 0.6, step: 0.55, x: 17, y: 48 },
  { H: 0.4, step: 0.8, x: 50, y: 47 },
];

/** Mulberry32. A fixed seed gives every visitor the same video. */
function randomNumbers(seed: number) {
  let state = seed;
  const uniform = () => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  const normal = () => Math.sqrt(-2 * Math.log(1 - uniform())) * Math.cos(2 * Math.PI * uniform());
  return normal;
}

/** Fractional Brownian motion: the Cholesky factor of its covariance times white noise. */
export function fractionalMotion(H: number, frames: number, normal: () => number): number[] {
  const factor: number[][] = [];
  for (let i = 0; i < frames; i++) {
    const row: number[] = [];
    for (let j = 0; j <= i; j++) {
      const [s, t] = [i + 1, j + 1];
      let value = (s ** (2 * H) + t ** (2 * H) - Math.abs(s - t) ** (2 * H)) / 2;
      for (let k = 0; k < j; k++) value -= row[k]! * (i === j ? row[k]! : factor[j]![k]!);
      row.push(i === j ? Math.sqrt(value) : value / factor[j]![j]!);
    }
    factor.push(row);
  }
  const noise = Array.from({ length: frames }, normal);
  return factor.map((row) => row.reduce((sum, value, k) => sum + value * noise[k]!, 0));
}

/** Keeps a particle in view: it bounces off the edges. */
const reflect = (value: number) => {
  const [low, span] = [5, SIZE - 10];
  const folded = (((value - low) % (2 * span)) + 2 * span) % (2 * span);
  return low + (folded > span ? 2 * span - folded : folded);
};

/** A small simulated microscope video of particles, with their tracks. */
export function Tracks({ label, className }: { label: string; className?: string }) {
  const canvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const context = canvas.current?.getContext('2d');
    if (!canvas.current || !context) return undefined;
    const scale = 12;
    canvas.current.width = canvas.current.height = SIZE * scale;

    const normal = randomNumbers(11);
    const tracks = PARTICLES.map(({ H, step, x, y }) => {
      const [dx, dy] = [0, 1].map(() => fractionalMotion(H, FRAMES, normal));
      return dx!.map((value, t) => [reflect(x + value * step), reflect(y + dy![t]! * step)]);
    });
    const camera = document.createElement('canvas');
    camera.width = camera.height = SIZE;
    const sensor = camera.getContext('2d')!;
    const image = sensor.createImageData(SIZE, SIZE);

    const draw = (t: number) => {
      for (let i = 0; i < SIZE * SIZE; i++) {
        const [x, y] = [i % SIZE, Math.floor(i / SIZE)];
        let signal = 20;
        for (const track of tracks) {
          const [px, py] = track[t] as [number, number];
          signal += 190 * Math.exp(-((x - px) ** 2 + (y - py) ** 2) / 3.4);
        }
        // Close to the Poisson noise of a camera
        const value = signal + normal() * Math.sqrt(signal) * 1.1;
        image.data.set([value * 0.86, value * 0.94, value + 10, 255], i * 4);
      }
      sensor.putImageData(image, 0, 0);
      context.imageSmoothingEnabled = false;
      context.drawImage(camera, 0, 0, SIZE * scale, SIZE * scale);

      context.lineJoin = 'round';
      context.font = '600 22px "Inter Variable", sans-serif';
      context.textAlign = 'center';
      const at = ([x, y]: number[]) => [(x! + 0.5) * scale, (y! + 0.5) * scale] as const;
      context.lineWidth = 3;
      tracks.forEach((track, n) => {
        context.strokeStyle = COLORS[n]!;
        context.beginPath();
        track.slice(Math.max(0, t - 40), t + 1).forEach((point) => context.lineTo(...at(point)));
        context.stroke();
        context.beginPath();
        context.arc(...at(track[t]!), 30, 0, 2 * Math.PI);
        context.stroke();
      });
      // The labels come last, with a dark edge, so that no track hides them.
      context.lineWidth = 8;
      context.strokeStyle = '#0b1120';
      tracks.forEach((track, n) => {
        const [x, y] = at(track[t]!);
        const label = `H = ${PARTICLES[n]!.H.toFixed(2)}`;
        const height = y > 80 ? y - 42 : y + 58;
        context.fillStyle = COLORS[n]!;
        context.strokeText(label, x, height);
        context.fillText(label, x, height);
      });
    };

    let t = 40;
    draw(t);
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    const timer = window.setInterval(() => {
      if (document.hidden) return;
      t = (t + 1) % FRAMES;
      draw(t);
    }, FRAME_MS);
    return () => window.clearInterval(timer);
  }, []);

  return (
    <canvas
      ref={canvas}
      role="img"
      aria-label={label}
      className={cn(
        'block aspect-square w-full rounded-2xl border border-white/15 bg-[#050b18] shadow-[0_30px_80px_-10px_rgb(0_0_0/0.6)]',
        className,
      )}
    />
  );
}
