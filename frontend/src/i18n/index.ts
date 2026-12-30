import { en, type MessageId } from './en';

export type { MessageId } from './en';

/** Returns a text of the interface and fills in its {placeholders}. */
export const t = (id: MessageId, values: Record<string, string | number> = {}): string =>
  en[id].replace(/\{(\w+)\}/g, (_, key) => String(values[key]));
