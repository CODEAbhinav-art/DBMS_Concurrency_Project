import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from sqlalchemy import (
    String,
    DateTime,
    Numeric,
    ForeignKey,
    CheckConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.booking import Booking
    from app.db.models.reservation import Reservation


class PaymentAttempt(Base):
    """
    Durable audit record of simulated payment outcomes.
    Payment outcome is strictly secondary to PostgreSQL reservation/inventory truth:
    a failed or late payment attempt never confirms or resurrects an expired hold.
    """
    __tablename__ = "payment_attempts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    reservation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("reservations.id", ondelete="RESTRICT"),
        index=True,
        nullable=True,
    )
    booking_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("bookings.booking_id", ondelete="RESTRICT"),
        index=True,
        nullable=True,
    )
    amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
    )
    currency: Mapped[str] = mapped_column(
        String(3),
        default="INR",
        nullable=False,
    )
    payment_method: Mapped[str] = mapped_column(
        String(40),
        default="SIMULATED_CARD",
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
    )
    provider_reference: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        index=True,
        nullable=False,
    )
    failure_reason: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    reservation: Mapped["Reservation | None"] = relationship(
        "Reservation", back_populates="payment_attempts"
    )
    booking: Mapped["Booking | None"] = relationship(
        "Booking", back_populates="payment_attempts"
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('SUCCEEDED', 'FAILED', 'REJECTED_EXPIRED')",
            name="ck_payment_attempt_status",
        ),
        CheckConstraint(
            "reservation_id IS NOT NULL OR booking_id IS NOT NULL",
            name="ck_payment_attempt_parent",
        ),
    )

    def __repr__(self) -> str:
        return f"<PaymentAttempt {self.provider_reference} ({self.status}) res={self.reservation_id}>"
