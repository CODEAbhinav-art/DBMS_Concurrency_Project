export type TravelClassCode = '1A' | '2A' | '3A' | 'SL' | 'CC' | '2S';
export type BookingStatus = 'HELD' | 'CONFIRMED' | 'EXPIRED' | 'CANCELLED';
export type SegmentSeatStatus = 'AVAILABLE' | 'HELD' | 'BOOKED' | 'DISABLED';
export type PassengerGender = 'MALE' | 'FEMALE' | 'OTHER';
export type BerthPreference =
  | 'LOWER'
  | 'MIDDLE'
  | 'UPPER'
  | 'SIDE_LOWER'
  | 'SIDE_UPPER'
  | 'WINDOW'
  | 'AISLE'
  | 'NONE';

export interface RailwayStation {
  stationId: string;
  stationCode: string;
  stationName: string;
  city: string;
  state: string;
}

export interface CoachClassInfo {
  classId: string;
  classCode: TravelClassCode;
  className: string;
}

export interface RouteStopDetail {
  stopSequence: number;
  stationCode: string;
  stationName: string;
  city: string;
  state: string;
  arrivalAt: string | null;
  departureAt: string | null;
  dayNumber: number;
  distanceFromOrigin: number;
  isBoardingStop: boolean;
  isAlightingStop: boolean;
}

export interface ClassAvailabilitySummary {
  classCode: TravelClassCode;
  className: string;
  totalSeats: number;
  availableSeats: number;
  heldSeats: number;
  confirmedSeats: number;
  startingFare: number;
}

export interface TrainSearchResultItem {
  trainRunId: string;
  trainNumber: string;
  trainName: string;
  trainType: string;
  serviceDate: string;
  status: string;
  fromStationCode: string;
  fromStationName: string;
  fromStopSequence: number;
  departureAt: string;
  toStationCode: string;
  toStationName: string;
  toStopSequence: number;
  arrivalAt: string;
  durationMinutes: number;
  distanceKm: number;
  classes: ClassAvailabilitySummary[];
}

export interface TrainRunRouteResponse {
  trainRunId: string;
  trainNumber: string;
  trainName: string;
  trainType: string;
  serviceDate: string;
  status: string;
  stops: RouteStopDetail[];
}

export interface OccupiedSegmentSummary {
  fromStopSequence: number;
  toStopSequence: number;
  fromStationCode: string;
  toStationCode: string;
  status: string;
}

export interface SegmentSeatItem {
  runSeatId: string;
  seatId: string;
  seatNumber: string;
  coachCode: string;
  rowNumber: number;
  columnCode: string;
  berthType: string;
  berthClassification: string;
  position: string;
  isEnabled: boolean;
  segmentStatus: SegmentSeatStatus;
  occupiedSegments: OccupiedSegmentSummary[];
}

export interface SegmentCoachSummary {
  coachId: string;
  coachCode: string;
  classCode: TravelClassCode;
  coachPosition: number;
  capacity: number;
  rows: number;
  columnsPerRow: number;
  layoutPattern: string;
  availableSeats: number;
  heldSeats: number;
  confirmedSeats: number;
  disabledSeats: number;
  seats: SegmentSeatItem[];
}

export interface FareBreakdown {
  distanceKm: number;
  classCode: string;
  className: string;
  baseFare: number;
  farePerKm: number;
  distanceCharge: number;
  reservationCharge: number;
  serviceCharge: number;
  perPassengerFare: number;
  passengerCount: number;
  totalAmount: number;
  currency: string;
}

export interface RunAvailabilityResponse {
  trainRunId: string;
  trainNumber: string;
  trainName: string;
  serviceDate: string;
  fromStationCode: string;
  fromStationName: string;
  toStationCode: string;
  toStationName: string;
  fromStopSequence: number;
  toStopSequence: number;
  departureAt: string;
  arrivalAt: string;
  durationMinutes: number;
  distanceKm: number;
  classCode: string;
  className: string;
  totalSeats: number;
  availableSeats: number;
  heldSeats: number;
  confirmedSeats: number;
  disabledSeats: number;
  fare: FareBreakdown;
  coaches: SegmentCoachSummary[];
}

export interface PassengerDraft {
  fullName: string;
  age: number;
  gender: PassengerGender;
  berthPreference?: BerthPreference | null;
}

export interface CreateBookingPayload {
  trainRunId: string;
  fromStationCode: string;
  toStationCode: string;
  classCode: string;
  passengers: PassengerDraft[];
  preferredRunSeatIds?: string[];
}

export interface BookingPassenger {
  passengerId: string;
  passengerNumber: number;
  passengerName: string;
  age: number;
  gender: PassengerGender;
  berthPreference: string | null;
  runSeatId: string;
  coachCode: string;
  seatNumber: string;
  berthType: string;
  allocationStatus: BookingStatus;
}

export interface BookingPaymentAttempt {
  id: string;
  amount: number;
  currency: string;
  paymentMethod: string;
  status: string;
  providerReference: string;
  failureReason?: string | null;
  createdAt: string;
}

export interface BookingDetail {
  bookingId: string;
  pnr: string;
  bookingStatus: BookingStatus;
  trainRunId: string;
  trainNumber: string;
  trainName: string;
  trainType: string;
  serviceDate: string;
  fromStationCode: string;
  fromStationName: string;
  fromStopSequence: number;
  departureAt: string;
  toStationCode: string;
  toStationName: string;
  toStopSequence: number;
  arrivalAt: string;
  durationMinutes: number;
  distanceKm: number;
  classCode: string;
  className: string;
  holdExpiresAt: string | null;
  confirmedAt: string | null;
  cancelledAt: string | null;
  createdAt: string;
  fareBreakdown: FareBreakdown;
  passengers: BookingPassenger[];
  paymentAttempts: BookingPaymentAttempt[];
  canCancel: boolean;
  cancellationPolicy: string;
}

export interface CancelBookingResponse {
  success: boolean;
  pnr: string;
  bookingStatus: BookingStatus;
  releasedAllocations: number;
  message: string;
}
