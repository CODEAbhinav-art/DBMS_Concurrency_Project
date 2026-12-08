import { apiClient } from './client';
import type {
  ConcurrencySimulationRequest,
  ConcurrencySimulationResponse,
} from '../types';

export async function runConcurrencySimulation(
  payload: ConcurrencySimulationRequest
): Promise<ConcurrencySimulationResponse> {
  return apiClient<ConcurrencySimulationResponse>('/concurrency/simulate', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}
