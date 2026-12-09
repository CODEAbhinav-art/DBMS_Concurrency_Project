from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class InventorySummarySchema(BaseModel):
    total: int
    available: int
    held: int
    booked: int
    disabled: int


class ReservationSummarySchema(BaseModel):
    total: int
    held: int
    confirmed: int
    expired: int
    cancelled: int


class PaymentSummarySchema(BaseModel):
    total: int
    succeeded: int
    failed: int
    rejectedExpired: int


class OutboxSummarySchema(BaseModel):
    total: int
    pending: int
    processing: int
    published: int
    failed: int


class InvariantReportSchema(BaseModel):
    duplicateActiveReservations: int
    activeReservationWithAvailableInventory: int
    heldInventoryMismatch: int
    confirmedInventoryMismatch: int
    orphanHeldOrBookedInventory: int
    overdueHoldsPendingExpiry: int
    overlappingSegmentAllocations: int = 0
    bookingAllocationStatusMismatch: int = 0
    overdueBookingHoldsPendingExpiry: int = 0
    isHealthy: bool


class HoldQueueItemSchema(BaseModel):
    reservationReference: str
    passengerName: str
    passengerEmail: str
    trainNumber: str
    coachCode: str
    seatNumber: str
    holdExpiresAt: Optional[str] = None
    secondsRemaining: int
    isOverdue: bool


class OutboxEventItemSchema(BaseModel):
    id: str
    eventType: str
    aggregateId: str
    processingStatus: str
    retryCount: int
    createdAt: str
    processedAt: Optional[str] = None


class PaymentAttemptItemSchema(BaseModel):
    id: str
    reservationReference: str
    amount: float
    currency: str
    paymentMethod: str
    status: str
    providerReference: str
    failureReason: Optional[str] = None
    createdAt: str


class OperationsOverviewResponse(BaseModel):
    inventorySummary: InventorySummarySchema
    reservationSummary: ReservationSummarySchema
    bookingSummary: ReservationSummarySchema | None = None
    activeSegmentAllocations: int = 0
    paymentSummary: PaymentSummarySchema
    outboxSummary: OutboxSummarySchema
    invariants: InvariantReportSchema
    holdQueue: List[HoldQueueItemSchema] = Field(default_factory=list)
    recentOutboxEvents: List[OutboxEventItemSchema] = Field(default_factory=list)
    recentPaymentAttempts: List[PaymentAttemptItemSchema] = Field(default_factory=list)


class RunSeatMaintenanceRequest(BaseModel):
    isEnabled: bool


class RunSeatMaintenanceResponse(BaseModel):
    runSeatId: str
    seatNumber: str
    isEnabled: bool
    message: str


class WorkerRunResponse(BaseModel):
    action: str
    processed: int
    details: dict


class SeatMaintenanceUpdateRequest(BaseModel):
    status: Literal["AVAILABLE", "DISABLED"]


class SeatMaintenanceUpdateResponse(BaseModel):
    tripId: str
    seatId: str
    seatNumber: str
    status: str
    message: str
