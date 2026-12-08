import uuid
from datetime import datetime, date
from decimal import Decimal
from typing import TYPE_CHECKING, List
from sqlalchemy import String, DateTime, Date, Numeric, func, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.coach import Coach
    from app.db.models.trip_seat import TripSeat
    from app.db.models.reservation import Reservation


class Trip(Base):
    __tablename__ = "trips"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    train_number: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    train_name: Mapped[str] = mapped_column(String(255), nullable=False)
    origin_station_code: Mapped[str] = mapped_column(String(10), index=True, nullable=False)
    destination_station_code: Mapped[str] = mapped_column(String(10), index=True, nullable=False)
    departure_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    arrival_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    travel_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    base_fare: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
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
    coaches: Mapped[List["Coach"]] = relationship(
        "Coach", back_populates="trip", cascade="all, delete-orphan", order_by="Coach.coach_code"
    )
    trip_seats: Mapped[List["TripSeat"]] = relationship(
        "TripSeat", back_populates="trip", cascade="all, delete-orphan"
    )
    reservations: Mapped[List["Reservation"]] = relationship(
        "Reservation", back_populates="trip"
    )

    __table_args__ = (
        Index("ix_trips_origin_dest_date", "origin_station_code", "destination_station_code", "travel_date"),
    )

    def __repr__(self) -> str:
        return f"<Trip {self.train_number} {self.origin_station_code}->{self.destination_station_code} ({self.travel_date})>"
