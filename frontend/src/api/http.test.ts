import { afterEach, expect, it, vi } from 'vitest';
import { httpApi } from './http';

afterEach(() => vi.unstubAllGlobals());

const answer = (status: number, body: string, type = 'application/json') =>
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response(body, { status, headers: { 'Content-Type': type } })),
  );

it('turns the error of the server into a message with fields', async () => {
  answer(400, JSON.stringify({ code: 'invalid', message: 'Check it.', fields: { NA: 'Bad.' } }));
  await expect(httpApi.defaults()).rejects.toMatchObject({
    status: 400,
    message: 'Check it.',
    fields: { NA: 'Bad.' },
  });
});

it('gives a readable message when a proxy answers with a page', async () => {
  answer(502, '<html>Bad gateway</html>', 'text/html');
  await expect(httpApi.defaults()).rejects.toSatisfy(
    (error: Error) => !error.message.includes('<html>') && error.message.length > 0,
  );
});

it('sees an error when CloudFront answers with the page of the application', async () => {
  answer(200, '<!doctype html><title>SPTCloud</title>', 'text/html');
  await expect(httpApi.dataset('gone.mat')).rejects.toMatchObject({ name: 'Error', status: 404 });
  await expect(httpApi.previewArchive('gone')).rejects.toMatchObject({ status: 404 });
  await expect(httpApi.stop('training')).rejects.toMatchObject({ status: 404 });
});
