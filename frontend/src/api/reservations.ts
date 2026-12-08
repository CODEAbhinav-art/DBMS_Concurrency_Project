import { apiClient } from './client';
import type { 
  ReservationHoldRequest, 
  ReservationHoldResponse, 
  Reservation, 
  ReservationConfirmRequest 
} from '../types';
import { MOCK_TRIPS } from '../mocks/trips';
import { calculatePricing } from '../lib/pricing';
import { getSeatPositionFromLetter, getPriceModifierForPosition } from '../lib/seatClassification';

const USE_MOCKS = import.meta.env.VITE_USE_MOCK_DATA !== 'false';

/**
 * In-memory store for active demo holds
 */
const mockReservationsStore = new Map<string, Reservation>();

export async function listReservations(includeAll = false): Promise<Reservation[]> {
  if (USE_MOCKS) return Array.from(mockReservationsStore.values());
  const query = includeAll ? '?all=true' : '';
  return apiClient<Reservation[]>(`/reservations${query}`);
}

/**
 * POST /api/v1/reservations
 * Creates a 10-minute temporary seat hold with centralized pricing & seat classification
 */
export async function createReservationHold(data: ReservationHoldRequest, idempotencyKey: string): Promise<ReservationHoldResponse> {
  if (USE_MOCKS) {
    await new Promise((r) => setTimeout(r, 250));
    
    const reservationId = `SL-${new Date().getFullYear()}-${Math.floor(10000000 + Math.random() * 90000000)}`;
    const expiresAt = new Date(Date.now() + 10 * 60 * 1000).toISOString();
    
    const trip = MOCK_TRIPS.find((t) => t.id === data.tripId) || MOCK_TRIPS[0];
    const coachCode = data.coachCode || 'B2';
    const seatNumber = data.seatNumber || data.seatId.split('-').pop() || '1E';
    
    // Centralized seat position determination
    const seatPosition = data.position || getSeatPositionFromLetter(seatNumber.slice(-1));
    const priceModifier = data.priceModifier ?? getPriceModifierForPosition(seatPosition);

    // Single source of truth pricing calculation
    const pricing = calculatePricing(trip.baseFare, priceModifier);

    const newReservation: Reservation = {
      id: reservationId,
      reservationId,
      trip,
      coachCode,
      seatNumber,
      seatPosition,
      passenger: data.passenger,
      status: 'HELD',
      createdAt: new Date().toISOString(),
      heldExpiresAt: expiresAt,
      confirmedAt: null,
      fareBreakdown: {
        baseFare: pricing.baseFare,
        berthModifier: pricing.berthModifier,
        reservationFee: pricing.reservationFee,
        serviceFee: pricing.serviceFee,
        total: pricing.totalFare,
      },
    };

    mockReservationsStore.set(reservationId, newReservation);

    return {
      reservationId,
      tripId: data.tripId,
      seatId: data.seatId,
      seatNumber,
      coachCode,
      seatPosition,
      passenger: data.passenger,
      status: 'HELD',
      holdExpiresAt: expiresAt,
      totalFare: pricing.totalFare,
      currency: trip.currency,
    };
  }

  return apiClient<ReservationHoldResponse>('/reservations', {
    method: 'POST',
    headers: { 'Idempotency-Key': idempotencyKey },
    body: JSON.stringify(data),
  });
}

/**
 * GET /api/v1/reservations/{id}
 * Fetches reservation details by ID
 */
export async function fetchReservationById(id: string): Promise<Reservation> {
  if (USE_MOCKS) {
    await new Promise((r) => setTimeout(r, 150));
    const res = mockReservationsStore.get(id);
    if (!res) {
      throw new Error(`Reservation ${id} not found`);
    }
    return res;
  }

  return apiClient<Reservation>(`/reservations/${id}`);
}

/**
 * POST /api/v1/reservations/{id}/confirm
 * Commits a held reservation to confirmed status
 */
export async function confirmReservation(
  reservationId: string, 
  data?: ReservationConfirmRequest
): Promise<Reservation> {
  if (USE_MOCKS) {
    await new Promise((r) => setTimeout(r, 300));
    const res = mockReservationsStore.get(reservationId);
    if (!res) {
      // Deterministic fallback using centralized pricing & classification
      const trip = MOCK_TRIPS[0];
      const seatPosition = getSeatPositionFromLetter('E'); // Side Lower
      const pricing = calculatePricing(trip.baseFare, getPriceModifierForPosition(seatPosition));

      const fallback: Reservation = {
        id: reservationId,
        reservationId,
        trip,
        coachCode: 'B2',
        seatNumber: '1E',
        seatPosition,
        passenger: { fullName: 'Arjun Mehta', email: 'arjun@example.com' },
        status: 'CONFIRMED',
        createdAt: new Date().toISOString(),
        confirmedAt: new Date().toISOString(),
        heldExpiresAt: null,
        fareBreakdown: {
          baseFare: pricing.baseFare,
          berthModifier: pricing.berthModifier,
          reservationFee: pricing.reservationFee,
          serviceFee: pricing.serviceFee,
          total: pricing.totalFare,
        },
      };
      return fallback;
    }

    res.status = 'CONFIRMED';
    res.confirmedAt = new Date().toISOString();
    res.heldExpiresAt = null;
    return res;
  }

  return apiClient<Reservation>(`/reservations/${reservationId}/confirm`, {
    method: 'POST',
    body: JSON.stringify(data || {}),
  });
}

/**
 * DELETE /api/v1/reservations/{id}
 * Explicitly cancels an active hold or reservation
 */
export async function cancelReservationHold(reservationId: string): Promise<{ success: boolean; message: string }> {
  if (USE_MOCKS) {
    await new Promise((r) => setTimeout(r, 150));
    const res = mockReservationsStore.get(reservationId);
    if (res) {
      res.status = 'CANCELLED';
    }
    return { success: true, message: 'Reservation hold released successfully' };
  }

  return apiClient<{ success: boolean; message: string }>(`/reservations/${reservationId}`, {
    method: 'DELETE',
  });
}
