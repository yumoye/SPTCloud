import type { ReactNode } from 'react';
import { cn } from '../../lib/utils';

const TONES = {
  info: 'border-blue-200 border-l-blue-500 bg-blue-50/80',
  success: 'border-emerald-200 border-l-emerald-500 bg-emerald-50/80',
  warning: 'border-amber-200 border-l-amber-500 bg-amber-50/80',
  error: 'border-red-200 border-l-red-500 bg-red-50/80',
};

interface AlertProps {
  tone: keyof typeof TONES;
  title: string;
  children?: ReactNode;
  action?: ReactNode;
  className?: string;
}

export const Alert = ({ tone, title, children, action, className }: AlertProps) => (
  <div
    role={tone === 'error' ? 'alert' : 'status'}
    className={cn(
      'flex flex-wrap items-center justify-between gap-4 rounded-xl border border-l-4 px-5 py-4',
      TONES[tone],
      className,
    )}
  >
    <div className="min-w-0 flex-1 basis-60">
      <p className="font-semibold">{title}</p>
      {children && <p className="mt-1 text-[0.9375rem] break-words text-slate-600">{children}</p>}
    </div>
    {action}
  </div>
);
