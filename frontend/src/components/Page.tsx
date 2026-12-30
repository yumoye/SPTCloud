import type { ReactNode } from 'react';
import { t } from '../i18n';
import { TaskNotice } from '../instance';
import { Badge } from './ui/badge';

interface PageProps {
  title: string;
  description: string;
  children: ReactNode;
}

/** The title of a page with a sentence about it, above its cards. */
export function Page({ title, description, children }: PageProps) {
  return (
    <div className="mx-auto max-w-[95rem] space-y-6 px-4 py-9 sm:px-8">
      <div>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <h1 className="text-3xl font-extrabold tracking-tight sm:text-[2.5rem] sm:leading-12">
            {title}
          </h1>
          {/* Marks the example data, which does not come from a real task. */}
          {__DEMO__ && <Badge tone="amber">{t('app.illustrative')}</Badge>}
        </div>
        <p className="mt-2 text-lg text-muted">{description}</p>
      </div>
      <TaskNotice />
      {children}
    </div>
  );
}
