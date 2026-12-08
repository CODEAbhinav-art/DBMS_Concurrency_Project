import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from sqlalchemy import String, Integer, DateTime, Numeric, ForeignKey, UniqueConstraint, CheckConstraint, func, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.trip import Trip
    from app.db.models.seat import Seat


class TripSeat(Base):
    """
    Physical seat inventory for a specific trip.
    Authoritative state of whether a seat is free, held, booked, or disabled.
    """
    __tablename__ = "trip_seats"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    trip_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("trips.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    seat_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("seats.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        default="AVAILABLE",
        nullable=False,
    )
    fare_surcharge: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        default=Decimal("0.00"),
        nullable=False,
    )
    held_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    version: Mapped[int] = mapped_column(
        Integer,
        default=1,
        nullable=False,
    )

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
    trip: Mapped["Trip"] = relationship("Trip", back_populates="trip_seats")
    seat: Mapped["Seat"] = relationship("Seat", back_populates="trip_seats")

    __table_args__ = (
        UniqueConstraint("trip_id", "seat_id", name="uq_trip_seat_inventory"),
        CheckConstraint(
            "status IN ('AVAILABLE', 'HELD', 'BOOKED', 'DISABLED')",
            name="ck_trip_seat_status",
        ),
        Index("ix_trip_seats_status_lookup", "trip_id", "status"),
    )

    def __repr__(self) -> str:
        return f"<TripSeat trip={self.trip_id} seat={self.seat_id} status={self.status}>"
