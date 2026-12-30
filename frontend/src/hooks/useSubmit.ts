import { useState } from 'react';
import type { FieldPath, FieldValues, UseFormReturn } from 'react-hook-form';
import { toast } from 'sonner';
import type { ApiError } from '../api';
import { t } from '../i18n';

/** Validates a form, runs an action with its values, and reports the result. */
export function useSubmit<T extends FieldValues>(form: UseFormReturn<T>) {
  const [pending, setPending] = useState<string>();

  const submit = async (name: string, action: (values: T) => Promise<unknown>, done?: string) => {
    // An earlier answer of the server must not block the next attempt.
    form.clearErrors();
    if (!(await form.trigger(undefined, { shouldFocus: true }))) {
      toast.error(t('common.invalid'));
      return false;
    }
    setPending(name);
    try {
      await action(form.getValues());
      if (done) toast.success(done);
      return true;
    } catch (error) {
      const { fields = {} } = error as Partial<ApiError>;
      for (const [key, message] of Object.entries(fields)) {
        form.setError(key as FieldPath<T>, { message });
      }
      // Not every parameter has room for a text next to it, so the message names the first problem.
      toast.error(Object.values(fields)[0] ?? (error as Error).message);
      return false;
    } finally {
      setPending(undefined);
    }
  };

  return { submit, pending };
}
