/// <reference types="vite/client" />

/** True in the demonstration build, which shows illustrative data without a backend. */
declare const __DEMO__: boolean;

interface ImportMetaEnv {
  readonly VITE_COGNITO_USER_POOL_ID?: string;
  readonly VITE_COGNITO_CLIENT_ID?: string;
  readonly VITE_COGNITO_DOMAIN?: string;
  readonly VITE_SOCIAL_PROVIDERS?: string;
}
