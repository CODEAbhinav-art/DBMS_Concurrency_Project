import React from 'react';
import type { SegmentCoachSummary, SegmentSeatItem } from '../../types/railway';
import { Skeleton } from '../../components/ui/Skeleton';

interface SegmentSeatGridProps {
  coach: SegmentCoachSummary;
  selectedRunSeatIds: string[];
  onToggleSeat: (seat: SegmentSeatItem) => void;
  isLoading?: boolean;
}

const SEAT_COLORS = {
  AVAILABLE: {
    bg: 'var(--color-status-available-bg)',
    border: 'var(--color-status-available-border)',
    text: 'var(--color-status-available-text)',
  },
  SELECTED: {
    bg: 'var(--color-accent-primary)',
    border: 'var(--color-accent-primary-hover)',
    text: '#FFFFFF',
  },
  HELD: {
    bg: 'var(--color-status-held-bg)',
    border: 'var(--color-status-held-border)',
    text: 'var(--color-status-held-text)',
  },
  BOOKED: {
    bg: 'var(--color-bg-muted)',
    border: 'var(--color-border-strong)',
    text: 'var(--color-text-disabled)',
  },
  DISABLED: {
    bg: 'var(--color-bg-base)',
    border: 'var(--color-border-default)',
    text: 'var(--color-text-disabled)',
  },
} as const;

