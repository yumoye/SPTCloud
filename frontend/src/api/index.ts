import { httpApi } from './http';
import type { Api } from './types';

// The demonstration code is left out of the normal build.
export const api: Api = __DEMO__ ? (await import('./demo')).demoApi : httpApi;

export { ApiError } from './http';
export type * from './types';
