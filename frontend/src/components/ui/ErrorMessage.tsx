import React from 'react';
import { Button } from './Button';

interface ErrorMessageProps {
  title?: string;
  message: string;
  onRetry?: () => void;
  style?: React.CSSProperties;
}

export const ErrorMessage: React.FC<ErrorMessageProps> = ({
  title = 'Could not load data',
  message,
  onRetry,
  style,
}) => {
  return (
    <div
      role="alert"
      className="surface-card"
      style={{
        padding: 'var(--space-6)',
        textAlign: 'center',
        maxWidth: '440px',
        margin: 'var(--space-6) auto',
        borderLeft: '4px solid var(--color-status-expired-fg)',
        ...style,
      }}
    >
      <div
        style={{
          fontSize: 'var(--text-base)',
          fontWeight: 'var(--weight-semibold)',
          color: 'var(--color-text-primary)',
          marginBottom: 'var(--space-2)',
        }}
      >
        {title}
      </div>
      <p
        style={{
          fontSize: 'var(--text-sm)',
          color: 'var(--color-text-secondary)',
          marginBottom: onRetry ? 'var(--space-4)' : 0,
        }}
      >
        {message}
      </p>
      {onRetry && (
        <Button variant="secondary" size="sm" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  );
};
