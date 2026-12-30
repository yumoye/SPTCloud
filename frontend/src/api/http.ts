import { getIdToken } from '../auth/cognito';
import type { Api, Defaults, SimulationParameters, TrainingParameters } from './types';

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    /** Messages for single parameters, by parameter name */
    readonly fields: Record<string, string> = {},
    /** The word of the server for the kind of error */
    readonly code?: string,
  ) {
    super(message);
  }
}

async function request(path: string, method = 'GET', body?: unknown): Promise<Response> {
  const headers: Record<string, string> = {};
  const token = await getIdToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const response = await fetch(`/api/${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    // A proxy in between may answer with HTML instead of JSON.
    const error = await response.json().catch(() => ({}));
    throw new ApiError(
      error.message ?? `The server answered with status ${response.status}.`,
      response.status,
      error.fields,
      error.code,
    );
  }
  // CloudFront replaces a 403 or 404 by the page of the application, with status 200. The interface
  // itself never answers with HTML.
  if (response.headers.get('Content-Type')?.includes('text/html')) {
    throw new ApiError(
      'The server refused this request, or did not find what it asks for. Reload the page and try again.',
      404,
    );
  }
  return response;
}

const get = async <T>(path: string): Promise<T> => (await request(path)).json();
const post = async <T>(path: string, body?: unknown): Promise<T> =>
  (await request(path, 'POST', body)).json();
const name = encodeURIComponent;

export const httpApi: Api = {
  defaults: () => get<Defaults>('parameters/'),
  me: () => get('me/'),
  saveParameters: async (step: string, values: SimulationParameters | TrainingParameters) => {
    await request(`parameters/${step}/`, 'PUT', values);
  },
  startSimulation: async (values) => void (await post('simulation/start/', values)),
  startStep: async (step, values) => void (await post(`${step}/start/`, values)),
  startPreview: (values) => post('preview/start/', values),
  preview: (id) => get(`preview/${id}/`),
  previewArchive: async (id) => (await request(`preview/${id}/archive/`)).blob(),
  status: (job) => get(`${job}/status/`),
  stop: async (job) => void (await post(`${job}/stop/`)),
  log: async (job, lines) => (await get<{ text: string }>(`${job}/log/?lines=${lines}`)).text,
  losses: () => get('training/losses/'),
  files: (kind) => get(`files/${kind}/`),
  datasets: () => get('datasets/'),
  dataset: (file) => get(`datasets/${name(file)}/`),
  datasetVideo: async (file, index) =>
    (
      await get<{ url: string }>(
        `datasets/${name(file.name)}/videos/${index}/?version=${file.modified}`,
      )
    ).url,
  results: () => get('results/'),
  resultVideo: async (file) =>
    (await get<{ url: string }>(`results/${name(file.name)}/?version=${file.modified}`)).url,
  gpu: () => get('monitoring/gpu/'),
  infrastructure: () => get('monitoring/infrastructure/'),
  instance: () => get('instance/'),
  startInstance: async () => void (await post('instance/start/')),
  tasks: () => get('tasks/'),
  submitTask: async (step, values) =>
    void (await post('tasks/', { task_type: step, config: values })),
};
