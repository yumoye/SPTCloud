import { Select as Primitive } from 'radix-ui';
import { cn } from '../../lib/utils';
import { controlClasses } from './input';

interface SelectProps {
  id?: string;
  value: string | undefined;
  onChange: (value: string) => void;
  options: { value: string; label: string }[];
  /** The text while nothing is selected */
  placeholder?: string;
  'aria-label'?: string;
}

export function Select({ id, value, onChange, options, placeholder, ...props }: SelectProps) {
  return (
    <Primitive.Root value={value ?? ''} onValueChange={onChange} disabled={!options.length}>
      <Primitive.Trigger
        id={id}
        className={cn(
          controlClasses,
          'group flex cursor-pointer items-center justify-between gap-3 text-left data-placeholder:text-slate-400 data-[state=open]:border-primary data-[state=open]:ring-4 data-[state=open]:ring-primary/15 disabled:cursor-default',
        )}
        {...props}
      >
        <span className="truncate">
          <Primitive.Value placeholder={placeholder} />
        </span>
        <Primitive.Icon className="text-slate-400 transition-transform group-data-[state=open]:rotate-180">
          <svg className="size-4" viewBox="0 0 16 16" fill="none" stroke="currentColor">
            <path
              d="m4 6 4 4 4-4"
              strokeWidth="1.75"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </Primitive.Icon>
      </Primitive.Trigger>
      <Primitive.Portal>
        <Primitive.Content
          position="popper"
          sideOffset={6}
          className="z-50 max-h-[min(20rem,var(--radix-select-content-available-height))] w-(--radix-select-trigger-width) animate-pop overflow-hidden rounded-xl border border-slate-200 bg-white shadow-pop"
        >
          <Primitive.Viewport className="p-1.5">
            {options.map((option) => (
              <Primitive.Item
                key={option.value}
                value={option.value}
                className="cursor-pointer rounded-lg px-3 py-2.5 text-[0.9375rem] break-all outline-none data-highlighted:bg-blue-50 data-highlighted:text-primary data-[state=checked]:font-semibold data-[state=checked]:text-primary"
              >
                <Primitive.ItemText>{option.label}</Primitive.ItemText>
              </Primitive.Item>
            ))}
          </Primitive.Viewport>
        </Primitive.Content>
      </Primitive.Portal>
    </Primitive.Root>
  );
}
