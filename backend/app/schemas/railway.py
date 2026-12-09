from datetime import date, datetime
from decimal import Decimal
from typing import List, Literal, Optional
import uuid
from pydantic import BaseModel, Field, field_validator

BookingStatusType = Literal["HELD", "CONFIRMED", "EXPIRED", "CANCELLED"]
SegmentSeatStatusType = Literal["AVAILABLE", "HELD", "BOOKED", "DISABLED"]
GenderType = Literal["MALE", "FEMALE", "OTHER"]
BerthPreferenceType = Literal[
    "LOWER", "MIDDLE", "UPPER", "SIDE_LOWER", "SIDE_UPPER", "WINDOW", "AISLE", "NONE"
]


class StationResponse(BaseModel):
    stationId: uuid.UUID
    stationCode: str
    stationName: str
    city: str
    state: str


class CoachClassResponse(BaseModel):
    classId: uuid.UUID
    classCode: str
    className: str


class RouteStopDetail(BaseModel):
    stopSequence: int
    stationCode: str
    stationName: str
    city: str
    state: str
    arrivalAt: Optional[datetime] = None
    departureAt: Optional[datetime] = None
    dayNumber: int
    distanceFromOrigin: int
    isBoardingStop: bool = False
    isAlightingStop: bool = False


class ClassAvailabilitySummary(BaseModel):
    classCode: str
    className: str
    totalSeats: int
    availableSeats: int
    heldSeats: int
    confirmedSeats: int
    startingFare: Decimal


class TrainSearchResultItem(BaseModel):
    trainRunId: uuid.UUID
    trainNumber: str
    trainName: str
    trainType: str
    serviceDate: date
    status: str
    fromStationCode: str
    fromStationName: str
    fromStopSequence: int
    departureAt: datetime
    toStationCode: str
    toStationName: str
    toStopSequence: int
    arrivalAt: datetime
    durationMinutes: int
    distanceKm: int
    classes: List[ClassAvailabilitySummary]


class TrainRunRouteResponse(BaseModel):
    trainRunId: uuid.UUID
    trainNumber: str
    trainName: str
    trainType: str
    serviceDate: date
    status: str
    stops: List[RouteStopDetail]


class OccupiedSegmentSummary(BaseModel):
    fromStopSequence: int
    toStopSequence: int
    fromStationCode: str
    toStationCode: str
    status: str


class SegmentSeatItem(BaseModel):
    runSeatId: uuid.UUID
    seatId: uuid.UUID
    seatNumber: str
    coachCode: str
    rowNumber: int
    columnCode: str
    berthType: str
    berthClassification: str
    position: str
    isEnabled: bool
    segmentStatus: SegmentSeatStatusType
    occupiedSegments: List[OccupiedSegmentSummary] = Field(default_factory=list)


class SegmentCoachSummary(BaseModel):
    coachId: uuid.UUID
    coachCode: str
    classCode: str
    coachPosition: int
    capacity: int
    rows: int
    columnsPerRow: int
    layoutPattern: str
    availableSeats: int
    heldSeats: int
    confirmedSeats: int
    disabledSeats: int
    seats: List[SegmentSeatItem] = Field(default_factory=list)


class FareBreakdownResponse(BaseModel):
    distanceKm: int
    classCode: str
    className: str
    baseFare: Decimal
    farePerKm: Decimal
    distanceCharge: Decimal
    reservationCharge: Decimal
    serviceCharge: Decimal
    perPassengerFare: Decimal
    passengerCount: int
    totalAmount: Decimal
    currency: str = "INR"


class RunAvailabilityResponse(BaseModel):
    trainRunId: uuid.UUID
    trainNumber: str
    trainName: str
    serviceDate: date
    fromStationCode: str
    fromStationName: str
    toStationCode: str
    toStationName: str
    fromStopSequence: int
    toStopSequence: int
    departureAt: datetime
    arrivalAt: datetime
    durationMinutes: int
    distanceKm: int
    classCode: str
    className: str
    totalSeats: int
    availableSeats: int
    heldSeats: int
    confirmedSeats: int
    disabledSeats: int
    fare: FareBreakdownResponse
    coaches: List[SegmentCoachSummary]


class PassengerInput(BaseModel):
    fullName: str = Field(..., min_length=2, max_length=120)
    age: int = Field(..., ge=1, le=120)
    gender: GenderType
    berthPreference: Optional[BerthPreferenceType] = None

    @field_validator("fullName")
    @classmethod
    def clean_name(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 2:
            raise ValueError("Passenger full name must be at least 2 characters.")
        return cleaned


class CreateBookingRequest(BaseModel):
    trainRunId: uuid.UUID
    fromStationCode: str = Field(..., min_length=2, max_length=10)
    toStationCode: str = Field(..., min_length=2, max_length=10)
    classCode: str = Field(..., min_length=1, max_length=10)
    passengers: List[PassengerInput] = Field(..., min_length=1, max_length=6)
    preferredRunSeatIds: Optional[List[uuid.UUID]] = None

    @field_validator("fromStationCode", "toStationCode", "classCode")
    @classmethod
    def upper_codes(cls, v: str) -> str:
        return v.strip().upper()


class ConfirmBookingRequest(BaseModel):
    paymentMethod: str = Field(default="UPI", min_length=2, max_length=40)
    simulatedOutcome: Literal["SUCCESS", "FAILURE"] = "SUCCESS"


class BookingPassengerResponse(BaseModel):
    passengerId: uuid.UUID
    passengerNumber: int
    passengerName: str
    age: int
    gender: GenderType
    berthPreference: Optional[str] = None
    runSeatId: uuid.UUID
    coachCode: str
    seatNumber: str
    berthType: str
    allocationStatus: BookingStatusType


class BookingPaymentAttemptResponse(BaseModel):
    id: uuid.UUID
    amount: Decimal
    currency: str
    paymentMethod: str
    status: str
    providerReference: str
    failureReason: Optional[str] = None
    createdAt: datetime


class BookingDetailResponse(BaseModel):
    bookingId: uuid.UUID
    pnr: str
    bookingStatus: BookingStatusType
    trainRunId: uuid.UUID
    trainNumber: str
    trainName: str
    trainType: str
    serviceDate: date
    fromStationCode: str
    fromStationName: str
    fromStopSequence: int
    departureAt: datetime
    toStationCode: str
    toStationName: str
    toStopSequence: int
    arrivalAt: datetime
    durationMinutes: int
    distanceKm: int
    classCode: str
    className: str
    holdExpiresAt: Optional[datetime] = None
    confirmedAt: Optional[datetime] = None
    cancelledAt: Optional[datetime] = None
    createdAt: datetime
    fareBreakdown: FareBreakdownResponse
    passengers: List[BookingPassengerResponse]
    paymentAttempts: List[BookingPaymentAttemptResponse] = Field(default_factory=list)
    canCancel: bool = False
    cancellationPolicy: str = (
        "Active HELD bookings can be released immediately at zero charge. "
        "CONFIRMED PNRs can be cancelled prior to departure to release all assigned segment allocations."
    )


class CancelBookingResponse(BaseModel):
    success: bool
    pnr: str
    bookingStatus: BookingStatusType
    releasedAllocations: int
    message: str
