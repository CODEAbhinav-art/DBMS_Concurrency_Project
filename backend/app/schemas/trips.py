from typing import List, Optional
from datetime import date
from pydantic import BaseModel, Field


class StationSchema(BaseModel):
    code: str
    name: str
    city: str


class TripResponse(BaseModel):
    id: str
    tripNumber: str
    name: str
    origin: StationSchema
    destination: StationSchema
    departureTime: str  # HH:mm
    arrivalTime: str    # HH:mm
    departureDate: str  # YYYY-MM-DD
    arrivalDate: str    # YYYY-MM-DD
    durationMinutes: int
    travelClass: str
    coachCount: int
    totalSeats: int
    availableSeats: int
    baseFare: float
    currency: str


class CoachResponse(BaseModel):
    id: str
    tripId: str
    code: str
    coachClass: str
    totalSeats: int
    availableSeats: int
    rows: int
    columnsPerRow: int
    layoutPattern: str


class SeatResponse(BaseModel):
    id: str
    tripId: str
    coachId: str
    coachCode: str
    seatNumber: str
    rowNumber: int
    columnLetter: str
    position: str
    inventoryStatus: str
    priceModifier: float
    heldExpiresAt: Optional[str] = None
