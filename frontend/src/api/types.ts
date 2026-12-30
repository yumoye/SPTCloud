export type Range = [number, number];

/** The keys are those that the SPTnet programs read. */
export interface SimulationParameters {
  NA: number;
  Lambda: number;
  RefractiveIndex: number;
  nMed: number;
  OTFscale_SigmaX: number;
  OTFscale_SigmaY: number;
  Pixelsize: number;
  PSFsize: number;
  Photon_Range: Range;
  Bg_Range: Range;
  Perlin_Bg_Range: Range;
  Zernike_Phase: number[];
  Zernike_Magnitude: number[];
  Num_file: number;
  Videos_per_file: number;
  Frames: number;
  Image_dims: number;
  Max_particles: number;
}

export interface TrainingParameters {
  training_data_path: string;
  path_saved_model: string;
  save_model_name: string;
  momentum: number;
  learning_rate: number;
  batch_size: number;
  image_size: number;
  number_of_frame: number;
  num_queries: number;
  optimizer: 'AdamW' | 'Adam' | 'SGD';
  use_gpu: boolean;
  trained_model_path: string;
  test_data_path: string;
  test_data_file: string;
  inference_output_file: string;
  number_of_test_videos: number;
}

export interface Defaults {
  simulation: SimulationParameters;
  training: TrainingParameters;
}

export type Step = 'simulation' | 'training' | 'inference' | 'visualization';
export type JobName = Step | 'preview';
export type JobState = 'idle' | 'running' | 'finished' | 'failed' | 'stopped';

export interface JobStatus {
  state: JobState;
  pid: number | null;
  log: string | null;
}

export type PreviewFile = 'psf_clean' | 'psf_noise' | 'pupil_mag' | 'pupil_phase' | 'video';

export interface Preview {
  id: string;
  state: JobState;
  files: Partial<Record<PreviewFile, string>>;
}

export interface RemoteFile {
  name: string;
  path: string;
  size: number;
  modified: number;
}

export interface DatasetShape {
  videos: number;
  frames: number;
  height: number;
  width: number;
}

export type LossKey = 'loss' | 'cls_loss' | 'coor_loss' | 'hurst_loss' | 'diff_loss';
export type LossRow = { epoch: number } & Partial<Record<`${'train' | 'val'}_${LossKey}`, number>>;

export interface Gpu {
  index: number;
  name: string;
  /** Percent */
  utilization: number | null;
  /** MiB */
  memory_used: number | null;
  memory_total: number | null;
  /** °C */
  temperature: number | null;
  /** W */
  power: number | null;
  power_limit: number | null;
}

export interface GpuStatus {
  time: string;
  instance_type: string | null;
  gpus: Gpu[];
}

export type InfrastructureMetric =
  | 'CPUUtilization'
  | 'NetworkIn'
  | 'NetworkOut'
  | 'DiskReadOps'
  | 'DiskWriteOps';

export interface Infrastructure {
  instance_state: string;
  metrics: Record<InfrastructureMetric, { time: string; value: number }[]>;
}

/** The word of EC2, such as pending, running, stopping or stopped */
export type InstanceState = string;

export type FileKind = 'models' | 'testing' | 'inference';

/** A task in AWS Batch also waits in a queue. */
export type TaskState = JobState | 'queued';

export interface Task {
  task_id: string;
  task_type: Step;
  status: TaskState;
  created_time: string;
  /** Why it failed, if that is known */
  reason: string | null;
}

export interface Api {
  defaults(): Promise<Defaults>;
  me(): Promise<{ name: string; email: string; can_run: boolean; batch: boolean }>;
  saveParameters(step: 'simulation', values: SimulationParameters): Promise<void>;
  saveParameters(step: Exclude<Step, 'simulation'>, values: TrainingParameters): Promise<void>;
  startSimulation(values: SimulationParameters): Promise<void>;
  startStep(step: Exclude<Step, 'simulation'>, values: TrainingParameters): Promise<void>;
  startPreview(values: SimulationParameters): Promise<{ id: string }>;
  preview(id: string): Promise<Preview>;
  previewArchive(id: string): Promise<Blob>;
  status(job: JobName): Promise<JobStatus>;
  stop(job: JobName): Promise<void>;
  log(job: JobName, lines: number): Promise<string>;
  losses(): Promise<LossRow[]>;
  files(kind: FileKind): Promise<RemoteFile[]>;
  datasets(): Promise<RemoteFile[]>;
  dataset(name: string): Promise<DatasetShape>;
  datasetVideo(file: RemoteFile, index: number): Promise<string>;
  results(): Promise<RemoteFile[]>;
  resultVideo(file: RemoteFile): Promise<string>;
  gpu(): Promise<GpuStatus>;
  infrastructure(): Promise<Infrastructure>;
  instance(): Promise<{ state: InstanceState }>;
  startInstance(): Promise<void>;
  /** The newest tasks of the user in AWS Batch */
  tasks(): Promise<Task[]>;
  submitTask(step: Step, values: SimulationParameters | TrainingParameters): Promise<void>;
}
