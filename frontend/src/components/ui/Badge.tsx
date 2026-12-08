import React from 'react';

export type BadgeVariant = 
  | 'available' 
  | 'held' 
  | 'booked'
  | 'disabled'
  | 'confirmed' 
  | 'expired' 
  | 'cancelled' 
  | 'conflict'
  | 'neutral';

interface BadgeProps {
  variant?: BadgeVariant;
  children: React.ReactNode;
  showDot?: boolean;
  className?: string;
}

const variantStyles: Record<BadgeVariant, { bg: string; border: string; text: string; dot: string }> = {
  available: {
    bg: 'var(--color-status-available-bg)',
    border: 'var(--color-status-available-border)',
    text: 'var(--color-status-available-text)',
    dot: 'var(--color-status-available-fg)',
  },
  held: {
    bg: 'var(--color-status-held-bg)',
    border: 'var(--color-status-held-border)',
    text: 'var(--color-status-held-text)',
    dot: 'var(--color-status-held-fg)',
  },
  booked: {
    bg: 'var(--color-bg-muted)',
    border: 'var(--color-border-strong)',
    text: 'var(--color-text-secondary)',
    dot: 'var(--color-text-disabled)',
  },
  disabled: {
    bg: 'var(--color-bg-subtle)',
    border: 'var(--color-border-default)',
    text: 'var(--color-text-disabled)',
    dot: 'var(--color-text-disabled)',
  },
  confirmed: {
    bg: 'var(--color-status-confirmed-bg)',
    border: 'var(--color-status-confirmed-border)',
    text: 'var(--color-status-confirmed-text)',
    dot: 'var(--color-status-confirmed-fg)',
  },
  expired: {
    bg: 'var(--color-status-expired-bg)',
    border: 'var(--color-status-expired-border)',
    text: 'var(--color-status-expired-text)',
    dot: 'var(--color-status-expired-fg)',
  },
  cancelled: {
    bg: 'var(--color-status-cancelled-bg)',
    border: 'var(--color-status-cancelled-border)',
    text: 'var(--color-status-cancelled-text)',
    dot: 'var(--color-status-cancelled-fg)',
  },
  conflict: {
    bg: 'var(--color-status-conflict-bg)',
    border: 'var(--color-status-conflict-border)',
    text: 'var(--color-status-conflict-text)',
    dot: 'var(--color-status-conflict-fg)',
  },
  neutral: {
    bg: 'var(--color-bg-subtle)',
    border: 'var(--color-border-default)',
    text: 'var(--color-text-secondary)',
    dot: 'var(--color-text-disabled)',
  },
};

export const Badge: React.FC<BadgeProps> = ({
  variant = 'neutral',
  children,
  showDot = true,
}) => {
  const s = variantStyles[variant] || variantStyles.neutral;

  return (
    <span
      role="status"
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: 'var(--space-1)',
        padding: '2px var(--space-2)',
        backgroundColor: s.bg,
        border: `1px solid ${s.border}`,
        borderRadius: 'var(--radius-md)',
        color: s.text,
        fontSize: 'var(--text-xs)',
        fontWeight: 'var(--weight-medium)',
        lineHeight: 1.3,
        whiteSpace: 'nowrap',
      }}
    >
      {showDot && (
        <span
          style={{
            width: '6px',
            height: '6px',
            borderRadius: 'var(--radius-full)',
            backgroundColor: s.dot,
            flexShrink: 0,
          }}
        />
      )}
      {children}
    </span>
  );
};
