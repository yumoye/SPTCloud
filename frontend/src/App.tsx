import { type CSSProperties, Suspense, lazy } from 'react';
import { Link, Route, Routes } from 'react-router-dom';
import { Toaster } from 'sonner';
import { SessionProvider } from './auth';
import { Message } from './components/Message';
import { Button } from './components/ui/button';
import { FullPageSpinner } from './components/ui/spinner';
import { TooltipProvider } from './components/ui/tooltip';
import { t } from './i18n';
import { AppLayout } from './layout/AppLayout';
import { AuthPage } from './pages/Auth';
import { HomePage } from './pages/Home';

const Overview = lazy(() => import('./pages/Overview'));
const Simulation = lazy(() => import('./pages/Simulation'));
const Explorer = lazy(() => import('./pages/Explorer'));
const Training = lazy(() => import('./pages/Training'));
const Inference = lazy(() => import('./pages/Inference'));

const NotFound = () => (
  <Message title="404" text={t('app.notFound')}>
    <Button asChild variant="primary">
      <Link to="/">{t('app.backHome')}</Link>
    </Button>
  </Message>
);

export default function App() {
  return (
    <TooltipProvider delayDuration={200}>
      <SessionProvider>
        <Suspense fallback={<FullPageSpinner />}>
          <Routes>
            <Route index element={<HomePage />} />
            <Route path="/login" element={<AuthPage key="login" start="login" />} />
            <Route path="/register" element={<AuthPage key="register" start="register" />} />
            <Route element={<AppLayout />}>
              <Route path="/overview" element={<Overview />} />
              <Route path="/simulation" element={<Simulation />} />
              <Route path="/explorer" element={<Explorer />} />
              <Route path="/training" element={<Training />} />
              <Route path="/inference" element={<Inference />} />
              <Route path="*" element={<NotFound />} />
            </Route>
          </Routes>
        </Suspense>
      </SessionProvider>
      <Toaster
        position="top-center"
        richColors
        offset="7.75rem" // below the header
        mobileOffset={{ top: '5.75rem' }}
        icons={{ success: null, error: null }}
        style={{ '--width': '22.25rem' } as CSSProperties}
        toastOptions={{ className: 'text-[0.9375rem]! p-4!' }}
      />
    </TooltipProvider>
  );
}
