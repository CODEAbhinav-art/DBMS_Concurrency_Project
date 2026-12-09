export const queryKeys = {
  stations: ['railway', 'stations'] as const,
  classes: ['railway', 'classes'] as const,
  trainSearch: (filters: { from: string; to: string; date: string; travelClass?: string }) =>
    ['railway', 'search', filters] as const,
  trainRoute: (runId: string, from?: string, to?: string) =>
    ['railway', 'route', runId, { from, to }] as const,
  runAvailability: (runId: string, from: string, to: string, travelClass: string, passengers: number) =>
    ['railway', 'availability', runId, { from, to, travelClass, passengers }] as const,
  bookings: {
    all: ['bookings'] as const,
    list: (status?: string, scope?: string) => ['bookings', 'list', { status: status ?? 'ALL', scope }] as const,
    detail: (pnr: string) => ['bookings', 'detail', pnr] as const,
  },
  admin: {
    dashboard: ['admin', 'dashboard'] as const,
    stations: (q?: string) => ['admin', 'stations', { q: q ?? '' }] as const,
    trains: (q?: string) => ['admin', 'trains', { q: q ?? '' }] as const,
    routes: (trainId?: string) => ['admin', 'routes', { trainId: trainId ?? 'all' }] as const,
    schedules: (trainId?: string) => ['admin', 'schedules', { trainId: trainId ?? 'all' }] as const,
    coaches: (trainId?: string) => ['admin', 'coaches', { trainId: trainId ?? 'all' }] as const,
    coachSeats: (coachId: string) => ['admin', 'coachSeats', coachId] as const,
    runSeats: (runId: string) => ['admin', 'runSeats', runId] as const,
    fares: ['admin', 'fares'] as const,
    bookings: (filters: Record<string, string>) => ['admin', 'bookings', filters] as const,
  },
};
