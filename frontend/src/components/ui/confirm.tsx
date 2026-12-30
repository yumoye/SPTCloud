import { AlertDialog } from 'radix-ui';
import type { ReactNode } from 'react';
import { t } from '../../i18n';
import { Button } from './button';

interface ConfirmProps {
  title: string;
  action: string;
  onConfirm: () => void;
  /** The button that opens the question */
  children: ReactNode;
}

/** Asks before something that cannot be undone. */
export const Confirm = ({ title, action, onConfirm, children }: ConfirmProps) => (
  <AlertDialog.Root>
    <AlertDialog.Trigger asChild>{children}</AlertDialog.Trigger>
    <AlertDialog.Portal>
      <AlertDialog.Overlay className="fixed inset-0 z-50 animate-fade bg-navy/50 backdrop-blur-sm" />
      <AlertDialog.Content
        aria-describedby={undefined}
        className="fixed top-1/2 left-1/2 z-50 w-[min(26rem,calc(100vw-2rem))] -translate-1/2 animate-fade rounded-2xl bg-white p-7 shadow-pop"
      >
        <AlertDialog.Title className="text-lg font-bold">{title}</AlertDialog.Title>
        <div className="mt-7 flex justify-end gap-3">
          <AlertDialog.Cancel asChild>
            <Button>{t('common.cancel')}</Button>
          </AlertDialog.Cancel>
          <AlertDialog.Action asChild>
            <Button variant="destructive" onClick={onConfirm}>
              {action}
            </Button>
          </AlertDialog.Action>
        </div>
      </AlertDialog.Content>
    </AlertDialog.Portal>
  </AlertDialog.Root>
);
