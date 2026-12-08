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
    paymentSummary: PaymentSummarySchema
    outboxSummary: OutboxSummarySchema
    invariants: InvariantReportSchema
    holdQueue: List[HoldQueueItemSchema] = Field(default_factory=list)
    recentOutboxEvents: List[OutboxEventItemSchema] = Field(default_factory=list)
    recentPaymentAttempts: List[PaymentAttemptItemSchema] = Field(default_factory=list)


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
