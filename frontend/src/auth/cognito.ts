import { Amplify } from 'aws-amplify';
import {
  confirmResetPassword,
  confirmSignUp,
  fetchAuthSession,
  resendSignUpCode,
  resetPassword,
  signIn,
  signInWithRedirect,
  signOut,
  signUp,
} from 'aws-amplify/auth';
import 'aws-amplify/auth/enable-oauth-listener';

const {
  VITE_COGNITO_USER_POOL_ID,
  VITE_COGNITO_CLIENT_ID,
  VITE_COGNITO_DOMAIN,
  VITE_SOCIAL_PROVIDERS,
} = import.meta.env;

/** Without a user pool the interface skips the sign-in; the server still decides who gets data. */
export const authEnabled = !__DEMO__ && Boolean(VITE_COGNITO_USER_POOL_ID);
/** Only providers that the user pool really has. A button for another one would lead to an error. */
export const socialProviders = (['Google', 'GitHub'] as const).filter(
  (provider) =>
    authEnabled && VITE_COGNITO_DOMAIN && VITE_SOCIAL_PROVIDERS?.split(',').includes(provider),
);

if (authEnabled) {
  Amplify.configure({
    Auth: {
      Cognito: {
        userPoolId: VITE_COGNITO_USER_POOL_ID!,
        userPoolClientId: VITE_COGNITO_CLIENT_ID!,
        loginWith: VITE_COGNITO_DOMAIN
          ? {
              email: true,
              oauth: {
                domain: VITE_COGNITO_DOMAIN,
                scopes: ['openid', 'email', 'profile'],
                redirectSignIn: [`${window.location.origin}/login`],
                redirectSignOut: [`${window.location.origin}/login`],
                responseType: 'code',
              },
            }
          : { email: true },
      },
    },
  });
}

/** The current ID token. Amplify renews it when needed. */
export async function getIdToken(): Promise<string | undefined> {
  if (!authEnabled) return undefined;
  const session = await fetchAuthSession().catch(() => undefined);
  return session?.tokens?.idToken?.toString();
}

export const cognito = {
  /** Returns false when the email address still has to be confirmed. */
  async signIn(email: string, password: string) {
    const { nextStep } = await signIn({ username: email, password });
    if (nextStep.signInStep === 'CONFIRM_SIGN_UP') return false;
    if (nextStep.signInStep !== 'DONE') {
      throw new Error('This account needs a sign-in step that SPTCloud does not support.');
    }
    return true;
  },
  signInWith: (provider: 'Google' | 'GitHub') =>
    signInWithRedirect({ provider: provider === 'Google' ? provider : { custom: provider } }),
  /** Cognito sends a code to the address. */
  signUp: (values: { name: string; email: string; password: string }) =>
    signUp({
      username: values.email,
      password: values.password,
      options: { userAttributes: { email: values.email, name: values.name } },
    }),
  confirmSignUp: (email: string, code: string) =>
    confirmSignUp({ username: email, confirmationCode: code }),
  resendCode: (email: string) => resendSignUpCode({ username: email }),
  requestReset: (email: string) => resetPassword({ username: email }),
  confirmReset: (email: string, code: string, password: string) =>
    confirmResetPassword({ username: email, confirmationCode: code, newPassword: password }),
  signOut: () => signOut(),
};
