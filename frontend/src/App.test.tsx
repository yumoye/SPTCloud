import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from './App';
import { ApiError, api } from './api';
import { demoApi } from './api/demo';
import { en } from './i18n/en';

// The pages run against the example data; each test replaces the calls that it is about.
vi.mock('./api', async (load) => {
  const original = await load<typeof import('./api')>();
  return { ...original, api: {} };
});

const open = (path: string) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
const TIMEOUT = { timeout: 15_000 };
const button = (name: string | RegExp) => screen.findByRole('button', { name }, TIMEOUT);

beforeEach(() => {
  localStorage.clear();
  Object.assign(api, demoApi);
});
afterEach(cleanup);

describe('simulation', { timeout: 30_000 }, () => {
  it('starts with the values of Supplementary Table S1 and sends the edited ones', async () => {
    const start = vi.fn(async () => undefined);
    api.startSimulation = start;
    open('/simulation');
    const run = await button(en['simulation.run']);
    const files = screen.getByLabelText(en['simulation.Num_file']);
    await userEvent.clear(files);
    await userEvent.type(files, '5');
    await userEvent.click(run);

    await waitFor(() => expect(start).toHaveBeenCalled());
    const { simulation } = await demoApi.defaults();
    expect(start).toHaveBeenCalledWith({ ...simulation, Num_file: 5 });
  });

  it('does not start with a missing value', async () => {
    const start = vi.fn(async () => undefined);
    api.startSimulation = start;
    open('/simulation');
    const run = await button(en['simulation.run']);
    await userEvent.clear(screen.getByLabelText(en['simulation.NA']));
    await userEvent.click(run);
    expect((await screen.findAllByText(en['common.required'])).length).toBeGreaterThan(0);
    expect(start).not.toHaveBeenCalled();
  });

  it('shows an error of the server next to the field', async () => {
    api.startSimulation = async () => {
      throw new ApiError('Check the values.', 400, { NA: 'Too large.' });
    };
    open('/simulation');
    await userEvent.click(await button(en['simulation.run']));
    // At the field and in the message
    expect(await screen.findAllByText('Too large.')).toHaveLength(2);
  });

  it('shows the images of a finished preview', async () => {
    const preview = vi.fn(demoApi.preview);
    api.startPreview = async () => ({ id: 'abc' });
    api.preview = preview;
    open('/simulation');
    // Before that, an example is marked as one: the images and the video.
    expect(await screen.findAllByText(en['example.badge'], {}, TIMEOUT)).toHaveLength(2);
    await userEvent.click(await button(en['simulation.previewPsf']));
    await waitFor(() => expect(screen.queryByText(en['example.badge'])).toBeNull());
    expect(await screen.findByAltText(en['simulation.psf_clean'])).toBeTruthy();
    expect(preview).toHaveBeenCalledWith('abc');
  });

  it('shows the last preview again after a visit to another page', async () => {
    localStorage.setItem('sptcloud-preview', 'abc');
    api.preview = async (id) => ({
      id,
      state: 'finished',
      files: { psf_clean: '/own.png' },
    });
    open('/simulation');
    const image = await screen.findByAltText(en['simulation.psf_clean'], {}, TIMEOUT);
    expect(image.getAttribute('src')).toBe('/own.png');
    expect(screen.queryByText(en['example.badge'])).toBeNull();
  });
});

describe('explorer', { timeout: 30_000 }, () => {
  it('shows two videos of the dataset', async () => {
    const video = vi.fn(demoApi.datasetVideo);
    api.datasetVideo = video;
    open('/explorer');
    await screen.findByText(en['explorer.viewer'].replace('{n}', '2'), {}, TIMEOUT);
    await waitFor(() => expect(video.mock.calls.map(([, index]) => index)).toEqual([0, 1]));
  });

  it('points to the simulation when there is no dataset', async () => {
    api.datasets = async () => [];
    open('/explorer');
    expect(await screen.findByText(en['explorer.empty'], {}, TIMEOUT)).toBeTruthy();
    expect((await screen.findAllByText(en['example.badge'])).length).toBeGreaterThan(1);
  });

  it('offers a retry after a failure', async () => {
    api.datasets = vi
      .fn(demoApi.datasets)
      .mockRejectedValueOnce(new ApiError('The instance is stopped.', 503));
    open('/explorer');
    expect(await screen.findByText('The instance is stopped.', {}, TIMEOUT)).toBeTruthy();
    await userEvent.click(await button(en['app.retry']));
    expect(await screen.findByText('example_simulation.mat')).toBeTruthy();
  });
});

