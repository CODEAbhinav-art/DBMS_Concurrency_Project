import type { BookingDetail } from './railway';

export interface AdminDashboard {
  totalStations: number;
  activeStations: number;
  totalTrains: number;
  activeTrains: number;
  activeRoutes: number;
  scheduledRuns: number;
  totalCoaches: number;
  totalSeats: number;
  totalBookings: number;
  confirmedBookings: number;
  cancelledBookings: number;
  heldBookings: number;
  recentBookings: BookingDetail[];
}

export interface AdminStation {
  stationId: string;
  stationCode: string;
  stationName: string;
  city: string;
  state: string;
  isActive: boolean;
  routeStopCount: number;
  createdAt: string;
}

export interface AdminTrain {
  trainId: string;
  trainNumber: string;
  trainName: string;
  trainType: string;
  isActive: boolean;
  operatingDays: number[];
  routeCount: number;
  coachCount: number;
  createdAt: string;
}

export interface AdminRouteStop {
  routeStopId: string;
  stationId: string;
  stationCode: string;
  stationName: string;
  city: string;
  stopSequence: number;
  arrivalTime: string | null;
  departureTime: string | null;
  arrivalDayOffset: number;
  departureDayOffset: number;
  distanceFromOrigin: number;
}

export interface AdminRoute {
  routeId: string;
  trainId: string;
  trainNumber: string;
  trainName: string;
  routeCode: string;
  effectiveFrom: string;
  effectiveUntil: string | null;
  isActive: boolean;
  runCount: number;
  stops: AdminRouteStop[];
}

export interface RouteStopDraft {
  stationId: string;
  stopSequence: number;
  arrivalTime?: string | null;
  departureTime?: string | null;
  arrivalDayOffset: number;
  departureDayOffset: number;
  distanceFromOrigin: number;
}

export interface AdminTrainRun {
  trainRunId: string;
  routeId: string;
  routeCode: string;
  trainId: string;
  trainNumber: string;
  trainName: string;
  serviceDate: string;
  status: string;
  stopCount: number;
  runSeatCount: number;
  activeBookingCount: number;
  createdAt: string;
}

export interface GenerateScheduleResult {
  createdCount: number;
  skippedExistingCount: number;
  runs: AdminTrainRun[];
}

export interface AdminCoach {
  coachId: string;
  trainId: string;
  trainNumber: string;
  trainName: string;
  classId: string;
  classCode: string;
  className: string;
  coachCode: string;
  coachPosition: number;
  capacity: number;
  rows: number;
  columnsPerRow: number;
  layoutPattern: string;
  seatCount: number;
}

export interface AdminSeat {
  seatId: string;
  coachId: string;
  seatNumber: string;
  rowNumber: number;
  columnCode: string;
  berthType: string;
  berthClassification: string;
  position: string;
}

export interface AdminRunSeat {
  runSeatId: string;
  trainRunId: string;
  coachCode: string;
  classCode: string;
  seatNumber: string;
  berthType: string;
  position: string;
  isEnabled: boolean;
  activeAllocationsCount: number;
}

export interface AdminFareRule {
  fareRuleId: string;
  classId: string;
  classCode: string;
  className: string;
  baseFare: number;
  farePerKm: number;
  reservationCharge: number;
  serviceCharge: number;
  effectiveFrom: string;
  effectiveUntil: string | null;
}
