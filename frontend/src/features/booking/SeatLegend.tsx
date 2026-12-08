import React from 'react';

export const SeatLegend: React.FC = () => {
  return (
    <div
      aria-label="Seat status key"
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: 'var(--space-4)',
        marginBottom: 'var(--space-6)',
        flexWrap: 'wrap',
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-2)', fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
        <div
          style={{
            width: '14px',
            height: '14px',
            borderRadius: 'var(--radius-sm)',
            backgroundColor: 'var(--color-status-available-bg)',
            border: '1.5px solid var(--color-status-available-border)',
          }}
        />
        <span>Available</span>
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-2)', fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
        <div
          style={{
            width: '14px',
            height: '14px',
            borderRadius: 'var(--radius-sm)',
            backgroundColor: 'var(--color-accent-primary)',
            border: '1.5px solid var(--color-accent-primary-hover)',
          }}
        />
        <span>Your selection</span>
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-2)', fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
        <div
          style={{
            width: '14px',
            height: '14px',
            borderRadius: 'var(--radius-sm)',
            backgroundColor: 'var(--color-status-held-bg)',
            border: '1.5px solid var(--color-status-held-border)',
          }}
        />
        <span>On temporary hold</span>
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-2)', fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
        <div
          style={{
            width: '14px',
            height: '14px',
            borderRadius: 'var(--radius-sm)',
            backgroundColor: 'var(--color-bg-muted)',
            border: '1.5px solid var(--color-bg-muted)',
          }}
        />
        <span>Booked</span>
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-2)', fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
        <div
          style={{
            width: '14px',
            height: '14px',
            borderRadius: 'var(--radius-sm)',
            backgroundColor: 'var(--color-bg-subtle)',
            border: '1px dashed var(--color-border-strong)',
          }}
        />
        <span>Disabled</span>
      </div>
    </div>
  );
};
