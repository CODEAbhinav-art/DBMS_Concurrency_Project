import React from 'react';
import { useHoldTimer } from '../../hooks/useHoldTimer';

interface HoldCountdownProps {
  expiresAt: string;
  seatNumber: string;
  onExpire?: () => void;
}

export const HoldCountdown: React.FC<HoldCountdownProps> = ({
  expiresAt,
  seatNumber,
  onExpire,
}) => {
  const {
    formattedTime,
    percentageRemaining,
    isExpired,
    statusColor,
  } = useHoldTimer(expiresAt, onExpire);

  let barColor = 'var(--color-status-available-fg)';
  if (statusColor === 'amber') barColor = 'var(--color-status-held-fg)';
  if (statusColor === 'red') barColor = 'var(--color-status-expired-fg)';

  return (
    <div
      role="region"
      aria-label="Reservation hold countdown"
      style={{
        margin: 'var(--space-4) 0',
        padding: 'var(--space-4)',
        backgroundColor: 'var(--color-status-held-bg)',
        border: '1px solid var(--color-status-held-border)',
        borderRadius: 'var(--radius-xl)',
        display: 'flex',
        flexDirection: 'column',
        gap: 'var(--space-3)',
      }}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
        <div>
          <div
            style={{
              fontSize: 'var(--text-xs)',
              fontWeight: 'var(--weight-semibold)',
              color: 'var(--color-status-held-text)',
            }}
          >
            {isExpired ? 'Hold expired' : `Seat ${seatNumber} is reserved on hold`}
          </div>
          <div
            style={{
              fontSize: 'var(--text-xs)',
              color: 'var(--color-status-held-text)',
              opacity: 0.85,
              marginTop: '2px',
            }}
          >
            {isExpired
              ? 'This seat was released back to open inventory'
              : 'Complete booking before timer runs out'}
          </div>
        </div>

        <div
          className="font-mono"
          aria-live="polite"
          style={{
            fontSize: 'var(--text-2xl)',
            fontWeight: 'var(--weight-bold)',
            color: statusColor === 'red' ? 'var(--color-status-expired-text)' : 'var(--color-status-held-text)',
            letterSpacing: '-0.02em',
          }}
        >
          {formattedTime}
        </div>
      </div>

      {/* Progress track */}
      <div
        style={{
          width: '100%',
          height: '5px',
          backgroundColor: 'var(--color-status-held-border)',
          borderRadius: 'var(--radius-full)',
          overflow: 'hidden',
        }}
      >
        <div
          style={{
            height: '100%',
            backgroundColor: barColor,
            width: `${percentageRemaining}%`,
            transition: 'width 1s linear, background-color var(--duration-normal)',
            borderRadius: 'var(--radius-full)',
          }}
        />
      </div>
    </div>
  );
};
