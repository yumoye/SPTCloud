import { type ReactElement, cloneElement, useId } from 'react';
import { type FieldError, type FieldPath, type FieldValues, get, useController, useFormContext } from 'react-hook-form';
import type { Range } from '../../api';
import { t } from '../../i18n';
import { cn } from '../../lib/utils';
import { Input, NumberInput, type NumberInputProps } from './input';
import { Select } from './select';
import { Switch } from './switch';

interface FieldProps {
  label: string;
  hint?: string;
  error?: string;
  className?: string;
  /** The control. It receives the id that connects it to the label. */
  children: ReactElement<{ id?: string; 'aria-invalid'?: boolean; 'aria-describedby'?: string }>;
}

export function Field({ label, hint, error, className, children }: FieldProps) {
  const id = useId();
  const note = error ?? hint;
  return (
    <div className={cn('min-w-0', className)}>
      <label htmlFor={id} className="mb-2 block text-sm font-semibold text-slate-700">
        {label}
      </label>
      {cloneElement(children, {
        id,
        'aria-invalid': Boolean(error),
        'aria-describedby': note && `${id}-note`,
      })}
      {note && (
        <p id={`${id}-note`} className={cn('mt-1.5 text-sm', error ? 'text-red-600' : 'text-muted')}>
          {note}
        </p>
      )}
    </div>
  );
}

const hasValue = (value: unknown) =>
  (value !== null && value !== undefined && value !== '') || t('common.required');

interface BoundProps<T extends FieldValues> {
  name: FieldPath<T>;
  label: string;
}

/** Connects a control to the form around it. */
function useBound<T extends FieldValues>(
  name: FieldPath<T>,
  validate?: (value: unknown) => string | true,
) {
  const { control } = useFormContext<T>();
  const { field, formState } = useController({ name, control, rules: { validate } });
  const error = (get(formState.errors, name) as FieldError | undefined)?.message;
  return { field, error };
}

export function TextField<T extends FieldValues>({ name, label }: BoundProps<T>) {
  const { field, error } = useBound<T>(name, hasValue);
  return (
    <Field label={label} error={error}>
      <Input spellCheck={false} {...field} />
    </Field>
  );
}

export function NumberField<T extends FieldValues>({
  name,
  label,
  ...props
}: BoundProps<T> & Pick<NumberInputProps, 'min' | 'integer'>) {
  const { field, error } = useBound<T>(name, hasValue);
  return (
    <Field label={label} error={error}>
      <NumberInput {...props} {...field} />
    </Field>
  );
}

/** A number in a table, where the header of the column is the label. */
export function NumberCell<T extends FieldValues>({ name, label }: BoundProps<T>) {
  const { field, error } = useBound<T>(name, hasValue);
  return <NumberInput aria-label={label} aria-invalid={Boolean(error)} {...field} />;
}

const isRange = (value: unknown) =>
  (Array.isArray(value) &&
    value.every((limit) => typeof limit === 'number' && limit >= 0) &&
    value[0] <= value[1]) ||
  t('common.range');

interface RangeInputProps {
  id?: string;
  'aria-invalid'?: boolean;
  label: string;
  value: Range;
  onChange: (value: Range) => void;
}

/** Two numbers in one frame: a lower and an upper limit. */
function RangeInput({ id, label, value, onChange, 'aria-invalid': invalid }: RangeInputProps) {
  const part = 'h-full rounded-none border-0 bg-transparent shadow-none focus:ring-0';
  return (
    <div
      className={cn(
        'flex h-11 items-center overflow-hidden rounded-xl border border-slate-300 bg-white shadow-xs transition focus-within:border-primary focus-within:ring-4 focus-within:ring-primary/15 hover:border-slate-400',
        invalid && 'border-red-500',
      )}
    >
      <NumberInput
        id={id}
        className={part}
        min={0}
        value={value[0]}
        onChange={(low) => onChange([low as number, value[1]])}
      />
      <span className="text-sm text-muted">{t('common.to')}</span>
      <NumberInput
        aria-label={t('common.upper', { label })}
        className={part}
        min={0}
        value={value[1]}
        onChange={(high) => onChange([value[0], high as number])}
      />
    </div>
  );
}

export function RangeField<T extends FieldValues>({ name, label }: BoundProps<T>) {
  const { field, error } = useBound<T>(name, isRange);
  return (
    <Field label={label} error={error}>
      <RangeInput label={label} value={field.value} onChange={field.onChange} />
    </Field>
  );
}

export function SelectField<T extends FieldValues>({
  name,
  label,
  options,
  placeholder,
}: BoundProps<T> & { options: { value: string; label: string }[]; placeholder?: string }) {
  const { field, error } = useBound<T>(name);
  return (
    <Field label={label} error={error}>
      <Select
        value={field.value}
        onChange={field.onChange}
        options={options}
        placeholder={placeholder}
      />
    </Field>
  );
}

export function SwitchField<T extends FieldValues>({ name, label }: BoundProps<T>) {
  const { field, error } = useBound<T>(name);
  return (
    <Field label={label} error={error}>
      <Switch checked={field.value} onChange={field.onChange} />
    </Field>
  );
}
