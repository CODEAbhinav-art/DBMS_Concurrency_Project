import uuid
from datetime import datetime
from typing import TYPE_CHECKING, List
from sqlalchemy import String, Integer, DateTime, ForeignKey, UniqueConstraint, CheckConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.coach import Coach
    from app.db.models.trip_seat import TripSeat
    from app.db.models.reservation import Reservation
    from app.db.models.train_run import RunSeat


class Seat(Base):
    __tablename__ = "seats"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    coach_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("coaches.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    seat_number: Mapped[str] = mapped_column(String(10), nullable=False)
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    column_code: Mapped[str] = mapped_column(String(5), nullable=False)
    berth_classification: Mapped[str] = mapped_column(String(20), nullable=False)
    berth_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    position: Mapped[str | None] = mapped_column(String(20), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    coach: Mapped["Coach"] = relationship("Coach", back_populates="seats")
    trip_seats: Mapped[List["TripSeat"]] = relationship(
        "TripSeat", back_populates="seat", cascade="all, delete-orphan"
    )
    reservations: Mapped[List["Reservation"]] = relationship(
        "Reservation", back_populates="seat"
    )
    run_seats: Mapped[List["RunSeat"]] = relationship(
        "RunSeat", back_populates="seat", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("coach_id", "seat_number", name="uq_coach_seat_number"),
        CheckConstraint(
            "berth_classification IN ('WINDOW', 'MIDDLE', 'AISLE', 'SIDE_LOWER', 'SIDE_UPPER')",
            name="ck_seat_berth_classification",
        ),
        CheckConstraint("row_number > 0", name="ck_seat_row_positive"),
    )

    def __repr__(self) -> str:
        return f"<Seat {self.seat_number} ({self.berth_classification}) coach={self.coach_id}>"
