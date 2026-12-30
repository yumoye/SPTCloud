import { t } from '../i18n';

export const Footer = () => (
  <footer className="mx-auto flex w-full max-w-[95rem] flex-wrap justify-between gap-x-6 gap-y-2 px-4 py-8 text-sm text-muted sm:px-8">
    <span>© {new Date().getFullYear()} SPTCloud</span>
    <span>{t('app.tagline')}</span>
  </footer>
);
