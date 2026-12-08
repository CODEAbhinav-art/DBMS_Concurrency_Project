import type { SeatPosition } from '../types';

/**
 * Single source of truth for seat berth positioning and formatting.
 * 
 * Column mapping:
 * - A: Cabin Window
 * - B: Cabin Aisle
 * - C: Cabin Aisle
 * - D: Cabin Window
 * - E: Side Lower Berth
 * - F: Side Upper Berth
 */
export function getSeatPositionFromLetter(columnLetter: string): SeatPosition {
  const col = columnLetter.toUpperCase();
  switch (col) {
    case 'A':
    case 'D':
      return 'WINDOW';
    case 'B':
    case 'C':
      return 'AISLE';
    case 'E':
      return 'SIDE_LOWER';
    case 'F':
      return 'SIDE_UPPER';
    default:
      return 'MIDDLE';
  }
}

export function getPriceModifierForPosition(position: SeatPosition): number {
  switch (position) {
    case 'WINDOW':
    case 'SIDE_LOWER':
      return 50; // Premium preference for window and side lower berths
    case 'AISLE':
    case 'SIDE_UPPER':
    case 'MIDDLE':
    default:
      return 0; // Standard base berth pricing
  }
}

export function formatSeatPosition(position: SeatPosition): string {
  switch (position) {
    case 'WINDOW':
      return 'Window';
    case 'AISLE':
      return 'Aisle';
    case 'SIDE_LOWER':
      return 'Side Lower';
    case 'SIDE_UPPER':
      return 'Side Upper';
    case 'MIDDLE':
      return 'Middle';
    default:
      return 'Standard';
  }
}

export function getSeatBerthLabel(seatNumber: string): string {
  const col = seatNumber.trim().slice(-1).toUpperCase();
  const position = getSeatPositionFromLetter(col);
  return formatSeatPosition(position);
}
