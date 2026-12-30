import { type ComponentProps, useState } from 'react';
import { useForm } from 'react-hook-form';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { toast } from 'sonner';
import { useSession } from '../auth';
import { cognito, socialProviders } from '../auth/cognito';
import { Brand } from '../components/Brand';
import { Tracks } from '../components/Tracks';
import { Alert } from '../components/ui/alert';
import { Button } from '../components/ui/button';
import { Field } from '../components/ui/form';
import { Input } from '../components/ui/input';
import { FullPageSpinner } from '../components/ui/spinner';
import { type MessageId, t } from '../i18n';
import { cn } from '../lib/utils';

type Mode = 'login' | 'register' | 'verify' | 'forgot' | 'reset';

interface Fields {
  name: string;
  email: string;
  password: string;
  confirm: string;
  code: string;
}

const TITLES: Record<Mode, MessageId> = {
  login: 'auth.welcome',
  register: 'auth.toRegister',
  verify: 'auth.verify',
  forgot: 'auth.reset',
  reset: 'auth.reset',
};
const BUTTONS: Record<Mode, MessageId> = {
  login: 'auth.login',
  register: 'auth.toRegister',
  verify: 'auth.verify',
  forgot: 'auth.sendCode',
  reset: 'auth.reset',
};
/** The errors of Cognito that people run into. Others appear in the words of Cognito. */
const ERRORS: Record<string, MessageId> = {
  NotAuthorizedException: 'auth.error.password',
  UserNotFoundException: 'auth.error.password',
  UsernameExistsException: 'auth.error.exists',
  CodeMismatchException: 'auth.error.code',
  ExpiredCodeException: 'auth.error.expired',
  LimitExceededException: 'auth.error.limit',
  TooManyRequestsException: 'auth.error.limit',
};

/** A password with a button that makes it readable. */
function PasswordInput(props: ComponentProps<'input'>) {
  const [shown, setShown] = useState(false);
  return (
    <div className="relative">
      <Input {...props} type={shown ? 'text' : 'password'} className="h-12 pr-18" />
      <button
        type="button"
        aria-pressed={shown}
        className="absolute inset-y-0 right-2 my-auto h-8 cursor-pointer rounded-lg px-2.5 text-sm font-semibold text-primary outline-none hover:bg-blue-50 focus-visible:ring-4 focus-visible:ring-primary/30"
        onClick={() => setShown(!shown)}
      >
        {t(shown ? 'auth.hide' : 'auth.show')}
      </button>
    </div>
  );
}

interface StepProps {
  mode: Mode;
  busy: boolean;
  onSubmit: (values: Fields) => Promise<void>;
}

/** The fields of one step. */
function Step({ mode, busy, onSubmit }: StepProps) {
  const { register, handleSubmit, formState } = useForm<Fields>();
  const { errors } = formState;
  const show = (...modes: Mode[]) => modes.includes(mode);
  const required = t('auth.required');
  return (
    <form noValidate className="grid gap-5" onSubmit={handleSubmit(onSubmit)}>
      {show('register') && (
        <Field label={t('auth.name')} error={errors.name?.message}>
          <Input className="h-12" autoComplete="name" {...register('name', { required })} />
        </Field>
      )}
      {show('login', 'register', 'forgot') && (
        <Field label={t('auth.email')} error={errors.email?.message}>
          <Input
            className="h-12"
            type="email"
            autoComplete="email"
            placeholder="name@example.org"
            {...register('email', {
              required,
              pattern: { value: /^\s*[^\s@]+@[^\s@]+\.[^\s@]+\s*$/, message: t('auth.emailInvalid') },
            })}
          />
        </Field>
      )}
      {show('verify', 'reset') && (
        <Field label={t('auth.code')} error={errors.code?.message}>
          <Input
            className="h-12 text-lg tracking-[0.2em]"
            autoComplete="one-time-code"
            inputMode="numeric"
            autoFocus
            {...register('code', { required })}
          />
        </Field>
      )}
      {show('login', 'register', 'reset') && (
        <Field
          label={t(mode === 'reset' ? 'auth.newPassword' : 'auth.password')}
          hint={mode === 'login' ? undefined : t('auth.passwordHint')}
          error={errors.password?.message}
        >
          <PasswordInput
            autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
            {...register('password', { required })}
          />
        </Field>
      )}
      {show('register', 'reset') && (
        <Field label={t('auth.confirmPassword')} error={errors.confirm?.message}>
          <PasswordInput
            autoComplete="new-password"
            {...register('confirm', {
              required,
              validate: (value, { password }) => value === password || t('auth.mismatch'),
            })}
          />
        </Field>
      )}
      <Button type="submit" variant="primary" size="lg" className="mt-2 w-full" loading={busy}>
        {t(BUTTONS[mode])}
      </Button>
    </form>
  );
}

