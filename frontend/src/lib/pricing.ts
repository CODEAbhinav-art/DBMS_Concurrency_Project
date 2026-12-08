/**
 * SeatLock Centralized Pricing Engine
 * 
 * Single source of truth for fare calculation, fee structure, and payment simulation.
 * Ensures trip results, booking summary, and confirmation screens always match.
 */

export interface FareBreakdown {
  baseFare: number;           // Train journey base fare
  berthModifier: number;      // Berth preference fee (e.g. ₹50 for Window or Side Lower, ₹0 for Aisle / Side Upper)
  reservationFee: number;     // Standard IRCTC/reservation fee (fixed ₹50)
  serviceFee: number;         // Platform/processing fee (fixed ₹100)
  totalFare: number;          // Exact sum: baseFare + berthModifier + reservationFee + serviceFee
}

export const FIXED_RESERVATION_FEE = 50;
export const FIXED_SERVICE_FEE = 100;

/**
 * Calculates deterministic fare breakdown for a trip and seat combination.
 */
export function calculatePricing(baseFare: number, berthModifier = 0): FareBreakdown {
  const reservationFee = FIXED_RESERVATION_FEE;
  const serviceFee = FIXED_SERVICE_FEE;
  const totalFare = baseFare + berthModifier + reservationFee + serviceFee;

  return {
    baseFare,
    berthModifier,
    reservationFee,
    serviceFee,
    totalFare,
  };
}
