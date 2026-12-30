import { Dialog } from 'radix-ui';
import { useState } from 'react';
import { Link, Navigate, NavLink, Outlet, useLocation } from 'react-router-dom';
import { useSession } from '../auth';
import { authEnabled } from '../auth/cognito';
import { Brand } from '../components/Brand';
import { ErrorBoundary } from '../components/ErrorBoundary';
import { Button } from '../components/ui/button';
import { FullPageSpinner } from '../components/ui/spinner';
import { t } from '../i18n';
import { InstanceProvider } from '../instance';
import { cn } from '../lib/utils';
import { Footer } from './Footer';

const PAGES = [
  ['/overview', 'menu.overview'],
  ['/simulation', 'menu.simulation'],
  ['/explorer', 'menu.explorer'],
  ['/training', 'menu.training'],
  ['/inference', 'menu.inference'],
] as const;

/** The menu for screens where the links do not fit into the header. */
function Drawer() {
  const [open, setOpen] = useState(false);
  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Trigger asChild>
        <Button variant="glass" className="xl:hidden">
          {t('app.menu')}
        </Button>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 animate-fade bg-navy/60 backdrop-blur-sm" />
        <Dialog.Content
          aria-describedby={undefined}
          className="fixed inset-y-0 right-0 z-50 flex w-80 max-w-[85vw] animate-fade flex-col gap-8 bg-white p-6 shadow-pop"
        >
          <div className="flex items-center justify-between">
            <Dialog.Title className="text-xl font-bold">{t('app.menu')}</Dialog.Title>
            <Dialog.Close asChild>
              <Button size="sm">{t('app.close')}</Button>
            </Dialog.Close>
          </div>
          <nav className="grid gap-1.5">
            {PAGES.map(([path, name]) => (
              <NavLink
                key={path}
                to={path}
                onClick={() => setOpen(false)}
                className={({ isActive }) =>
                  cn(
                    'rounded-xl px-4 py-3.5 text-lg font-semibold',
                    isActive ? 'bg-blue-50 text-primary' : 'hover:bg-slate-50',
                  )
                }
              >
                {t(name)}
              </NavLink>
            ))}
          </nav>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export function AppLayout() {
  const { user, logout } = useSession();
  const { pathname } = useLocation();

  if (user === undefined) return <FullPageSpinner />;
  if (user === null) return <Navigate to="/login" state={{ from: pathname }} replace />;

  return (
    <InstanceProvider>
      <div className="flex min-h-screen flex-col">
        <header className="sticky top-0 z-30 surface-navy shadow-[0_10px_40px_-12px_rgb(10_26_60/0.55)]">
          <div className="mx-auto flex h-20 max-w-[105rem] items-center gap-4 px-4 sm:h-28 sm:px-8 xl:gap-6 min-[78.75rem]:gap-12">
            <Link to="/overview" className="rounded-xl">
              <Brand light className="text-[1.6rem] sm:text-[2.375rem]" />
            </Link>
            <nav className="hidden h-full gap-1 xl:flex min-[78.75rem]:gap-3">
              {PAGES.map(([path, name]) => (
                <NavLink
                  key={path}
                  to={path}
                  className={({ isActive }) =>
                    cn(
                      'relative flex items-center px-3 text-[1.1875rem] font-semibold whitespace-nowrap transition-colors after:absolute after:inset-x-3 after:bottom-0 after:h-1 after:rounded-t-full after:transition-colors',
                      isActive
                        ? 'text-white after:bg-[#5fa2ff]'
                        : 'text-blue-100/75 hover:text-white hover:after:bg-white/25',
                    )
                  }
                >
                  {t(name)}
                </NavLink>
              ))}
            </nav>
            <div className="ml-auto flex items-center gap-3 sm:gap-5">
              {authEnabled && (
                <>
                  <span className="hidden max-w-40 truncate font-medium text-blue-100 2xl:block">
                    {user.name}
                  </span>
                  <Button variant="glass" onClick={logout}>
                    {t('app.logout')}
                  </Button>
                </>
              )}
              <Drawer />
            </div>
          </div>
        </header>
        <main className="flex-1">
          {/* The key resets the boundary, so another page still opens after a crash. */}
          <ErrorBoundary key={pathname}>
            <Outlet />
          </ErrorBoundary>
        </main>
        <Footer />
      </div>
    </InstanceProvider>
  );
}
