import React from 'react';
import type { Seat, Coach } from '../../types';
import { SeatCell } from './SeatCell';
import { Skeleton } from '../../components/ui/Skeleton';

interface SeatGridProps {
  coach: Coach;
  seats: Seat[];
  selectedSeatId: string | null;
  onSelectSeat: (seat: Seat) => void;
  isLoading?: boolean;
}

export const SeatGrid: React.FC<SeatGridProps> = ({
  coach,
  seats,
  selectedSeatId,
  onSelectSeat,
  isLoading,
}) => {
  if (isLoading) {
    const skeletonCount = coach.totalSeats || 48;
    return (
      <div style={{ padding: 'var(--space-6)', display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
        <Skeleton width="180px" height="20px" />
        <div 
          style={{ 
            display: 'grid', 
            gridTemplateColumns: `repeat(${coach.columnsPerRow || 6}, 36px)`, 
            gap: 'var(--space-2)' 
          }}
        >
          {Array.from({ length: skeletonCount }).map((_, i) => (
            <Skeleton key={i} width="36px" height="36px" borderRadius="var(--radius-md)" />
          ))}
        </div>
      </div>
    );
  }

  // Group seats by row number
  const rowsMap = new Map<number, Seat[]>();
  seats.forEach((seat) => {
    const list = rowsMap.get(seat.rowNumber) || [];
    list.push(seat);
    rowsMap.set(seat.rowNumber, list);
  });

  const rowNumbers = Array.from(rowsMap.keys()).sort((a, b) => a - b);
  const hasSideBerths = coach.columnsPerRow >= 6 || seats.some((s) => s.columnLetter === 'E' || s.columnLetter === 'F');

  return (
    <div tabIndex={0} aria-label={`Coach ${coach.code} seat layout grid`} style={{ overflowX: 'auto', paddingBottom: 'var(--space-2)' }}>
      {/* Column labels */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: 'var(--seat-gap)',
          marginBottom: 'var(--space-2)',
        }}
      >
        <div style={{ width: '24px' }} /> {/* Space for row number */}
        <div className="font-mono" style={{ width: 'var(--seat-size)', textAlign: 'center', fontSize: 'var(--text-xs)', color: 'var(--color-text-disabled)' }}>A</div>
        <div className="font-mono" style={{ width: 'var(--seat-size)', textAlign: 'center', fontSize: 'var(--text-xs)', color: 'var(--color-text-disabled)' }}>B</div>
        <div style={{ width: 'var(--seat-aisle-width)' }} /> {/* Main Aisle */}
        <div className="font-mono" style={{ width: 'var(--seat-size)', textAlign: 'center', fontSize: 'var(--text-xs)', color: 'var(--color-text-disabled)' }}>C</div>
        <div className="font-mono" style={{ width: 'var(--seat-size)', textAlign: 'center', fontSize: 'var(--text-xs)', color: 'var(--color-text-disabled)' }}>D</div>
        {hasSideBerths && (
          <>
            <div style={{ width: 'var(--seat-aisle-width)' }} /> {/* Side Aisle */}
            <div className="font-mono" style={{ width: 'var(--seat-size)', textAlign: 'center', fontSize: 'var(--text-xs)', color: 'var(--color-text-disabled)' }}>E</div>
            <div className="font-mono" style={{ width: 'var(--seat-size)', textAlign: 'center', fontSize: 'var(--text-xs)', color: 'var(--color-text-disabled)' }}>F</div>
          </>
        )}
      </div>

      {/* Seat Rows */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--seat-row-gap)' }}>
        {rowNumbers.map((rowNum) => {
          const rowSeats = rowsMap.get(rowNum) || [];
          const seatA = rowSeats.find((s) => s.columnLetter === 'A');
          const seatB = rowSeats.find((s) => s.columnLetter === 'B');
          const seatC = rowSeats.find((s) => s.columnLetter === 'C');
          const seatD = rowSeats.find((s) => s.columnLetter === 'D');
          const seatE = rowSeats.find((s) => s.columnLetter === 'E');
          const seatF = rowSeats.find((s) => s.columnLetter === 'F');

          return (
            <div
              key={rowNum}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 'var(--seat-gap)',
              }}
            >
              {/* Row number label */}
              <div
                className="font-mono"
                style={{
                  width: '24px',
                  fontSize: 'var(--text-xs)',
                  color: 'var(--color-text-disabled)',
                  textAlign: 'center',
                  fontWeight: 'var(--weight-medium)',
                  flexShrink: 0,
                }}
              >
                {rowNum}
              </div>

              {/* Main Cabin: Left Bay */}
              {seatA && <SeatCell seat={seatA} isSelected={seatA.id === selectedSeatId} onSelect={onSelectSeat} />}
              {seatB && <SeatCell seat={seatB} isSelected={seatB.id === selectedSeatId} onSelect={onSelectSeat} />}

              {/* Main Aisle Gap */}
              <div style={{ width: 'var(--seat-aisle-width)', flexShrink: 0 }} />

              {/* Main Cabin: Right Bay */}
              {seatC && <SeatCell seat={seatC} isSelected={seatC.id === selectedSeatId} onSelect={onSelectSeat} />}
              {seatD && <SeatCell seat={seatD} isSelected={seatD.id === selectedSeatId} onSelect={onSelectSeat} />}

              {/* Side Berths Bay (if 6-seat layout) */}
              {hasSideBerths && (
                <>
                  <div style={{ width: 'var(--seat-aisle-width)', flexShrink: 0 }} />
                  {seatE && <SeatCell seat={seatE} isSelected={seatE.id === selectedSeatId} onSelect={onSelectSeat} />}
                  {seatF && <SeatCell seat={seatF} isSelected={seatF.id === selectedSeatId} onSelect={onSelectSeat} />}
                </>
              )}
            </div>
          );
        })}
      </div>

      {/* Grid footer info */}
      <div
        style={{
          marginTop: 'var(--space-6)',
          paddingTop: 'var(--space-4)',
          borderTop: '1px solid var(--color-border-default)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          fontSize: 'var(--text-xs)',
          color: 'var(--color-text-secondary)',
          flexWrap: 'wrap',
          gap: 'var(--space-2)',
        }}
      >
        <span>
          Layout: {hasSideBerths ? '2+2 Cabin with Side Berths' : '2+2 Coupe'} &nbsp;·&nbsp; Coach {coach.code} ({coach.coachClass})
        </span>
        <span className="font-mono">
          Rendered positions: {seats.length} of {coach.totalSeats} berths
        </span>
      </div>
    </div>
  );
};
