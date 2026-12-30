import { Switch as Primitive } from 'radix-ui';

interface SwitchProps {
  id?: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}

export const Switch = ({ id, checked, onChange }: SwitchProps) => (
  <Primitive.Root
    id={id}
    checked={checked}
    onCheckedChange={onChange}
    className="my-2 block h-7 w-12 cursor-pointer rounded-full bg-slate-300 p-0.5 transition outline-none focus-visible:ring-4 focus-visible:ring-primary/30 data-[state=checked]:bg-primary"
  >
    <Primitive.Thumb className="block size-6 rounded-full bg-white shadow-sm transition-transform data-[state=checked]:translate-x-5" />
  </Primitive.Root>
);
