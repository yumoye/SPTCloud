import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import App from './App';
import { api } from './api';
import { demoApi } from './api/demo';
import { en } from './i18n/en';

const cognito = vi.hoisted(() => ({
  token: vi.fn(),
  signIn: vi.fn(),
  signUp: vi.fn(),
  confirmSignUp: vi.fn(),
  resendCode: vi.fn(),
}));
vi.mock('./auth/cognito', () => ({
  authEnabled: true,
  socialProviders: [],
  getIdToken: cognito.token,
  cognito,
}));
vi.mock('./api', async (load) => {
  const original = await load<typeof import('./api')>();
  return { ...original, api: {} };
});

const EMAIL = 'ada@test.org';
const PASSWORD = 'Test-pass-1';
const open = (path: string) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
const type = async (label: string, text: string) =>
  userEvent.type(await screen.findByLabelText(label), text);
const press = async (name: string) =>
  userEvent.click(await screen.findByRole('button', { name }));

beforeEach(() => {
  Object.assign(api, demoApi);
  vi.resetAllMocks();
  // Signed out until a sign-in has worked
  cognito.token.mockResolvedValue(undefined);
  cognito.signIn.mockImplementation(async () => {
    cognito.token.mockResolvedValue('token');
    return true;
  });
  cognito.signUp.mockResolvedValue(undefined);
  cognito.confirmSignUp.mockResolvedValue(undefined);
  cognito.resendCode.mockResolvedValue(undefined);
});
afterEach(cleanup);

it('leads from the home page through the registration into the workspace', async () => {
  open('/');
  await userEvent.click(await screen.findByRole('link', { name: en['auth.register'] }));
  await type(en['auth.name'], 'Ada');
  await type(en['auth.email'], ` ${EMAIL} `);
  await type(en['auth.password'], PASSWORD);
  await type(en['auth.confirmPassword'], PASSWORD);
  await press(en['auth.toRegister']);
  await waitFor(() =>
    expect(cognito.signUp).toHaveBeenCalledWith({ name: 'Ada', email: EMAIL, password: PASSWORD }),
  );

  await type(en['auth.code'], '123456');
  await press(en['auth.verify']);
  expect(await screen.findByText(en['overview.hero'], {}, { timeout: 15_000 })).toBeTruthy();
  expect(cognito.confirmSignUp).toHaveBeenCalledWith(EMAIL, '123456');
  expect(cognito.signIn).toHaveBeenCalledWith(EMAIL, PASSWORD);
}, 30_000);

it('sends a new code when the address was never verified', async () => {
  cognito.signIn.mockResolvedValue(false);
  open('/login');
  await type(en['auth.email'], EMAIL);
  await type(en['auth.password'], PASSWORD);
  await press(en['auth.login']);
  expect(await screen.findByLabelText(en['auth.code'])).toBeTruthy();
  expect(cognito.resendCode).toHaveBeenCalledWith(EMAIL);
}, 30_000);

it('explains a wrong password, and opens the login for other pages', async () => {
  cognito.signIn.mockRejectedValue(
    Object.assign(new Error('Incorrect username or password.'), { name: 'NotAuthorizedException' }),
  );
  open('/training');
  await type(en['auth.email'], EMAIL);
  await type(en['auth.password'], PASSWORD);
  await press(en['auth.login']);
  expect(await screen.findByText(en['auth.error.password'])).toBeTruthy();
}, 30_000);