describe('inference', { timeout: 30_000 }, () => {
  it('starts inference with the newest files selected', async () => {
    const start = vi.fn(async () => undefined);
    api.startStep = start;
    open('/inference');
    const run = await button(en['inference.start']);
    await screen.findByText('SPTnet_v1_0627', {}, TIMEOUT);
    await userEvent.click(run);
    await waitFor(() => expect(start).toHaveBeenCalled());
    const model = (await demoApi.files('models'))[0]!.path;
    expect(start).toHaveBeenCalledWith(
      'inference',
      expect.objectContaining({ trained_model_path: model, learning_rate: 0.0001 }),
    );
  });

  it('names the first problem in the message', async () => {
    api.startStep = vi.fn(async () => {
      throw new ApiError('Check the parameters.', 400, { use_gpu: 'SPTnet needs a GPU.' });
    });
    open('/inference');
    await userEvent.click(await button(en['inference.start']));
    expect(await screen.findByText('SPTnet needs a GPU.', {}, TIMEOUT)).toBeTruthy();
  });
});

describe('training', { timeout: 30_000 }, () => {
  it('asks before it stops the training', async () => {
    const stop = vi.fn(async () => undefined);
    api.stop = stop;
    open('/training');
    await userEvent.click(await button(en['training.stop']));
    expect(stop).not.toHaveBeenCalled();
    const question = await screen.findByRole('alertdialog');
    await userEvent.click(within(question).getByRole('button', { name: en['common.stop'] }));
    await waitFor(() => expect(stop).toHaveBeenCalledWith('training'));
  });

  it('shows the losses as a table too', async () => {
    open('/training');
    await waitFor(
      async () =>
        expect(((await button(en['training.table'])) as HTMLButtonElement).disabled).toBe(false),
      TIMEOUT,
    );
    await userEvent.click(await button(en['training.table']));
    // One row for each of the 9 epochs, below two rows of headings
    expect(await screen.findAllByRole('row')).toHaveLength(11);
  });
});

describe('examples', { timeout: 30_000 }, () => {
  const off = async () => {
    throw new ApiError('The instance is stopped.', 503, {}, 'instance_off');
  };

  it('stand in for the GPU and the losses while the server is off', async () => {
    api.gpu = off;
    api.losses = off;
    open('/training');
    expect(await screen.findByText(en['example.gpu'], {}, TIMEOUT)).toBeTruthy();
    expect(await screen.findByText(en['example.losses'])).toBeTruthy();
    expect(screen.getAllByText(en['example.badge'])).toHaveLength(2);
    expect(screen.queryByText('NVIDIA L40S')).toBeNull();
  });

  it('give way to real results', async () => {
    open('/training');
    expect(await screen.findByText('NVIDIA L40S', {}, TIMEOUT)).toBeTruthy();
    expect(await screen.findByText(en['training.cls_loss'])).toBeTruthy();
    expect(screen.queryByText(en['example.badge'])).toBeNull();
  });

  it('show prediction videos before the first visualization', async () => {
    api.results = async () => [];
    open('/inference');
    expect(await screen.findByText(en['example.results'], {}, TIMEOUT)).toBeTruthy();
    await waitFor(() => expect(document.querySelectorAll('video')).toHaveLength(4));
  });
});

describe('failed task', { timeout: 30_000 }, () => {
  it('shows the last line of the program', async () => {
    api.status = async (job) => ({
      state: job === 'training' ? 'failed' : 'idle',
      pid: null,
      log: null,
    });
    api.log = async () => 'Epoch 1\nCUDA out of memory\n';
    open('/training');
    expect(await screen.findByText(en['failed.training'], {}, TIMEOUT)).toBeTruthy();
    expect(await screen.findByText('CUDA out of memory')).toBeTruthy();
    expect(screen.queryByText('Epoch 1')).toBeNull();
  });
});

