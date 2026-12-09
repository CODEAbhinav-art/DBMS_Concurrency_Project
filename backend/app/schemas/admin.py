from datetime import date, datetime, time
from decimal import Decimal
from typing import List, Literal, Optional
import uuid
from pydantic import BaseModel, Field, field_validator

from app.schemas.railway import BookingDetailResponse

TravelClassLiteral = Literal["1A", "2A", "3A", "SL", "CC", "2S"]


class ToggleActiveRequest(BaseModel):
    isActive: bool


# --- Dashboard ---
class AdminDashboardResponse(BaseModel):
    totalStations: int
    activeStations: int
    totalTrains: int
    activeTrains: int
    activeRoutes: int
    scheduledRuns: int
    totalCoaches: int
    totalSeats: int
    totalBookings: int
    confirmedBookings: int
    cancelledBookings: int
    heldBookings: int
    recentBookings: List[BookingDetailResponse]


# --- Stations ---
class AdminStationItem(BaseModel):
    stationId: uuid.UUID
    stationCode: str
    stationName: str
    city: str
    state: str
    isActive: bool
    routeStopCount: int
    createdAt: datetime


class CreateStationRequest(BaseModel):
    stationCode: str = Field(..., min_length=2, max_length=10)
    stationName: str = Field(..., min_length=2, max_length=255)
    city: str = Field(..., min_length=2, max_length=100)
    state: str = Field(..., min_length=2, max_length=100)
    isActive: bool = True

    @field_validator("stationCode")
    @classmethod
    def norm_code(cls, v: str) -> str:
        c = v.strip().upper()
        if not c.isalnum():
            raise ValueError("Station code must be alphanumeric.")
        return c

    @field_validator("stationName", "city", "state")
    @classmethod
    def clean_str(cls, v: str) -> str:
        c = v.strip()
        if not c:
            raise ValueError("Field cannot be empty.")
        return c


class UpdateStationRequest(CreateStationRequest):
    pass


# --- Trains ---
class AdminTrainItem(BaseModel):
    trainId: uuid.UUID
    trainNumber: str
    trainName: str
    trainType: str
    isActive: bool
    operatingDays: List[int]
    routeCount: int
    coachCount: int
    createdAt: datetime


class CreateTrainRequest(BaseModel):
    trainNumber: str = Field(..., min_length=2, max_length=20)
    trainName: str = Field(..., min_length=2, max_length=255)
    trainType: str = Field(default="EXPRESS", min_length=2, max_length=50)
    isActive: bool = True
    operatingDays: List[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4, 5, 6])

    @field_validator("trainNumber", "trainType")
    @classmethod
    def norm_upper(cls, v: str) -> str:
        c = v.strip().upper()
        if not c:
            raise ValueError("Field cannot be empty.")
        return c

    @field_validator("trainName")
    @classmethod
    def clean_name(cls, v: str) -> str:
        c = v.strip()
        if not c:
            raise ValueError("Train name cannot be empty.")
        return c

    @field_validator("operatingDays")
    @classmethod
    def check_days(cls, v: List[int]) -> List[int]:
        uniq = sorted(set(v))
        for d in uniq:
            if d < 0 or d > 6:
                raise ValueError("operatingDays must contain weekdays 0..6.")
        return uniq


class UpdateTrainRequest(CreateTrainRequest):
    pass


class UpdateServiceDaysRequest(BaseModel):
    operatingDays: List[int]

    @field_validator("operatingDays")
    @classmethod
    def check_days(cls, v: List[int]) -> List[int]:
        uniq = sorted(set(v))
        if not uniq:
            raise ValueError("Select at least one operating weekday.")
        for d in uniq:
            if d < 0 or d > 6:
                raise ValueError("operatingDays must contain weekdays 0..6.")
        return uniq


# --- Routes & Stops ---
class AdminRouteStopItem(BaseModel):
    routeStopId: uuid.UUID
    stationId: uuid.UUID
    stationCode: str
    stationName: str
    city: str
    stopSequence: int
    arrivalTime: Optional[str] = None
    departureTime: Optional[str] = None
    arrivalDayOffset: int
    departureDayOffset: int
    distanceFromOrigin: int


class AdminRouteItem(BaseModel):
    routeId: uuid.UUID
    trainId: uuid.UUID
    trainNumber: str
    trainName: str
    routeCode: str
    effectiveFrom: date
    effectiveUntil: Optional[date] = None
    isActive: bool
    runCount: int
    stops: List[AdminRouteStopItem]


class RouteStopInput(BaseModel):
    stationId: uuid.UUID
    stopSequence: int = Field(..., ge=1)
    arrivalTime: Optional[str] = None
    departureTime: Optional[str] = None
    arrivalDayOffset: int = Field(default=0, ge=0, le=10)
    departureDayOffset: int = Field(default=0, ge=0, le=10)
    distanceFromOrigin: int = Field(..., ge=0)


class CreateRouteRequest(BaseModel):
    trainId: uuid.UUID
    routeCode: str = Field(..., min_length=2, max_length=40)
    effectiveFrom: date
    effectiveUntil: Optional[date] = None
    isActive: bool = True
    stops: List[RouteStopInput] = Field(..., min_length=2)

    @field_validator("routeCode")
    @classmethod
    def norm_rc(cls, v: str) -> str:
        c = v.strip().upper()
        if not c:
            raise ValueError("Route code cannot be empty.")
        return c


