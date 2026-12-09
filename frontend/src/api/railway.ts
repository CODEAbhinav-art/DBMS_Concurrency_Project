import { apiClient } from './client';
import type {
  BookingDetail,
  CancelBookingResponse,
  CoachClassInfo,
  CreateBookingPayload,
  RailwayStation,
  RunAvailabilityResponse,
  TrainRunRouteResponse,
  TrainSearchResultItem,
} from '../types/railway';

export interface JourneySearchParams {
  from: string;
  to: string;
  date: string;
  travelClass?: string;
}

export async function fetchStations(): Promise<RailwayStation[]> {
  return apiClient<RailwayStation[]>('/stations');
}

export async function fetchCoachClasses(): Promise<CoachClassInfo[]> {
  return apiClient<CoachClassInfo[]>('/classes');
}

export async function searchTrains(params: JourneySearchParams): Promise<TrainSearchResultItem[]> {
  const sp = new URLSearchParams({
    from: params.from,
    to: params.to,
    date: params.date,
  });
  if (params.travelClass && params.travelClass !== 'ALL') {
    sp.set('travelClass', params.travelClass);
  }
  return apiClient<TrainSearchResultItem[]>(`/trains/search?${sp.toString()}`);
}

export async function fetchTrainRunRoute(
  trainRunId: string,
  fromCode?: string,
  toCode?: string
): Promise<TrainRunRouteResponse> {
  const sp = new URLSearchParams();
  if (fromCode) sp.set('from', fromCode);
  if (toCode) sp.set('to', toCode);
  const qs = sp.toString();
  return apiClient<TrainRunRouteResponse>(`/train-runs/${trainRunId}/route${qs ? `?${qs}` : ''}`);
}

export async function fetchRunAvailability(params: {
  trainRunId: string;
  from: string;
  to: string;
  travelClass: string;
  passengers: number;
}): Promise<RunAvailabilityResponse> {
  const sp = new URLSearchParams({
    from: params.from,
    to: params.to,
    travelClass: params.travelClass,
    passengers: String(params.passengers),
  });
  return apiClient<RunAvailabilityResponse>(`/train-runs/${params.trainRunId}/availability?${sp.toString()}`);
}

export async function createBookingHold(
  payload: CreateBookingPayload,
  idempotencyKey?: string
): Promise<BookingDetail> {
  return apiClient<BookingDetail>('/bookings', {
    method: 'POST',
    headers: idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : undefined,
    body: JSON.stringify(payload),
  });
}

export async function confirmBookingHold(
  pnr: string,
  payload: { paymentMethod: string; simulatedOutcome: 'SUCCESS' | 'FAILURE' }
): Promise<BookingDetail> {
  return apiClient<BookingDetail>(`/bookings/${pnr}/confirm`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function cancelBooking(pnr: string): Promise<CancelBookingResponse> {
  return apiClient<CancelBookingResponse>(`/bookings/${pnr}/cancel`, {
    method: 'POST',
    body: JSON.stringify({}),
  });
}

export async function fetchBookings(params?: { status?: string; scope?: string }): Promise<BookingDetail[]> {
  const sp = new URLSearchParams();
  if (params?.status && params.status !== 'ALL') sp.set('status', params.status);
  if (params?.scope) sp.set('scope', params.scope);
  const qs = sp.toString();
  return apiClient<BookingDetail[]>(`/bookings${qs ? `?${qs}` : ''}`);
}

export async function fetchBookingByPnr(pnr: string): Promise<BookingDetail> {
  return apiClient<BookingDetail>(`/bookings/${encodeURIComponent(pnr.trim().toUpperCase())}`);
}
