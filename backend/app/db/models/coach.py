import uuid
from datetime import datetime
from typing import TYPE_CHECKING, List
from sqlalchemy import String, Integer, DateTime, ForeignKey, UniqueConstraint, CheckConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.trip import Trip
    from app.db.models.seat import Seat


class Coach(Base):
    __tablename__ = "coaches"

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
    coach_code: Mapped[str] = mapped_column(String(10), nullable=False)
    travel_class: Mapped[str] = mapped_column(String(10), nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    rows: Mapped[int] = mapped_column(Integer, nullable=False)
    columns_per_row: Mapped[int] = mapped_column(Integer, nullable=False)
    layout_pattern: Mapped[str] = mapped_column(String(50), default="2-aisle-2-side-2", nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    trip: Mapped["Trip"] = relationship("Trip", back_populates="coaches")
    seats: Mapped[List["Seat"]] = relationship(
        "Seat", back_populates="coach", cascade="all, delete-orphan", order_by="Seat.seat_number"
    )

    __table_args__ = (
        UniqueConstraint("trip_id", "coach_code", name="uq_trip_coach"),
        CheckConstraint("capacity > 0", name="ck_coach_capacity_positive"),
        CheckConstraint("rows > 0", name="ck_coach_rows_positive"),
        CheckConstraint("columns_per_row > 0", name="ck_coach_columns_positive"),
    )

    def __repr__(self) -> str:
        return f"<Coach {self.coach_code} ({self.travel_class}) trip={self.trip_id}>"
