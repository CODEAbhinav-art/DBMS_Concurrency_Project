import React from 'react';
import type { Seat } from '../../types';
import { formatSeatBerth } from '../../lib/formatters';

interface SeatCellProps {
  seat: Seat;
  isSelected: boolean;
  onSelect: (seat: Seat) => void;
}

export const SeatCell: React.FC<SeatCellProps> = ({
  seat,
  isSelected,
  onSelect,
}) => {
  const isAvailable = seat.inventoryStatus === 'AVAILABLE';
  const isHeld = seat.inventoryStatus === 'HELD';
  const isBooked = seat.inventoryStatus === 'BOOKED';
  const isDisabled = seat.inventoryStatus === 'DISABLED';

  const berth = formatSeatBerth(seat.seatNumber);

  let bg = 'var(--color-status-available-bg)';
  let border = 'var(--color-status-available-border)';
  let color = 'var(--color-status-available-text)';
  let cursor = 'pointer';

  if (isSelected) {
    bg = 'var(--color-accent-primary)';
    border = 'var(--color-accent-primary-hover)';
    color = '#FFFFFF';
  } else if (isHeld) {
    bg = 'var(--color-status-held-bg)';
    border = 'var(--color-status-held-border)';
    color = 'var(--color-status-held-text)';
    cursor = 'not-allowed';
  } else if (isBooked) {
    bg = 'var(--color-bg-muted)';
    border = 'var(--color-bg-muted)';
    color = 'var(--color-text-disabled)';
    cursor = 'not-allowed';
  } else if (isDisabled) {
    bg = 'var(--color-bg-subtle)';
    border = '1px dashed var(--color-border-strong)';
    color = 'var(--color-text-disabled)';
    cursor = 'not-allowed';
  }

  const handleClick = () => {
    if (isAvailable || isSelected) {
      onSelect(seat);
    }
  };

  const getAriaLabel = () => {
    if (isSelected) return `Seat ${seat.seatNumber}, ${berth}, Selected`;
    if (isHeld) return `Seat ${seat.seatNumber}, ${berth}, On temporary hold`;
    if (isBooked) return `Seat ${seat.seatNumber}, ${berth}, Booked`;
    if (isDisabled) return `Seat ${seat.seatNumber}, ${berth}, Out of service`;
    return `Seat ${seat.seatNumber}, ${berth}, Available`;
  };

  const statusLabel = isSelected
    ? 'Selected'
    : seat.inventoryStatus === 'BOOKED'
    ? 'Booked'
    : seat.inventoryStatus === 'HELD'
    ? 'On hold'
    : seat.inventoryStatus === 'DISABLED'
    ? 'Out of service'
    : 'Available';

  return (
    <button
      type="button"
      role="button"
      aria-label={getAriaLabel()}
      aria-pressed={isSelected}
      disabled={(!isAvailable && !isSelected) || isDisabled}
      onClick={handleClick}
      title={`${seat.seatNumber} (${berth}) — ${statusLabel}`}
      style={{
        width: 'var(--seat-size)',
        height: 'var(--seat-size)',
        borderRadius: 'var(--radius-md)',
        border: `1.5px solid ${border}`,
        backgroundColor: bg,
        color,
        fontFamily: 'var(--font-mono)',
        fontSize: '11px',
        fontWeight: 'var(--weight-semibold)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        cursor,
        userSelect: 'none',
        transition: 'transform var(--duration-fast), box-shadow var(--duration-fast), background-color var(--duration-fast)',
        transform: isSelected ? 'scale(1.06)' : 'scale(1)',
        boxShadow: isSelected ? 'var(--shadow-sm)' : 'none',
        flexShrink: 0,
      }}
      onMouseEnter={(e) => {
        if (isAvailable && !isSelected) {
          e.currentTarget.style.transform = 'scale(1.1)';
          e.currentTarget.style.boxShadow = 'var(--shadow-sm)';
          e.currentTarget.style.borderColor = 'var(--color-status-available-fg)';
        }
      }}
      onMouseLeave={(e) => {
        if (isAvailable && !isSelected) {
          e.currentTarget.style.transform = 'scale(1)';
          e.currentTarget.style.boxShadow = 'none';
          e.currentTarget.style.borderColor = 'var(--color-status-available-border)';
        }
      }}
    >
      {seat.seatNumber}
    </button>
  );
};
