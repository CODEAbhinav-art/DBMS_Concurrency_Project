/**
 * SeatLock Core TypeScript Definitions
 * 
 * Strict models for inventory, reservations, trips, and API contracts.
 * 
 * INVENTORY STATUS vs RESERVATION STATUS:
 * - SeatInventoryStatus represents the physical berth availability in the database inventory:
 *   'AVAILABLE' | 'HELD' | 'BOOKED' | 'DISABLED'
 * - ReservationStatus represents the customer booking lifecycle:
 *   'HELD' | 'CONFIRMED' | 'EXPIRED' | 'CANCELLED'
 */

export type TravelClass = '1A' | '2A' | '3A' | 'SL' | 'CC' | 'EC';

export interface Station {
  code: string;
  name: string;
  city: string;
}

export interface Trip {
  id: string;
  tripNumber: string;
  name: string;
  origin: Station;
  destination: Station;
  departureTime: string; // HH:mm
  arrivalTime: string;   // HH:mm
  departureDate: string; // YYYY-MM-DD
  arrivalDate: string;   // YYYY-MM-DD
  durationMinutes: number;
  travelClass: TravelClass;
  coachCount: number;
  totalSeats: number;
  availableSeats: number;
  baseFare: number;
  currency: string;
}

export type SeatPosition = 'WINDOW' | 'MIDDLE' | 'AISLE' | 'SIDE_LOWER' | 'SIDE_UPPER';

/**
 * Standardized seat inventory status
 */
export type SeatInventoryStatus = 'AVAILABLE' | 'HELD' | 'BOOKED' | 'DISABLED';

export interface Seat {
  id: string;
  tripId: string;
  coachId: string;
  coachCode: string;
  seatNumber: string; // e.g. "14C", "1E"
  rowNumber: number;
  columnLetter: string; // e.g. "A", "B", "C", "D", "E", "F"
  position: SeatPosition;
  inventoryStatus: SeatInventoryStatus;
  priceModifier: number; // e.g. 50 for window / side lower
  heldExpiresAt?: string | null; // ISO timestamp if currently held
}

export interface Coach {
  id: string;
  tripId: string;
  code: string; // e.g. "B1", "B2", "A1"
  coachClass: TravelClass;
  totalSeats: number;
  availableSeats: number;
  rows: number;
  columnsPerRow: number;
  layoutPattern: '2-aisle-2' | '2-aisle-2-side-2' | '3-aisle-3';
}

/**
 * Standardized reservation lifecycle status
 */
export type ReservationStatus = 
  | 'HELD'
  | 'CONFIRMED'
  | 'EXPIRED'
  | 'CANCELLED';

export interface Passenger {
  fullName: string;
  email: string;
  phoneNumber?: string;
  age?: number;
}

export interface ReservationHoldRequest {
  tripId: string;
  seatId: string;
  seatNumber?: string;
  coachCode?: string;
  position?: SeatPosition;
  priceModifier?: number;
  passenger: Passenger;
}

export interface ReservationHoldResponse {
  reservationId: string;
  tripId: string;
  seatId: string;
  seatNumber: string;
  coachCode: string;
  seatPosition: SeatPosition;
  passenger: Passenger;
  status: 'HELD';
  holdExpiresAt: string; // ISO 8601 timestamp (10 minutes default)
  totalFare: number;
  currency: string;
}

export interface ReservationConfirmRequest {
  reservationId?: string;
  paymentMethod?: string;
  paymentReference?: string;
  paymentOutcome?: 'SUCCESS' | 'FAILURE';
}

export interface PaymentAttempt {
  id: string;
  amount: number;
  currency: string;
  paymentMethod: string;
  status: 'SUCCEEDED' | 'FAILED' | 'REJECTED_EXPIRED' | string;
  providerReference: string;
  failureReason?: string | null;
  createdAt: string;
}

export interface Reservation {
  id: string;
  reservationId: string;
  trip: Trip;
  coachCode: string;
  seatNumber: string;
  seatPosition: SeatPosition;
  passenger: Passenger;
  status: ReservationStatus;
  createdAt: string;
  heldExpiresAt?: string | null;
  confirmedAt?: string | null;
  fareBreakdown: {
    baseFare: number;
    berthModifier: number;
    reservationFee: number;
    serviceFee: number;
    total: number;
  };
  paymentAttempts?: PaymentAttempt[];
}

