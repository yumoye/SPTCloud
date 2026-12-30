import { cn } from '../../lib/utils';

export const Spinner = ({ className }: { className?: string }) => (
  <span
    aria-hidden="true"
    className={cn(
      'inline-block size-7 animate-spin rounded-full border-2 border-current border-r-transparent opacity-70',
      className,
    )}
  />
);

export const FullPageSpinner = () => (
  <div className="flex min-h-screen items-center justify-center text-primary">
    <Spinner className="size-9" />
  </div>
);
