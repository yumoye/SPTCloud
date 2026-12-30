import { cva, type VariantProps } from 'class-variance-authority';
import { Slot } from 'radix-ui';
import type { ComponentProps } from 'react';
import { cn } from '../../lib/utils';
import { Spinner } from './spinner';

const buttonVariants = cva(
  'inline-flex shrink-0 cursor-pointer items-center justify-center gap-2 rounded-xl font-semibold whitespace-nowrap transition-all duration-150 outline-none focus-visible:ring-4 focus-visible:ring-primary/30 active:translate-y-px disabled:pointer-events-none disabled:shadow-none',
  {
    variants: {
      variant: {
        primary:
          'bg-linear-to-b from-[#2f6fe4] to-primary text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.25),0_1px_2px_rgb(13_42_110/0.35),0_6px_16px_-6px_rgb(26_79_180/0.6)] hover:from-[#3d7cf0] hover:to-[#1f59c8] disabled:from-slate-200 disabled:to-slate-200 disabled:text-slate-400',
        outline:
          'border border-slate-300 bg-white text-ink shadow-xs hover:border-primary/50 hover:bg-blue-50/60 hover:text-primary disabled:border-slate-200 disabled:bg-slate-50 disabled:text-slate-400',
        danger:
          'border border-red-200 bg-red-50 text-red-700 hover:border-red-300 hover:bg-red-100 disabled:border-slate-200 disabled:bg-slate-50 disabled:text-slate-400',
        destructive: 'bg-red-600 text-white shadow-sm hover:bg-red-700',
        ghost: 'text-muted hover:bg-slate-100 hover:text-ink disabled:text-slate-300',
        light: 'bg-white text-navy shadow-lg shadow-black/20 hover:bg-blue-50',
        glass:
          'border border-white/25 bg-white/10 text-white hover:border-white/40 hover:bg-white/20',
      },
      size: {
        sm: 'h-9 rounded-lg px-3.5 text-sm',
        md: 'h-11 px-5 text-[0.9375rem]',
        lg: 'h-13 px-7 text-base',
      },
    },
    defaultVariants: { variant: 'outline', size: 'md' },
  },
);

export interface ButtonProps extends ComponentProps<'button'>, VariantProps<typeof buttonVariants> {
  /** Gives the look of a button to its child, such as a link. */
  asChild?: boolean;
  loading?: boolean;
}

export function Button({
  className,
  variant,
  size,
  asChild,
  loading,
  disabled,
  children,
  ...props
}: ButtonProps) {
  const classes = cn(buttonVariants({ variant, size }), className);
  if (asChild) {
    return (
      <Slot.Root className={classes} {...props}>
        {children}
      </Slot.Root>
    );
  }
  return (
    <button type="button" className={classes} disabled={disabled || loading} {...props}>
      {loading && <Spinner className="size-4" />}
      {children}
    </button>
  );
}