describe('permission and GPU server', { timeout: 30_000 }, () => {
  it('lets an account that is not on the list look, but not run', async () => {
    api.me = async () => ({ name: 'Ada', email: '', can_run: false, batch: false });
    api.instance = async () => ({ state: 'stopped' });
    open('/simulation');
    expect((await button(en['simulation.run'])).hasAttribute('disabled')).toBe(true);
    expect(screen.getByText(en['access.text'])).toBeTruthy();
    expect(screen.queryByRole('button', { name: en['instance.start'] })).toBeNull();
  });

  it('offers to start the server while it is off, and unlocks the tasks afterwards', async () => {
    let state = 'stopped';
    const start = vi.fn(async () => {
      state = 'running';
    });
    api.instance = async () => ({ state });
    api.startInstance = start;
    open('/simulation');
    await userEvent.click(await button(new RegExp(en['instance.start'])));
    expect(start).toHaveBeenCalledTimes(1);
    await waitFor(() =>
      expect(
        screen.getByRole('button', { name: en['simulation.run'] }).hasAttribute('disabled'),
      ).toBe(false),
    );
  });
});

describe('AWS Batch', { timeout: 30_000 }, () => {
  it('is not offered in a deployment without it', async () => {
    const tasks = vi.fn(demoApi.tasks);
    api.tasks = tasks;
    open('/simulation');
    await button(en['simulation.run']);
    expect(screen.queryByRole('button', { name: en['batch.simulation'] })).toBeNull();
    expect(tasks).not.toHaveBeenCalled();
  });

  it('gets the values of the form, also while the server is off, and shows the state', async () => {
    const tasks: Awaited<ReturnType<typeof api.tasks>> = [
      {
        task_id: 'task_0',
        task_type: 'training',
        status: 'failed',
        created_time: '2026-12-26T00:00:00Z',
        reason: null,
      },
    ];
    const submit = vi.fn(async () => {
      tasks.unshift({
        task_id: 'task_1',
        task_type: 'simulation',
        status: 'queued',
        created_time: '2026-12-26T01:00:00Z',
        reason: null,
      });
    });
    api.me = async () => ({ name: 'Ada', email: '', can_run: true, batch: true });
    api.instance = async () => ({ state: 'stopped' });
    api.tasks = async () => [...tasks];
    api.submitTask = submit;
    open('/simulation');
    await userEvent.click(await button(en['batch.simulation']));
    const { simulation } = await demoApi.defaults();
    expect(submit).toHaveBeenCalledWith('simulation', simulation);
    expect(await screen.findByText(en['state.queued'])).toBeTruthy();
    expect(screen.queryByText(en['state.failed'])).toBeNull(); // a task of another page
  });

  it('says why a task failed', async () => {
    api.me = async () => ({ name: 'Ada', email: '', can_run: true, batch: true });
    api.tasks = async () => [
      {
        task_id: 'task_0',
        task_type: 'simulation',
        status: 'failed',
        created_time: '2026-12-26T00:00:00Z',
        reason: 'MATLAB got no license (error 15).',
      },
    ];
    open('/simulation');
    expect(await screen.findByText('MATLAB got no license (error 15).', {}, TIMEOUT)).toBeTruthy();
  });

  it('runs both steps of the inference page', async () => {
    const submit = vi.fn(async () => undefined);
    api.me = async () => ({ name: 'Ada', email: '', can_run: true, batch: true });
    api.submitTask = submit;
    open('/inference');
    await screen.findByText('SPTnet_v1_0627', {}, TIMEOUT);
    for (const step of ['inference', 'visualization'] as const) {
      await userEvent.click(await button(en[`batch.${step}`]));
      expect(submit).toHaveBeenLastCalledWith(
        step,
        expect.objectContaining({ number_of_test_videos: 6 }),
      );
    }
  });
});
