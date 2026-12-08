from typing import List, Optional, Literal
from pydantic import BaseModel, Field
from app.schemas.trips import TripResponse


class PassengerSchema(BaseModel):
    fullName: str
    email: str
    phoneNumber: Optional[str] = None
    age: Optional[int] = None


class FareBreakdownSchema(BaseModel):
    baseFare: float
    berthModifier: float
    reservationFee: float
    serviceFee: float
    total: float


class ReservationHoldRequest(BaseModel):
    tripId: str
    seatId: str
    seatNumber: Optional[str] = None
    coachCode: Optional[str] = None
    position: Optional[str] = None
    priceModifier: Optional[float] = None
    passenger: Optional[PassengerSchema] = None


class ReservationHoldResponse(BaseModel):
    reservationId: str
    tripId: str
    seatId: str
    seatNumber: str
    coachCode: str
    seatPosition: str
    passenger: PassengerSchema
    status: str
    holdExpiresAt: str
    totalFare: float
    currency: str


class PaymentAttemptSchema(BaseModel):
    id: str
    amount: float
    currency: str
    paymentMethod: str
    status: str
    providerReference: str
    failureReason: Optional[str] = None
    createdAt: str


class ReservationResponse(BaseModel):
    id: str
    reservationId: str
    trip: TripResponse
    coachCode: str
    seatNumber: str
    seatPosition: str
    passenger: PassengerSchema
    status: str
    createdAt: str
    heldExpiresAt: Optional[str] = None
    confirmedAt: Optional[str] = None
    fareBreakdown: FareBreakdownSchema
    paymentAttempts: List[PaymentAttemptSchema] = Field(default_factory=list)


class ReservationConfirmRequest(BaseModel):
    paymentMethod: Optional[str] = "SIMULATED_CARD"
    transactionReference: Optional[str] = None
    paymentOutcome: Literal["SUCCESS", "FAILURE"] = "SUCCESS"
