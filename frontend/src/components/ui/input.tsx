import { type ComponentProps, useState } from 'react';
import { cn } from '../../lib/utils';

export const controlClasses =
  'h-11 w-full min-w-0 rounded-xl border border-slate-300 bg-white px-3.5 text-[0.9375rem] text-ink shadow-xs outline-none transition placeholder:text-slate-400 hover:border-slate-400 focus:border-primary focus:ring-4 focus:ring-primary/15 aria-invalid:border-red-500 aria-invalid:ring-red-500/15 disabled:bg-slate-50';

export const Input = ({ className, ...props }: ComponentProps<'input'>) => (
  <input className={cn(controlClasses, className)} {...props} />
);

/** Writes 0.0000001 in full, where JavaScript would write 1e-7. */
const write = (value: number | null | undefined) => {
  if (value === null || value === undefined) return '';
  const text = String(value);
  return text.includes('e-') ? value.toFixed(20).replace(/0+$/, '') : text;
};

export interface NumberInputProps extends Omit<
  ComponentProps<'input'>,
  'value' | 'onChange' | 'min' | 'max'
> {
  value?: number | null;
  onChange?: (value: number | null) => void;
  min?: number;
  max?: number;
  integer?: boolean;
}

/** A field for a number. An empty or unreadable text counts as no value. */
export function NumberInput({
  value,
  onChange,
  onBlur,
  min = -Infinity,
  max = Infinity,
  integer,
  ...props
}: NumberInputProps) {
  // The text while the user is typing. It may be unfinished, such as "0." or "-".
  const [draft, setDraft] = useState<string>();
  const read = (text: string) => {
    const number = Number(text.replace(',', '.'));
    return text.trim() === '' || !Number.isFinite(number) ? null : number;
  };
  return (
    <Input
      {...props}
      inputMode={integer ? 'numeric' : 'decimal'}
      autoComplete="off"
      value={draft ?? write(value)}
      onChange={(event) => {
        setDraft(event.target.value);
        onChange?.(read(event.target.value));
      }}
      onBlur={(event) => {
        const number = draft === undefined ? null : read(draft);
        if (number !== null) {
          const allowed = Math.min(max, Math.max(min, integer ? Math.round(number) : number));
          if (allowed !== number) onChange?.(allowed);
        }
        setDraft(undefined);
        onBlur?.(event);
      }}
    />
  );
}
