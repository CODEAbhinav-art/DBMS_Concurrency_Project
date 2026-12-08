import { apiClient } from './client';
import type {
  OperationsOverview,
  SeatMaintenanceUpdateResponse,
  WorkerRunResponse,
} from '../types';

export async function fetchOperationsOverview(): Promise<OperationsOverview> {
  return apiClient<OperationsOverview>('/operations/overview');
}

export async function triggerExpiryWorker(): Promise<WorkerRunResponse> {
  return apiClient<WorkerRunResponse>('/operations/workers/expire', {
    method: 'POST',
  });
}

export async function triggerOutboxWorker(): Promise<WorkerRunResponse> {
  return apiClient<WorkerRunResponse>('/operations/workers/outbox', {
    method: 'POST',
  });
}

export async function updateSeatMaintenanceStatus(
  tripId: string,
  seatId: string,
  status: 'AVAILABLE' | 'DISABLED'
): Promise<SeatMaintenanceUpdateResponse> {
  return apiClient<SeatMaintenanceUpdateResponse>(`/operations/seats/${tripId}/${seatId}/status`, {
    method: 'PATCH',
    body: JSON.stringify({ status }),
  });
}