export const SegmentSeatGrid: React.FC<SegmentSeatGridProps> = ({
  coach,
  selectedRunSeatIds,
  onToggleSeat,
  isLoading = false,
}) => {
  if (isLoading) {
    return (
      <div style={{ padding: 'var(--space-6)', display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
        <Skeleton width="200px" height="20px" />
        <Skeleton width="100%" height="220px" />
      </div>
    );
  }

  const rowsMap = new Map<number, SegmentSeatItem[]>();
  coach.seats.forEach((seat) => {
    const list = rowsMap.get(seat.rowNumber) || [];
    list.push(seat);
    rowsMap.set(seat.rowNumber, list);
  });

  const rowNumbers = Array.from(rowsMap.keys()).sort((a, b) => a - b);
  const hasSideBerths = coach.columnsPerRow >= 6 || coach.seats.some((s) => s.columnCode === 'E' || s.columnCode === 'F');

  const renderCell = (seat: SegmentSeatItem | undefined) => {
    if (!seat) return <div style={{ width: 'var(--seat-size)', height: 'var(--seat-size)' }} />;

    const isSelected = selectedRunSeatIds.includes(seat.runSeatId);
    const isSelectable = seat.segmentStatus === 'AVAILABLE' && seat.isEnabled;
    const palette = isSelected ? SEAT_COLORS.SELECTED : SEAT_COLORS[seat.segmentStatus];
    const hasPartialOtherSegments = seat.segmentStatus === 'AVAILABLE' && seat.occupiedSegments.length > 0;

    const segDesc =
      seat.occupiedSegments.length > 0
        ? ` | Other segments: ${seat.occupiedSegments
            .map((o) => `${o.fromStationCode}->${o.toStationCode} (${o.status})`)
            .join(', ')}`
        : '';

    return (
      <button
        key={seat.runSeatId}
        type="button"
        disabled={!isSelectable}
        onClick={() => isSelectable && onToggleSeat(seat)}
        title={`${coach.coachCode}-${seat.seatNumber} · ${seat.berthType} · ${seat.segmentStatus}${segDesc}`}
        aria-label={`Seat ${coach.coachCode}-${seat.seatNumber}, ${seat.berthType}, ${isSelected ? 'Selected' : seat.segmentStatus}`}
        className="font-mono"
        style={{
          position: 'relative',
          width: 'var(--seat-size)',
          height: 'var(--seat-size)',
          borderRadius: 'var(--radius-md)',
          backgroundColor: palette.bg,
          border: seat.segmentStatus === 'DISABLED' ? `1px dashed ${palette.border}` : `1px solid ${palette.border}`,
          color: palette.text,
          fontSize: 'var(--text-xs)',
          fontWeight: isSelected ? 'var(--weight-semibold)' : 'var(--weight-medium)',
          display: 'inline-flex',
          alignItems: 'center',
          justifyContent: 'center',
          cursor: isSelectable ? 'pointer' : 'not-allowed',
          textDecoration: seat.segmentStatus === 'DISABLED' ? 'line-through' : 'none',
          padding: 0,
        }}
      >
        {seat.seatNumber}
        {hasPartialOtherSegments && !isSelected && (
          <span
            aria-hidden="true"
            style={{
              position: 'absolute',
              top: '2px',
              right: '2px',
              width: '5px',
              height: '5px',
              borderRadius: '9999px',
              backgroundColor: 'var(--color-accent-primary)',
            }}
          />
        )}
      </button>
    );
  };

  return (
    <div tabIndex={0} aria-label={`Coach ${coach.coachCode} segment seat layout`} style={{ overflowX: 'auto', paddingBottom: 'var(--space-2)' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--seat-gap)', marginBottom: 'var(--space-2)' }}>
        <div style={{ width: '24px' }} />
        <div className="font-mono" style={{ width: 'var(--seat-size)', textAlign: 'center', fontSize: 'var(--text-xs)', color: 'var(--color-text-disabled)' }}>A</div>
        <div className="font-mono" style={{ width: 'var(--seat-size)', textAlign: 'center', fontSize: 'var(--text-xs)', color: 'var(--color-text-disabled)' }}>B</div>
        <div style={{ width: 'var(--seat-aisle-width)' }} />
        <div className="font-mono" style={{ width: 'var(--seat-size)', textAlign: 'center', fontSize: 'var(--text-xs)', color: 'var(--color-text-disabled)' }}>C</div>
        <div className="font-mono" style={{ width: 'var(--seat-size)', textAlign: 'center', fontSize: 'var(--text-xs)', color: 'var(--color-text-disabled)' }}>D</div>
        {hasSideBerths && (
          <>
            <div style={{ width: 'var(--seat-aisle-width)' }} />
            <div className="font-mono" style={{ width: 'var(--seat-size)', textAlign: 'center', fontSize: 'var(--text-xs)', color: 'var(--color-text-disabled)' }}>E</div>
            <div className="font-mono" style={{ width: 'var(--seat-size)', textAlign: 'center', fontSize: 'var(--text-xs)', color: 'var(--color-text-disabled)' }}>F</div>
          </>
        )}
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--seat-row-gap)' }}>
        {rowNumbers.map((rowNum) => {
          const rowSeats = rowsMap.get(rowNum) || [];
          const findCol = (col: string) => rowSeats.find((s) => s.columnCode === col);
          return (
            <div key={rowNum} style={{ display: 'flex', alignItems: 'center', gap: 'var(--seat-gap)' }}>
              <div className="font-mono" style={{ width: '24px', fontSize: 'var(--text-xs)', color: 'var(--color-text-disabled)' }}>
                {rowNum}
              </div>
              {renderCell(findCol('A'))}
              {renderCell(findCol('B'))}
              <div style={{ width: 'var(--seat-aisle-width)' }} />
              {renderCell(findCol('C'))}
              {renderCell(findCol('D'))}
              {hasSideBerths && (
                <>
                  <div style={{ width: 'var(--seat-aisle-width)' }} />
                  {renderCell(findCol('E'))}
                  {renderCell(findCol('F'))}
                </>
              )}
            </div>
          );
        })}
      </div>

      <div style={{ marginTop: 'var(--space-3)', fontSize: '11px', color: 'var(--color-text-secondary)' }}>
        Blue dot on an available seat indicates it is booked on a non-overlapping segment and free for your journey.
      </div>
    </div>
  );
};
