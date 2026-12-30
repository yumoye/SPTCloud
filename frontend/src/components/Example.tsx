import { ApiError } from '../api';
import { t } from '../i18n';
import { Badge } from './ui/badge';

/** Marks what is not a result of the user. */
export const ExampleBadge = () => <Badge tone="example">{t('example.badge')}</Badge>;

export const ExampleNote = ({ children }: { children: string }) => (
  <p className="text-[0.9375rem] text-muted">{children}</p>
);

/** The GPU server is off. The notice above the page says so, and how to start it. */
export const isOff = (error: Error | undefined) =>
  error instanceof ApiError && error.code === 'instance_off';
