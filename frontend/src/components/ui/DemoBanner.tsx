import React from 'react';

interface DemoBannerProps {
  message?: string;
}

export const DemoBanner: React.FC<DemoBannerProps> = ({
  message = 'Demo environment — running with realistic mock data until PostgreSQL backend APIs are connected',
}) => {
  return (
    <div
      role="status"
      style={{
        backgroundColor: 'var(--color-status-held-bg)',
        borderBottom: '1px solid var(--color-status-held-border)',
        color: 'var(--color-status-held-text)',
        fontSize: 'var(--text-xs)',
        fontWeight: 'var(--weight-medium)',
        textAlign: 'center',
        padding: 'var(--space-2) var(--space-4)',
        letterSpacing: '0.01em',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        gap: 'var(--space-2)',
      }}
    >
      <span style={{ fontSize: '14px' }}>⚡</span>
      <span>{message}</span>
    </div>
  );
};
