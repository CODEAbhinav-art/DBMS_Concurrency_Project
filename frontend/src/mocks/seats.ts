import type { Seat, SeatInventoryStatus } from '../types';
import { getSeatPositionFromLetter, getPriceModifierForPosition } from '../lib/seatClassification';

export function generateMockSeats(
  tripId: string, 
  coachId: string, 
  coachCode: string,
  rows = 8,
  columnsPerRow = 6
): Seat[] {
  const seats: Seat[] = [];

  // Determine columns based on coach layout
  let columns: string[] = ['A', 'B', 'C', 'D', 'E', 'F'];
  if (columnsPerRow === 4) {
    columns = ['A', 'B', 'C', 'D'];
  }

  // Pre-configured deterministic distributions for mock coaches
  // Coach B2: 48 total, 25 AVAILABLE, 5 HELD, 16 BOOKED, 2 DISABLED
  const bookedSetB2 = new Set([
    '1A', '1D', '2A', '2D', '3A', '3B', '3F', 
    '4C', '5D', '6A', '6F', '7C', '7D', '8A', '8C', '8F'
  ]); // 16 seats
  const heldSetB2 = new Set(['2C', '3E', '4B', '6E', '8B']); // 5 seats
  const disabledSetB2 = new Set(['1F', '4F']); // 2 seats

  // Coach A1: 24 total, 0 AVAILABLE (All BOOKED)
  const isA1 = coachCode === 'A1';

  for (let r = 1; r <= rows; r++) {
    for (const col of columns) {
      const seatNumber = `${r}${col}`;
      const position = getSeatPositionFromLetter(col);
      const priceModifier = getPriceModifierForPosition(position);

      let inventoryStatus: SeatInventoryStatus = 'AVAILABLE';

      if (isA1) {
        inventoryStatus = 'BOOKED';
      } else {
        if (bookedSetB2.has(seatNumber)) {
          inventoryStatus = 'BOOKED';
        } else if (heldSetB2.has(seatNumber)) {
          inventoryStatus = 'HELD';
        } else if (disabledSetB2.has(seatNumber)) {
          inventoryStatus = 'DISABLED';
        } else {
          inventoryStatus = 'AVAILABLE';
        }
      }

      seats.push({
        id: `SEAT-${coachCode}-${seatNumber}`,
        tripId,
        coachId,
        coachCode,
        seatNumber,
        rowNumber: r,
        columnLetter: col,
        position,
        inventoryStatus,
        priceModifier,
        heldExpiresAt: inventoryStatus === 'HELD' ? new Date(Date.now() + 8 * 60 * 1000).toISOString() : null,
      });
    }
  }

  return seats;
}
