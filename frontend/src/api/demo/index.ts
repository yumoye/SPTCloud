/**
 * The demonstration build shows the examples of the website as if they were results. The interface
 * labels them as illustrative wherever they appear.
 */
import {
  exampleGpu,
  exampleImages,
  exampleInfrastructure,
  exampleLosses,
  exampleResults,
  exampleVideos,
} from '../../examples';
import type { Api, JobName, JobState, RemoteFile } from '../types';

const ROOT = '/home/ubuntu/deployment_v1/SPTnet_AWS_deployment_v1';
const file = (folder: string, name: string): RemoteFile => ({
  name,
  path: `${ROOT}/${folder}/${name}`,
  size: 0,
  modified: 0,
});

const states: Partial<Record<JobName, JobState>> = {};
const start = async (job: JobName) => void (states[job] = 'running');
let gpuReading = 0;

export const demoApi: Api = {
  defaults: async () => ({
    simulation: {
      NA: 1.49,
      Lambda: 0.69,
      RefractiveIndex: 1.518,
      nMed: 1.33,
      OTFscale_SigmaX: 0.95,
      OTFscale_SigmaY: 0.95,
      Pixelsize: 0.157,
      PSFsize: 128,
      Photon_Range: [300, 10000],
      Bg_Range: [1, 50],
      Perlin_Bg_Range: [1, 50],
      Zernike_Phase: [0, 0, 0],
      Zernike_Magnitude: [1, 0, 0],
      Num_file: 100,
      Videos_per_file: 1000,
      Frames: 30,
      Image_dims: 64,
      Max_particles: 10,
    },
    training: {
      training_data_path: `${ROOT}/trainingdata/`,
      path_saved_model: `${ROOT}/train/trainedmodel/`,
      save_model_name: 'SPTnet_v1',
      momentum: 0.9,
      learning_rate: 0.0001,
      batch_size: 24,
      image_size: 64,
      number_of_frame: 30,
      num_queries: 30,
      optimizer: 'AdamW',
      use_gpu: true,
      trained_model_path: '',
      test_data_path: '',
      test_data_file: '',
      inference_output_file: '',
      number_of_test_videos: 6,
    },
  }),
  me: async () => ({ name: 'Demo', email: '', can_run: true, batch: false }),
  saveParameters: async () => undefined,
  startSimulation: () => start('simulation'),
  startStep: (step) => start(step),
  startPreview: async () => ({ id: 'demo' }),
  preview: async (id) => ({
    id,
    state: 'finished',
    files: exampleImages,
  }),
  previewArchive: async () => {
    throw new Error('Downloads are not available in the demonstration.');
  },
  status: async (job) => ({ state: states[job] ?? 'idle', pid: null, log: null }),
  stop: async (job) => void (states[job] = 'stopped'),
  log: async () =>
    exampleLosses
      .map(
        (row) =>
          `Epoch ${row.epoch}/${exampleLosses.length}  t_loss: ${row.train_loss?.toFixed(4)}  v_loss: ${row.val_loss?.toFixed(4)}`,
      )
      .join('\n'),
  losses: async () => exampleLosses,
  files: async (kind) =>
    ({
      models: [file('train/trainedmodel', 'SPTnet_v1_0627')],
      testing: [file('testingdata', 'training_perlin_30frame_5queries_10.mat')],
      inference: [
        file(
          'train/trainedmodel/inference_results',
          'resulttraining_perlin_30frame_5queries_10.mat',
        ),
      ],
    })[kind],
  datasets: async () => [file('trainingdata', 'example_simulation.mat')],
  dataset: async () => ({ videos: 1000, frames: 30, height: 64, width: 64 }),
  datasetVideo: async (_, index) => exampleVideos[index % 2]!,
  results: async () =>
    exampleResults.map((_, i) =>
      file('train/videos', `resulttraining_perlin_30frame_5queries_10_${i + 1}.avi`),
    ),
  resultVideo: async ({ name }) => exampleResults[Number(name.match(/(\d+)\.avi$/)?.[1]) - 1]!.url,
  gpu: async () => exampleGpu(gpuReading++),
  instance: async () => ({ state: 'running' }),
  startInstance: async () => undefined,
  tasks: async () => [],
  submitTask: async () => undefined,
  infrastructure: async () => exampleInfrastructure,
};