class UpdateRouteRequest(BaseModel):
    routeCode: str = Field(..., min_length=2, max_length=40)
    effectiveFrom: date
    effectiveUntil: Optional[date] = None
    isActive: bool = True

    @field_validator("routeCode")
    @classmethod
    def norm_rc(cls, v: str) -> str:
        return v.strip().upper()


class SaveRouteStopsRequest(BaseModel):
    stops: List[RouteStopInput] = Field(..., min_length=2)
    confirmModifyWithRuns: bool = False


class CreateRouteStopRequest(RouteStopInput):
    confirmModifyWithRuns: bool = False


class UpdateRouteStopRequest(RouteStopInput):
    confirmModifyWithRuns: bool = False


# --- Schedules / Train Runs ---
class AdminTrainRunItem(BaseModel):
    trainRunId: uuid.UUID
    routeId: uuid.UUID
    routeCode: str
    trainId: uuid.UUID
    trainNumber: str
    trainName: str
    serviceDate: date
    status: str
    stopCount: int
    runSeatCount: int
    activeBookingCount: int
    createdAt: datetime


class GenerateScheduleRequest(BaseModel):
    routeId: uuid.UUID
    startDate: date
    endDate: Optional[date] = None
    respectOperatingDays: bool = True


class GenerateScheduleResponse(BaseModel):
    createdCount: int
    skippedExistingCount: int
    runs: List[AdminTrainRunItem]


# --- Coaches, Seats & Run Seats ---
class AdminSeatItem(BaseModel):
    seatId: uuid.UUID
    coachId: uuid.UUID
    seatNumber: str
    rowNumber: int
    columnCode: str
    berthType: str
    berthClassification: str
    position: str


class AdminCoachItem(BaseModel):
    coachId: uuid.UUID
    trainId: uuid.UUID
    trainNumber: str
    trainName: str
    classId: uuid.UUID
    classCode: str
    className: str
    coachCode: str
    coachPosition: int
    capacity: int
    rows: int
    columnsPerRow: int
    layoutPattern: str
    seatCount: int


class CreateCoachRequest(BaseModel):
    trainId: uuid.UUID
    classCode: TravelClassLiteral
    coachCode: str = Field(..., min_length=1, max_length=10)
    coachPosition: int = Field(..., ge=1, le=30)
    generateDefaultSeats: bool = True

    @field_validator("coachCode")
    @classmethod
    def norm_cc(cls, v: str) -> str:
        c = v.strip().upper()
        if not c:
            raise ValueError("Coach code cannot be empty.")
        return c


class UpdateCoachRequest(BaseModel):
    coachCode: str = Field(..., min_length=1, max_length=10)
    classCode: TravelClassLiteral
    coachPosition: int = Field(..., ge=1, le=30)

    @field_validator("coachCode")
    @classmethod
    def norm_cc(cls, v: str) -> str:
        return v.strip().upper()


class CreateSeatRequest(BaseModel):
    seatNumber: str = Field(..., min_length=1, max_length=10)
    rowNumber: int = Field(..., ge=1, le=30)
    columnCode: Literal["A", "B", "C", "D", "E", "F"]
    berthType: Literal["LOWER", "MIDDLE", "UPPER", "SIDE_LOWER", "SIDE_UPPER", "CHAIR"]
    position: Literal["WINDOW", "MIDDLE", "AISLE", "SIDE_LOWER", "SIDE_UPPER"]

    @field_validator("seatNumber")
    @classmethod
    def clean_num(cls, v: str) -> str:
        return v.strip().upper()


class UpdateSeatRequest(BaseModel):
    berthType: Literal["LOWER", "MIDDLE", "UPPER", "SIDE_LOWER", "SIDE_UPPER", "CHAIR"]
    position: Literal["WINDOW", "MIDDLE", "AISLE", "SIDE_LOWER", "SIDE_UPPER"]


class AdminRunSeatItem(BaseModel):
    runSeatId: uuid.UUID
    trainRunId: uuid.UUID
    coachCode: str
    classCode: str
    seatNumber: str
    berthType: str
    position: str
    isEnabled: bool
    activeAllocationsCount: int


class UpdateRunSeatStatusRequest(BaseModel):
    isEnabled: bool


class UpdateRunSeatStatusResponse(BaseModel):
    runSeatId: uuid.UUID
    seatNumber: str
    isEnabled: bool
    message: str


# --- Fare Rules ---
class AdminFareRuleItem(BaseModel):
    fareRuleId: uuid.UUID
    classId: uuid.UUID
    classCode: str
    className: str
    baseFare: Decimal
    farePerKm: Decimal
    reservationCharge: Decimal
    serviceCharge: Decimal
    effectiveFrom: date
    effectiveUntil: Optional[date] = None


class UpdateFareRuleRequest(BaseModel):
    baseFare: Decimal = Field(..., ge=0)
    farePerKm: Decimal = Field(..., ge=0)
    reservationCharge: Decimal = Field(..., ge=0)
    serviceCharge: Decimal = Field(..., ge=0)
    effectiveFrom: date
    effectiveUntil: Optional[date] = None
