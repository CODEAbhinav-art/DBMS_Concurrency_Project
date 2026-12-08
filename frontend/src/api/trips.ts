import { apiClient } from './client';
import type { Trip, Coach, Seat } from '../types';
import { MOCK_TRIPS, MOCK_COACHES } from '../mocks/trips';
import { generateMockSeats } from '../mocks/seats';

// Configurable mock mode: defaults to true during frontend development without live backend
const USE_MOCKS = import.meta.env.VITE_USE_MOCK_DATA !== 'false';

export interface TripSearchParams {
  origin?: string;
  destination?: string;
  date?: string;
  travelClass?: string;
}

/**
 * GET /api/v1/trips
 * Fetches available trips matching exact station code or city criteria
 */
export async function fetchTrips(params?: TripSearchParams): Promise<Trip[]> {
  if (USE_MOCKS) {
    await new Promise((r) => setTimeout(r, 200));
    let results = [...MOCK_TRIPS];

    // Filter by departure station / city
    if (params?.origin) {
      const orig = params.origin.trim().toUpperCase();
      if (orig === 'NDLS') {
        results = results.filter((t) => t.origin.code === 'NDLS');
      } else if (orig === 'NZM') {
        results = results.filter((t) => t.origin.code === 'NZM');
      } else if (orig === 'ALL_DEL' || orig.includes('ALL')) {
        results = results.filter((t) => t.origin.city.toLowerCase().includes('delhi'));
      } else {
        results = results.filter(
          (t) =>
            t.origin.code.toUpperCase().includes(orig) ||
            t.origin.city.toUpperCase().includes(orig) ||
            t.origin.name.toUpperCase().includes(orig)
        );
      }
    }

    // Filter by destination station / city
    if (params?.destination) {
      const dest = params.destination.trim().toUpperCase();
      if (dest === 'MMCT') {
        results = results.filter((t) => t.destination.code === 'MMCT');
      } else if (dest === 'CSMT') {
        results = results.filter((t) => t.destination.code === 'CSMT');
      } else if (dest === 'ALL_BOM' || dest.includes('ALL')) {
        results = results.filter((t) => t.destination.city.toLowerCase().includes('mumbai'));
      } else {
        results = results.filter(
          (t) =>
            t.destination.code.toUpperCase().includes(dest) ||
            t.destination.city.toUpperCase().includes(dest) ||
            t.destination.name.toUpperCase().includes(dest)
        );
      }
    }

    // Filter by travel class
    if (params?.travelClass) {
      results = results.filter((t) => t.travelClass === params.travelClass);
    }

    return results;
  }

  const query = new URLSearchParams();
  if (params?.origin) query.set('origin', params.origin);
  if (params?.destination) query.set('destination', params.destination);
  if (params?.date) query.set('date', params.date);
  if (params?.travelClass) query.set('travelClass', params.travelClass);

  const endpoint = `/trips${query.toString() ? `?${query.toString()}` : ''}`;
  return apiClient<Trip[]>(endpoint);
}

/**
 * GET /api/v1/trips/{id}
 * Fetches single trip by ID
 */
export async function fetchTripById(id: string): Promise<Trip> {
  if (USE_MOCKS) {
    await new Promise((r) => setTimeout(r, 150));
    const trip = MOCK_TRIPS.find((t) => t.id === id) || MOCK_TRIPS[0];
    return trip;
  }

  return apiClient<Trip>(`/trips/${id}`);
}

/**
 * GET /api/v1/trips/{id}/coaches
 * Fetches coach manifest for a trip
 */
export async function fetchCoachesByTrip(tripId: string): Promise<Coach[]> {
  if (USE_MOCKS) {
    await new Promise((r) => setTimeout(r, 150));
    return MOCK_COACHES.filter((c) => c.tripId === tripId);
  }

  return apiClient<Coach[]>(`/trips/${tripId}/coaches`);
}

/**
 * GET /api/v1/trips/{id}/seats?coachId={coachId}
 * Fetches seat inventory status for a specific coach
 */
export async function fetchSeatsByCoach(tripId: string, coachId: string, coachCode: string): Promise<Seat[]> {
  if (USE_MOCKS) {
    await new Promise((r) => setTimeout(r, 200));
    const coach = MOCK_COACHES.find((c) => c.id === coachId);
    const rows = coach?.rows || 8;
    const cols = coach?.columnsPerRow || 6;
    return generateMockSeats(tripId, coachId, coachCode, rows, cols);
  }

  return apiClient<Seat[]>(`/trips/${tripId}/seats?coachId=${encodeURIComponent(coachId)}`);
}
