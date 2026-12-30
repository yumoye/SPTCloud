import type { ComponentProps } from 'react';
import { cn } from '../../lib/utils';

const TONES = {
  neutral: 'bg-slate-100 text-slate-600 ring-slate-200',
  blue: 'bg-blue-50 text-blue-700 ring-blue-200',
  green: 'bg-emerald-50 text-emerald-700 ring-emerald-200',
  amber: 'bg-amber-50 text-amber-800 ring-amber-200',
  example: 'bg-[#e9eff7] text-[#48617f] ring-[#cbd8e8]',
  red: 'bg-red-50 text-red-700 ring-red-200',
};
export type Tone = keyof typeof TONES;

export const Badge = ({
  tone = 'neutral',
  className,
  ...props
}: ComponentProps<'span'> & { tone?: Tone }) => (
  <span
    className={cn(
      'inline-flex items-center rounded-full px-3 py-1 text-[0.8125rem] font-semibold whitespace-nowrap ring-1 ring-inset',
      TONES[tone],
      className,
    )}
    {...props}
  />
);
