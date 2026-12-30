import { cn } from '../lib/utils';

interface BrandProps {
  /** For dark backgrounds */
  light?: boolean;
  className?: string;
}

/** The size of the text sets the size of the whole mark. */
export const Brand = ({ light = false, className }: BrandProps) => (
  <span
    className={cn(
      'inline-flex items-center gap-[0.42em] text-[2.125rem] leading-none font-extrabold tracking-[-0.035em] whitespace-nowrap',
      light ? 'text-white' : 'text-ink',
      className,
    )}
  >
    <img src="/logo.svg" alt="" className="size-[1.6em]" />
    SPTCloud
  </span>
);
