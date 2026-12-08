import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, List
from sqlalchemy import (
    String,
    DateTime,
    Numeric,
    ForeignKey,
    ForeignKeyConstraint,
    CheckConstraint,
    Index,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.user import User
    from app.db.models.trip import Trip
    from app.db.models.seat import Seat
    from app.db.models.idempotency import IdempotencyRecord
    from app.db.models.payment_attempt import PaymentAttempt


class Reservation(Base):
    """
    Customer booking lifecycle record.
    Preserves audit history across HELD -> CONFIRMED / EXPIRED / CANCELLED.
    Enforces Invariant A: At most one active reservation per trip-seat combination.
    """
    __tablename__ = "reservations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    reservation_reference: Mapped[str] = mapped_column(
        String(32),
        unique=True,
        index=True,
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    trip_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("trips.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    seat_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("seats.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        default="HELD",
        nullable=False,
    )
    hold_expiration_timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    confirmation_timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    cancellation_timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Itemized Pricing Engine fields
    base_fare: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    seat_surcharge: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), default=Decimal("0.00"), nullable=False
    )
    reservation_fee: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), default=Decimal("50.00"), nullable=False
    )
    service_charge: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), default=Decimal("100.00"), nullable=False
    )
    total_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="reservations")
    trip: Mapped["Trip"] = relationship("Trip", back_populates="reservations")
    seat: Mapped["Seat"] = relationship("Seat", back_populates="reservations")
    idempotency_records: Mapped[List["IdempotencyRecord"]] = relationship(
        "IdempotencyRecord", back_populates="reservation"
    )
    payment_attempts: Mapped[List["PaymentAttempt"]] = relationship(
        "PaymentAttempt",
        back_populates="reservation",
        order_by="PaymentAttempt.created_at.desc()",
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["trip_id", "seat_id"],
            ["trip_seats.trip_id", "trip_seats.seat_id"],
            name="fk_reservations_trip_seat_inventory",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('HELD', 'CONFIRMED', 'EXPIRED', 'CANCELLED')",
            name="ck_reservation_status",
        ),
        # INVARIANT A: Partial unique index ensuring at most one active reservation per trip-seat
        Index(
            "uq_active_trip_seat",
            "trip_id",
            "seat_id",
            unique=True,
            postgresql_where=text("status IN ('HELD', 'CONFIRMED')"),
        ),
    )

    def __repr__(self) -> str:
        return f"<Reservation {self.reservation_reference} ({self.status}) trip={self.trip_id} seat={self.seat_id}>"
