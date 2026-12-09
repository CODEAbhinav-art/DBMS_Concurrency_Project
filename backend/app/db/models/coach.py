import uuid
from datetime import datetime
from typing import TYPE_CHECKING, List
from sqlalchemy import String, Integer, DateTime, ForeignKey, UniqueConstraint, CheckConstraint, Index, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.coach_class import CoachClass
    from app.db.models.seat import Seat
    from app.db.models.train import Train
    from app.db.models.trip import Trip


class Coach(Base):
    __tablename__ = "coaches"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    # Legacy trip reference preserved nullable for additive route-based migration
    trip_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("trips.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    # Route-based railway master links
    train_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("trains.train_id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    class_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("coach_classes.class_id", ondelete="RESTRICT"),
        index=True,
        nullable=True,
    )
    coach_position: Mapped[int | None] = mapped_column(Integer, nullable=True)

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
    trip: Mapped["Trip | None"] = relationship("Trip", back_populates="coaches")
    train: Mapped["Train | None"] = relationship("Train", back_populates="coaches")
    coach_class: Mapped["CoachClass | None"] = relationship("CoachClass", back_populates="coaches")
    seats: Mapped[List["Seat"]] = relationship(
        "Seat", back_populates="coach", cascade="all, delete-orphan", order_by="Seat.row_number, Seat.seat_number"
    )

    __table_args__ = (
        UniqueConstraint("trip_id", "coach_code", name="uq_trip_coach"),
        Index(
            "uq_train_coach_code",
            "train_id",
            "coach_code",
            unique=True,
            postgresql_where=text("train_id IS NOT NULL"),
        ),
        Index(
            "uq_train_coach_position",
            "train_id",
            "coach_position",
            unique=True,
            postgresql_where=text("train_id IS NOT NULL"),
        ),
        CheckConstraint(
            "trip_id IS NOT NULL OR (train_id IS NOT NULL AND class_id IS NOT NULL AND coach_position IS NOT NULL)",
            name="ck_coach_owner_present",
        ),
        CheckConstraint("capacity > 0", name="ck_coach_capacity_positive"),
        CheckConstraint("rows > 0", name="ck_coach_rows_positive"),
        CheckConstraint("columns_per_row > 0", name="ck_coach_columns_positive"),
    )

    def __repr__(self) -> str:
        owner = f"train={self.train_id}" if self.train_id else f"trip={self.trip_id}"
        return f"<Coach {self.coach_code} ({self.travel_class}) {owner}>"
