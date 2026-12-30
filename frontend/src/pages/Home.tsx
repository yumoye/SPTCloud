import { Link, Navigate } from 'react-router-dom';
import { useSession } from '../auth';
import { Brand } from '../components/Brand';
import { Tracks } from '../components/Tracks';
import { Button } from '../components/ui/button';
import { FullPageSpinner } from '../components/ui/spinner';
import { t } from '../i18n';
import { Footer } from '../layout/Footer';

const STEPS = ['simulation', 'training', 'inference', 'visualization'] as const;

/** What visitors see before they sign in. */
export function HomePage() {
  const { user } = useSession();
  if (user === undefined) return <FullPageSpinner />;
  if (user) return <Navigate to="/overview" replace />;

  return (
    <>
      <div className="surface-navy">
        <header className="mx-auto flex h-20 max-w-[85rem] items-center justify-between gap-3 px-4 sm:h-28 sm:px-8">
          <Brand light className="text-[1.6rem] sm:text-[2.375rem]" />
          <div className="flex gap-3">
            <Button asChild variant="glass" className="hidden sm:inline-flex">
              <Link to="/login">{t('auth.login')}</Link>
            </Button>
            <Button asChild variant="light">
              <Link to="/register">{t('auth.register')}</Link>
            </Button>
          </div>
        </header>
        <div className="mx-auto grid max-w-[85rem] items-center gap-12 px-4 pt-8 pb-20 sm:px-8 lg:grid-cols-[1.2fr_1fr] lg:gap-20">
          <div>
            <h1 className="text-[2.6rem] leading-[1.06] font-extrabold tracking-[-0.035em] sm:text-[3.75rem]">
              {t('home.title')}
            </h1>
            <p className="mt-7 max-w-xl text-xl leading-relaxed text-blue-100/85">
              {t('home.text')}
            </p>
            <div className="mt-10 flex flex-wrap gap-3">
              <Button asChild variant="light" size="lg">
                <Link to="/register">{t('auth.toRegister')}</Link>
              </Button>
              <Button asChild variant="glass" size="lg">
                <Link to="/login">{t('auth.login')}</Link>
              </Button>
            </div>
          </div>
          <figure>
            <Tracks label={t('home.figure')} />
            <figcaption className="mt-4 text-sm text-blue-100/70">{t('home.figure')}</figcaption>
          </figure>
        </div>
      </div>
      <section className="mx-auto max-w-[85rem] px-4 pt-20 pb-8 sm:px-8">
        <h2 className="text-3xl font-extrabold tracking-tight sm:text-4xl">{t('home.steps')}</h2>
        <ol className="mt-9 grid gap-x-10 gap-y-10 sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map((step, i) => (
            <li key={step} className="border-t-2 border-primary/25 pt-6">
              <span className="text-4xl font-extrabold tracking-tight text-primary tabular-nums">
                0{i + 1}
              </span>
              <h3 className="mt-4 text-xl font-bold">{t(`overview.module.${step}`)}</h3>
              <p className="mt-2 leading-relaxed text-muted">{t(`overview.${step}`)}</p>
            </li>
          ))}
        </ol>
      </section>
      <Footer />
    </>
  );
}
