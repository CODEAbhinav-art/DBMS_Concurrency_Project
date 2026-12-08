import React from 'react';
import type { Coach } from '../../types';

interface CoachSelectorProps {
  coaches: Coach[];
  selectedCoachId: string;
  onSelectCoach: (coach: Coach) => void;
}

export const CoachSelector: React.FC<CoachSelectorProps> = ({
  coaches,
  selectedCoachId,
  onSelectCoach,
}) => {
  return (
    <div
      role="tablist"
      aria-label="Coach selection"
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: 'var(--space-2)',
        marginBottom: 'var(--space-4)',
        paddingBottom: 'var(--space-3)',
        borderBottom: '1px solid var(--color-border-default)',
        overflowX: 'auto',
      }}
    >
      <span
        style={{
          fontSize: 'var(--text-xs)',
          fontWeight: 'var(--weight-semibold)',
          color: 'var(--color-text-secondary)',
          marginRight: 'var(--space-2)',
          whiteSpace: 'nowrap',
        }}
      >
        Coach:
      </span>

      {coaches.map((coach) => {
        const isSelected = coach.id === selectedCoachId;
        const isSoldOut = coach.availableSeats === 0;

        return (
          <button
            key={coach.id}
            role="tab"
            aria-selected={isSelected}
            disabled={isSoldOut}
            onClick={() => onSelectCoach(coach)}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 'var(--space-2)',
              padding: 'var(--space-1) var(--space-3)',
              borderRadius: 'var(--radius-lg)',
              border: isSelected
                ? '1px solid var(--color-accent-primary)'
                : '1px solid var(--color-border-default)',
              backgroundColor: isSelected
                ? 'var(--color-accent-primary-subtle)'
                : 'var(--color-bg-surface)',
              color: isSelected
                ? 'var(--color-accent-primary-text)'
                : isSoldOut
                ? 'var(--color-text-disabled)'
                : 'var(--color-text-primary)',
              cursor: isSoldOut ? 'not-allowed' : 'pointer',
              fontSize: 'var(--text-sm)',
              fontWeight: 'var(--weight-medium)',
              transition: 'all var(--duration-fast)',
              opacity: isSoldOut ? 0.5 : 1,
            }}
          >
            <span className="font-mono" style={{ fontWeight: 'var(--weight-semibold)' }}>
              {coach.code}
            </span>
            <span
              style={{
                fontSize: 'var(--text-xs)',
                color: isSelected ? 'var(--color-accent-primary)' : 'var(--color-text-secondary)',
              }}
            >
              ({coach.coachClass})
            </span>
            <span
              style={{
                fontSize: '11px',
                padding: '1px 5px',
                borderRadius: 'var(--radius-full)',
                backgroundColor: isSelected ? '#FFFFFF' : 'var(--color-bg-subtle)',
                color: coach.availableSeats > 0 ? 'var(--color-status-available-fg)' : 'var(--color-text-disabled)',
              }}
            >
              {coach.availableSeats} open
            </span>
          </button>
        );
      })}
    </div>
  );
};
