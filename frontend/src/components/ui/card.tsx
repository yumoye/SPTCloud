import type { ReactNode } from 'react';
import { cn } from '../../lib/utils';

interface CardProps {
  title: string;
  /** Badges and buttons at the right of the title */
  extra?: ReactNode;
  children: ReactNode;
  className?: string;
}

export function Card({ title, extra, children, className }: CardProps) {
  return (
    <section
      className={cn(
        'flex flex-col rounded-2xl border border-slate-200/80 bg-white shadow-card',
        className,
      )}
    >
      <header className="flex min-h-18 flex-wrap items-center justify-between gap-x-4 gap-y-2 px-6 pt-5 pb-1 sm:px-7">
        <h2 className="text-xl font-bold tracking-tight">{title}</h2>
        {extra && <div className="flex flex-wrap items-center gap-2">{extra}</div>}
      </header>
      <div className="flex grow flex-col px-6 pt-3 pb-7 sm:px-7">{children}</div>
    </section>
  );
}

/** A titled part of a card, such as a group of parameters. */
export function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <fieldset className="mt-6 border-t border-slate-100 pt-5 first:mt-0 first:border-0 first:pt-0">
      <legend className="float-left mb-4 w-full text-xs font-bold tracking-[0.09em] text-primary uppercase">
        {title}
      </legend>
      <div className="clear-both grid gap-x-5 gap-y-5 sm:grid-cols-2">{children}</div>
    </fieldset>
  );
}

/** A smaller panel inside a card. */
export const Panel = ({ className, ...props }: { className?: string; children: ReactNode }) => (
  <div
    className={cn('rounded-xl border border-slate-200/70 bg-slate-50/60 p-4', className)}
    {...props}
  />
);

export const Empty = ({ children }: { children: ReactNode }) => (
  <div className="flex min-h-36 grow flex-col items-center justify-center gap-4 rounded-xl border border-dashed border-slate-300 bg-slate-50/60 p-6 text-center text-muted">
    {children}
  </div>
);

export const Skeleton = ({ className }: { className?: string }) => (
  <div
    aria-hidden="true"
    className={cn('h-36 animate-pulse rounded-xl bg-slate-200/60', className)}
  />
);