export function AuthPage({ start }: { start: 'login' | 'register' }) {
  const { user, refresh } = useSession();
  const navigate = useNavigate();
  const location = useLocation();
  const { from = '/overview', notice: passed } = (location.state ?? {}) as {
    from?: string;
    notice?: string;
  };
  const [mode, setMode] = useState<Mode>(start);
  const [notice, setNotice] = useState(passed);
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  // Kept between the steps. The password signs the user in right after the verification.
  const [account, setAccount] = useState({ email: '', password: '' });

  if (user === undefined) return <FullPageSpinner />;
  if (user) return <Navigate to={from} replace />;

  const go = (next: Mode, text?: string) => {
    setMode(next);
    setNotice(text);
    setError(undefined);
    if (next === 'login' || next === 'register') {
      navigate(`/${next}`, { replace: true, state: { from, notice: text } });
    }
  };

  const explain = (reason: unknown) => {
    const { name, message: text } = reason as Error;
    const known = ERRORS[name];
    setError(known ? t(known) : text || t('auth.failed'));
  };

  const signIn = async ({ email, password }: { email: string; password: string }) => {
    if (await cognito.signIn(email, password)) {
      await refresh();
      navigate(from, { replace: true });
      return;
    }
    setAccount({ email, password });
    await cognito.resendCode(email);
    go('verify', t('auth.unconfirmed', { email }));
  };

  const actions: Record<Mode, (values: Fields) => Promise<void>> = {
    login: (values) => signIn({ email: values.email.trim(), password: values.password }),
    async register(values) {
      const email = values.email.trim();
      await cognito.signUp({ name: values.name.trim(), email, password: values.password });
      setAccount({ email, password: values.password });
      go('verify', t('auth.codeSent', { email }));
    },
    async verify(values) {
      await cognito.confirmSignUp(account.email, values.code.trim());
      try {
        await signIn(account);
      } catch {
        go('login', t('auth.verified'));
      }
    },
    async forgot(values) {
      const email = values.email.trim();
      await cognito.requestReset(email);
      setAccount({ email, password: '' });
      go('reset', t('auth.codeSent', { email }));
    },
    async reset(values) {
      await cognito.confirmReset(account.email, values.code.trim(), values.password);
      go('login', t('auth.resetDone'));
    },
  };

  const finish = async (values: Fields) => {
    setBusy(true);
    setError(undefined);
    try {
      await actions[mode](values);
    } catch (reason) {
      explain(reason);
    } finally {
      setBusy(false);
    }
  };

  const resend = () =>
    cognito.resendCode(account.email).then(
      () => toast.success(t('auth.codeSent', { email: account.email })),
      explain,
    );

  const show = (...modes: Mode[]) => modes.includes(mode);
  const textLink =
    'cursor-pointer rounded font-semibold text-primary underline-offset-4 hover:underline';

  return (
    <div className="grid min-h-screen lg:grid-cols-[5fr_7fr]">
      <aside className="hidden flex-col justify-between gap-10 surface-navy p-12 lg:flex">
        <Link to="/">
          <Brand light className="text-[2.375rem]" />
        </Link>
        <figure className="mx-auto w-full max-w-md">
          <Tracks label={t('home.figure')} />
          <figcaption className="mt-4 text-sm text-blue-100/70">{t('home.figure')}</figcaption>
        </figure>
        <p className="text-blue-100/80">{t('app.tagline')}</p>
      </aside>
      <main className="bg-white px-5 py-10 sm:px-10">
        <div className="mx-auto max-w-[27rem] lg:mt-[5vh]">
          <Link to="/" className="mb-10 inline-block lg:hidden">
            <Brand className="text-3xl" />
          </Link>
          <h1 className="text-4xl font-extrabold tracking-tight">{t(TITLES[mode])}</h1>
          <p className="mt-2.5 mb-8 text-lg text-muted">{t(`auth.${mode}.text`)}</p>
          {show('login', 'register') && (
            <div className="mb-7 grid grid-cols-2 gap-1 rounded-xl bg-slate-100 p-1">
              {(['login', 'register'] as const).map((tab) => (
                <Link
                  key={tab}
                  to={`/${tab}`}
                  replace
                  state={{ from }}
                  aria-current={mode === tab ? 'page' : undefined}
                  className={cn(
                    'rounded-lg py-2.5 text-center font-semibold transition',
                    mode === tab ? 'bg-white shadow-sm' : 'text-muted hover:text-ink',
                  )}
                >
                  {t(`auth.${tab}`)}
                </Link>
              ))}
            </div>
          )}
          {notice && <Alert tone="success" className="mb-6" title={notice} />}
          {error && <Alert tone="error" className="mb-6" title={error} />}
          <Step key={mode} mode={mode} busy={busy} onSubmit={finish} />
          <div className="mt-7 flex justify-center gap-7">
            {mode === 'login' && (
              <button type="button" className={textLink} onClick={() => go('forgot')}>
                {t('auth.forgot')}
              </button>
            )}
            {mode === 'verify' && (
              <button type="button" className={textLink} onClick={resend}>
                {t('auth.resend')}
              </button>
            )}
            {show('verify', 'forgot', 'reset') && (
              <button type="button" className={textLink} onClick={() => go('login')}>
                {t('auth.toLogin')}
              </button>
            )}
          </div>
          {socialProviders.length > 0 && show('login', 'register') && (
            <div className="mt-8 border-t border-slate-200 pt-6">
              <p className="mb-4 text-center text-muted">{t('auth.signInWith')}</p>
              <div className="flex gap-3">
                {socialProviders.map((provider) => (
                  <Button
                    key={provider}
                    size="lg"
                    className="flex-1"
                    onClick={() => cognito.signInWith(provider)}
                  >
                    {provider}
                  </Button>
                ))}
              </div>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
