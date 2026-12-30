import { Tooltip as Primitive } from 'radix-ui';
import type { ReactNode } from 'react';

export const TooltipProvider = Primitive.Provider;

/** Explains its child on hover and on keyboard focus. */
export const Tooltip = ({ text, children }: { text: string; children: ReactNode }) => (
  <Primitive.Root>
    <Primitive.Trigger asChild>{children}</Primitive.Trigger>
    <Primitive.Portal>
      <Primitive.Content
        sideOffset={8}
        className="z-50 max-w-72 animate-pop rounded-lg bg-navy px-3 py-2 text-sm text-white shadow-pop"
      >
        {text}
      </Primitive.Content>
    </Primitive.Portal>
  </Primitive.Root>
);
