import { Component, type ReactNode } from 'react';
import { t } from '../i18n';
import { Message } from './Message';
import { Button } from './ui/button';

export class ErrorBoundary extends Component<{ children: ReactNode }, { error?: Error }> {
  state: { error?: Error } = {};

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    return (
      <Message title={t('app.crash')} text={error.message}>
        <Button onClick={() => window.location.reload()}>{t('app.retry')}</Button>
      </Message>
    );
  }
}