export interface ApiError {
  code: 'CONCURRENCY_CONFLICT' | 'SEAT_UNAVAILABLE' | 'HOLD_EXPIRED' | 'RESERVATION_NOT_FOUND' | 'VALIDATION_ERROR' | 'INTERNAL_SERVER_ERROR';
  message: string;
  details?: Record<string, unknown>;
}

export interface DemoPassenger {
  fullName: string;
  email: string;
  initials: string;
}

export type UserRole = 'CUSTOMER' | 'OPERATOR';

export interface AuthUser {
  id: string;
  fullName: string;
  email: string;
  phoneNumber?: string | null;
  role: UserRole;
}

export interface AuthSessionResponse {
  accessToken: string;
  tokenType: string;
  expiresAt: string;
  user: AuthUser;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export interface RegisterPayload {
  fullName: string;
  email: string;
  phoneNumber?: string;
  password: string;
}

export interface OperationsOverview {
  inventorySummary: {
    total: number;
    available: number;
    held: number;
    booked: number;
    disabled: number;
  };
  reservationSummary: {
    total: number;
    held: number;
    confirmed: number;
    expired: number;
    cancelled: number;
  };
  paymentSummary: {
    total: number;
    succeeded: number;
    failed: number;
    rejectedExpired: number;
  };
  outboxSummary: {
    total: number;
    pending: number;
    processing: number;
    published: number;
    failed: number;
  };
  invariants: {
    duplicateActiveReservations: number;
    activeReservationWithAvailableInventory: number;
    heldInventoryMismatch: number;
    confirmedInventoryMismatch: number;
    orphanHeldOrBookedInventory: number;
    overdueHoldsPendingExpiry: number;
    isHealthy: boolean;
  };
  holdQueue: Array<{
    reservationReference: string;
    passengerName: string;
    passengerEmail: string;
    trainNumber: string;
    coachCode: string;
    seatNumber: string;
    holdExpiresAt: string | null;
    secondsRemaining: number;
    isOverdue: boolean;
  }>;
  recentOutboxEvents: Array<{
    id: string;
    eventType: string;
    aggregateId: string;
    processingStatus: string;
    retryCount: number;
    createdAt: string;
    processedAt: string | null;
  }>;
  recentPaymentAttempts: Array<{
    id: string;
    reservationReference: string;
    amount: number;
    currency: string;
    paymentMethod: string;
    status: string;
    providerReference: string;
    failureReason: string | null;
    createdAt: string;
  }>;
}

export interface WorkerRunResponse {
  action: string;
  processed: number;
  details: Record<string, unknown>;
}

export interface SeatMaintenanceUpdateResponse {
  tripId: string;
  seatId: string;
  seatNumber: string;
  status: SeatInventoryStatus;
  message: string;
}

export type ConcurrencyStrategy = 'select_for_update' | 'conditional_update' | 'serializable';
export type SimulationMode = 'hot_seat' | 'idempotency_storm' | 'compare_strategies';

export interface ConcurrencySimulationRequest {
  mode: SimulationMode;
  strategy: ConcurrencyStrategy;
  concurrency: number;
  seatCount: number;
}

export interface ThreadOutcomeItem {
  workerIndex: number;
  outcome: 'SUCCESS' | 'CONFLICT' | 'ERROR';
  retries: number;
  latencyMs: number;
  reservationRef: string | null;
  detail: string | null;
}

export interface StrategyRunResult {
  strategy: ConcurrencyStrategy;
  strategyLabel: string;
  concurrency: number;
  totalRequests: number;
  successCount: number;
  uniqueReservationsCreated: number;
  conflictCount: number;
  errorCount: number;
  totalRetries: number;
  wallTimeMs: number;
  throughputRps: number;
  minMs: number;
  p50Ms: number;
  p95Ms: number;
  p99Ms: number;
  maxMs: number;
  duplicateActiveReservations: number;
  inventoryInconsistencies: number;
  winnerRef: string | null;
  threadSample: ThreadOutcomeItem[];
}

export interface ConcurrencySimulationResponse {
  mode: SimulationMode;
  concurrency: number;
  databaseEngine: string;
  isolationNote: string;
  invariantPassed: boolean;
  results: StrategyRunResult[];
}
