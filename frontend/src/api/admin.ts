import { apiClient } from './client';
import type {
  AdminCoach,
  AdminDashboard,
  AdminFareRule,
  AdminRoute,
  AdminRunSeat,
  AdminSeat,
  AdminStation,
  AdminTrain,
  AdminTrainRun,
  GenerateScheduleResult,
  RouteStopDraft,
} from '../types/admin';
import type { BookingDetail, CancelBookingResponse } from '../types/railway';

export async function fetchAdminDashboard(): Promise<AdminDashboard> {
  return apiClient<AdminDashboard>('/admin/dashboard');
}

// --- Stations ---
export async function fetchAdminStations(q?: string): Promise<AdminStation[]> {
  const qs = q?.trim() ? `?q=${encodeURIComponent(q.trim())}` : '';
  return apiClient<AdminStation[]>(`/admin/stations${qs}`);
}

export async function createAdminStation(payload: {
  stationCode: string;
  stationName: string;
  city: string;
  state: string;
  isActive: boolean;
}): Promise<AdminStation> {
  return apiClient<AdminStation>('/admin/stations', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function updateAdminStation(
  stationId: string,
  payload: {
    stationCode: string;
    stationName: string;
    city: string;
    state: string;
    isActive: boolean;
  }
): Promise<AdminStation> {
  return apiClient<AdminStation>(`/admin/stations/${stationId}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export async function toggleAdminStationStatus(stationId: string, isActive: boolean): Promise<AdminStation> {
  return apiClient<AdminStation>(`/admin/stations/${stationId}/status`, {
    method: 'PATCH',
    body: JSON.stringify({ isActive }),
  });
}

// --- Trains ---
export async function fetchAdminTrains(q?: string): Promise<AdminTrain[]> {
  const qs = q?.trim() ? `?q=${encodeURIComponent(q.trim())}` : '';
  return apiClient<AdminTrain[]>(`/admin/trains${qs}`);
}

export async function createAdminTrain(payload: {
  trainNumber: string;
  trainName: string;
  trainType: string;
  isActive: boolean;
  operatingDays: number[];
}): Promise<AdminTrain> {
  return apiClient<AdminTrain>('/admin/trains', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function updateAdminTrain(
  trainId: string,
  payload: {
    trainNumber: string;
    trainName: string;
    trainType: string;
    isActive: boolean;
    operatingDays: number[];
  }
): Promise<AdminTrain> {
  return apiClient<AdminTrain>(`/admin/trains/${trainId}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export async function toggleAdminTrainStatus(trainId: string, isActive: boolean): Promise<AdminTrain> {
  return apiClient<AdminTrain>(`/admin/trains/${trainId}/status`, {
    method: 'PATCH',
    body: JSON.stringify({ isActive }),
  });
}

export async function updateAdminTrainServiceDays(trainId: string, operatingDays: number[]): Promise<AdminTrain> {
  return apiClient<AdminTrain>(`/admin/trains/${trainId}/service-days`, {
    method: 'PUT',
    body: JSON.stringify({ operatingDays }),
  });
}

// --- Routes & Stops ---
export async function fetchAdminRoutes(trainId?: string): Promise<AdminRoute[]> {
  const qs = trainId ? `?trainId=${encodeURIComponent(trainId)}` : '';
  return apiClient<AdminRoute[]>(`/admin/routes${qs}`);
}

export async function createAdminRoute(payload: {
  trainId: string;
  routeCode: string;
  effectiveFrom: string;
  effectiveUntil?: string | null;
  isActive: boolean;
  stops: RouteStopDraft[];
}): Promise<AdminRoute> {
  return apiClient<AdminRoute>('/admin/routes', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function updateAdminRoute(
  routeId: string,
  payload: {
    routeCode: string;
    effectiveFrom: string;
    effectiveUntil?: string | null;
    isActive: boolean;
  }
): Promise<AdminRoute> {
  return apiClient<AdminRoute>(`/admin/routes/${routeId}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export async function saveAdminRouteStops(
  routeId: string,
  stops: RouteStopDraft[],
  confirmModifyWithRuns = false
): Promise<AdminRoute> {
  return apiClient<AdminRoute>(`/admin/routes/${routeId}/stops`, {
    method: 'PUT',
    body: JSON.stringify({ stops, confirmModifyWithRuns }),
  });
}

// --- Schedules ---
export async function fetchAdminSchedules(trainId?: string): Promise<AdminTrainRun[]> {
  const qs = trainId ? `?trainId=${encodeURIComponent(trainId)}` : '';
  return apiClient<AdminTrainRun[]>(`/admin/schedules${qs}`);
}

export async function generateAdminSchedules(payload: {
  routeId: string;
  startDate: string;
  endDate?: string | null;
  respectOperatingDays: boolean;
}): Promise<GenerateScheduleResult> {
  return apiClient<GenerateScheduleResult>('/admin/schedules/generate', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function cancelAdminSchedule(trainRunId: string): Promise<AdminTrainRun> {
  return apiClient<AdminTrainRun>(`/admin/schedules/${trainRunId}/cancel`, {
    method: 'POST',
    body: JSON.stringify({}),
  });
}

// --- Coaches, Seats & Run Seats ---
export async function fetchAdminCoaches(trainId?: string): Promise<AdminCoach[]> {
  const qs = trainId ? `?trainId=${encodeURIComponent(trainId)}` : '';
  return apiClient<AdminCoach[]>(`/admin/coaches${qs}`);
}

export async function createAdminCoach(payload: {
  trainId: string;
  classCode: string;
  coachCode: string;
  coachPosition: number;
  generateDefaultSeats: boolean;
}): Promise<AdminCoach> {
  return apiClient<AdminCoach>('/admin/coaches', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function updateAdminCoach(
  coachId: string,
  payload: {
    coachCode: string;
    classCode: string;
    coachPosition: number;
  }
): Promise<AdminCoach> {
  return apiClient<AdminCoach>(`/admin/coaches/${coachId}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export async function fetchAdminCoachSeats(coachId: string): Promise<AdminSeat[]> {
  return apiClient<AdminSeat[]>(`/admin/coaches/${coachId}/seats`);
}

export async function addAdminCoachSeat(
  coachId: string,
  payload: {
    seatNumber: string;
    rowNumber: number;
    columnCode: string;
    berthType: string;
    position: string;
  }
): Promise<AdminSeat> {
  return apiClient<AdminSeat>(`/admin/coaches/${coachId}/seats`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function updateAdminCoachSeat(
  coachId: string,
  seatId: string,
  payload: { berthType: string; position: string }
): Promise<AdminSeat> {
  return apiClient<AdminSeat>(`/admin/coaches/${coachId}/seats/${seatId}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export async function fetchAdminRunSeats(trainRunId: string): Promise<AdminRunSeat[]> {
  return apiClient<AdminRunSeat[]>(`/admin/schedules/${trainRunId}/run-seats`);
}

export async function toggleAdminRunSeatStatus(
  runSeatId: string,
  isEnabled: boolean
): Promise<{ runSeatId: string; seatNumber: string; isEnabled: boolean; message: string }> {
  return apiClient(`/admin/run-seats/${runSeatId}/status`, {
    method: 'PATCH',
    body: JSON.stringify({ isEnabled }),
  });
}

// --- Fares ---
export async function fetchAdminFares(): Promise<AdminFareRule[]> {
  return apiClient<AdminFareRule[]>('/admin/fares');
}

export async function updateAdminFare(
  fareRuleId: string,
  payload: {
    baseFare: number;
    farePerKm: number;
    reservationCharge: number;
    serviceCharge: number;
    effectiveFrom: string;
    effectiveUntil?: string | null;
  }
): Promise<AdminFareRule> {
  return apiClient<AdminFareRule>(`/admin/fares/${fareRuleId}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

// --- Bookings ---
export async function fetchAdminBookings(params?: {
  pnr?: string;
  trainNumber?: string;
  date?: string;
  status?: string;
}): Promise<BookingDetail[]> {
  const sp = new URLSearchParams();
  if (params?.pnr?.trim()) sp.set('pnr', params.pnr.trim());
  if (params?.trainNumber?.trim()) sp.set('trainNumber', params.trainNumber.trim());
  if (params?.date?.trim()) sp.set('date', params.date.trim());
  if (params?.status && params.status !== 'ALL') sp.set('status', params.status);
  const qs = sp.toString();
  return apiClient<BookingDetail[]>(`/admin/bookings${qs ? `?${qs}` : ''}`);
}

export async function cancelAdminBooking(pnr: string): Promise<CancelBookingResponse> {
  return apiClient<CancelBookingResponse>(`/admin/bookings/${encodeURIComponent(pnr)}/cancel`, {
    method: 'POST',
    body: JSON.stringify({}),
  });
}
