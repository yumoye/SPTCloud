/**
 * What the pages show until there are results of the user, always marked as an example. The files
 * belong to the website, so they need neither the GPU server nor the database.
 *
 * The images and videos of the simulation come from its program with the default parameters, see
 * scripts/make_demo_media.sh. The training, the GPU readings and the predictions are real results of
 * SPTnet. Only the curves of the infrastructure are made up.
 */
import type { GpuStatus, Infrastructure, LossKey, LossRow, PreviewFile } from '../api/types';
import poster_1 from './media/result_1.jpg';
import poster_2 from './media/result_2.jpg';
import poster_3 from './media/result_3.jpg';
import poster_4 from './media/result_4.jpg';
import psf_clean from './media/psf_clean.png';
import psf_noise from './media/psf_noise.png';
import pupil_mag from './media/pupil_mag.png';
import pupil_phase from './media/pupil_phase.png';
import result_1 from './media/result_1.mp4';
import result_2 from './media/result_2.mp4';
import result_3 from './media/result_3.mp4';
import result_4 from './media/result_4.mp4';
import video_1 from './media/video_1.mp4';
import video_2 from './media/video_2.mp4';
import { epochs, readings } from './training';

export const exampleImages: Record<PreviewFile, string> = {
  psf_clean,
  psf_noise,
  pupil_mag,
  pupil_phase,
  video: video_1,
};

export const exampleVideos = [video_1, video_2];
export const exampleShape = { videos: 2, frames: 30, height: 64, width: 64 };

/**
 * The first four videos of the test data of SPTnet, with the tracks that its pretrained example
 * model found, and the true ones in red. See media/NOTICE. Particles come and go, and the first
 * frame can be empty, so the poster is a later frame of the video.
 */
export const exampleResults = [
  { url: result_1, poster: poster_1 },
  { url: result_2, poster: poster_2 },
  { url: result_3, poster: poster_3 },
  { url: result_4, poster: poster_4 },
];

export const exampleLosses: LossRow[] = epochs.loss.map((_, i) => {
  const row: LossRow = { epoch: i + 1 };
  (Object.keys(epochs) as LossKey[]).forEach((key) => {
    [row[`train_${key}`], row[`val_${key}`]] = epochs[key][i]!;
  });
  return row;
});

export const exampleGpu = (i: number): GpuStatus => {
  const [utilization, memory_used, temperature, power] = readings[i % readings.length]!;
  return {
    time: new Date(Date.UTC(2026, 0, 1) + i * 100_000).toISOString(),
    instance_type: null,
    gpus: [
      {
        index: 0,
        name: 'NVIDIA L40S',
        utilization,
        memory_used,
        memory_total: 46_068,
        temperature,
        power,
        power_limit: null,
      },
    ],
  };
};
export const exampleGpuHistory = readings.map((_, i) => exampleGpu(i));

/** Small, repeatable variation, so that every screenshot looks the same. */
const wave = (i: number, seed: number) =>
  Math.sin(i * 1.7 + seed) * 0.6 + Math.sin(i * 0.61 + seed * 2.3) * 0.4;

const series = (base: number, seed: number) =>
  Array.from({ length: 96 }, (_, i) => ({
    time: new Date(Date.UTC(2026, 0, 1) + i * 300_000).toISOString(),
    value: base * (1 + wave(i / 3, seed) * 0.25),
  }));
export const exampleInfrastructure: Infrastructure = {
  instance_state: 'running',
  metrics: {
    CPUUtilization: series(42, 1),
    NetworkIn: series(3.1e6, 2),
    NetworkOut: series(1.2e6, 3),
    DiskReadOps: series(900, 4),
    DiskWriteOps: series(380, 5),
  },
};
