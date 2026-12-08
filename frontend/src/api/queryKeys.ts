/**
 * TanStack Query key factory for SeatLock
 */
export const queryKeys = {
  trips: {
    all: ['trips'] as const,
    list: (filters: { origin?: string; destination?: string; date?: string; travelClass?: string }) => 
      ['trips', 'list', filters] as const,
    detail: (id: string) => ['trips', 'detail', id] as const,
    coaches: (tripId: string) => ['trips', tripId, 'coaches'] as const,
    seats: (tripId: string, coachId?: string) => ['trips', tripId, 'seats', { coachId }] as const,
  },
  reservations: {
    all: ['reservations'] as const,
    list: (email?: string) => ['my-reservations', { email: email ?? 'all' }] as const,
    detail: (id: string) => ['reservations', 'detail', id] as const,
  },
  operations: {
    overview: ['operations', 'overview'] as const,
  },
};
