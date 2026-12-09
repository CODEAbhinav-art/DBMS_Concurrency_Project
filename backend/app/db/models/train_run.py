import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING, List
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.booking import Booking, SeatAllocation
    from app.db.models.seat import Seat
    from app.db.models.station import Station
    from app.db.models.train import TrainRoute


class TrainRun(Base):
    """Specific dated occurrence of a train route."""
    __tablename__ = "train_runs"

    train_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    route_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("train_routes.route_id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    service_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="SCHEDULED", server_default="SCHEDULED", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    route: Mapped["TrainRoute"] = relationship("TrainRoute", back_populates="runs")
    stops: Mapped[List["TrainRunStop"]] = relationship(
        "TrainRunStop", back_populates="train_run", cascade="all, delete-orphan", order_by="TrainRunStop.stop_sequence"
    )
    run_seats: Mapped[List["RunSeat"]] = relationship(
        "RunSeat", back_populates="train_run", cascade="all, delete-orphan"
    )
    bookings: Mapped[List["Booking"]] = relationship("Booking", back_populates="train_run")

    __table_args__ = (
        UniqueConstraint("route_id", "service_date", name="uq_train_run_route_date"),
        CheckConstraint(
            "status IN ('SCHEDULED', 'ACTIVE', 'COMPLETED', 'CANCELLED')",
            name="ck_train_run_status",
        ),
    )

    def __repr__(self) -> str:
        return f"<TrainRun {self.train_run_id} date={self.service_date} ({self.status})>"


class TrainRunStop(Base):
    """Dated timetable snapshot derived from route_stops for a specific train run."""
    __tablename__ = "train_run_stops"

    run_stop_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    train_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("train_runs.train_run_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    station_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stations.station_id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    stop_sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    arrival_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    departure_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    distance_from_origin: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)

    train_run: Mapped["TrainRun"] = relationship("TrainRun", back_populates="stops")
    station: Mapped["Station"] = relationship("Station", back_populates="run_stops")

    __table_args__ = (
        UniqueConstraint("train_run_id", "stop_sequence", name="uq_run_stop_seq"),
        UniqueConstraint("train_run_id", "station_id", name="uq_run_stop_station"),
        CheckConstraint("stop_sequence >= 1", name="ck_run_stop_sequence_positive"),
        CheckConstraint("distance_from_origin >= 0", name="ck_run_stop_distance_non_negative"),
        CheckConstraint(
            "arrival_at IS NULL OR departure_at IS NULL OR arrival_at <= departure_at",
            name="ck_run_stop_timestamps_order",
        ),
    )

    def __repr__(self) -> str:
        return f"<TrainRunStop run={self.train_run_id} seq={self.stop_sequence}>"


class RunSeat(Base):
    """
    Physical seat instance materialized for a specific dated train_run.
    Occupancy is NOT stored as a single global AVAILABLE/BOOKED flag; instead
    availability is computed from active half-open [from, to) seat_allocations.
    """
    __tablename__ = "run_seats"

    run_seat_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    train_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("train_runs.train_run_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    seat_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("seats.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    train_run: Mapped["TrainRun"] = relationship("TrainRun", back_populates="run_seats")
    seat: Mapped["Seat"] = relationship("Seat", back_populates="run_seats")
    allocations: Mapped[List["SeatAllocation"]] = relationship(
        "SeatAllocation",
        back_populates="run_seat",
        primaryjoin="RunSeat.run_seat_id == SeatAllocation.run_seat_id",
        foreign_keys="[SeatAllocation.run_seat_id]",
    )

    __table_args__ = (
        UniqueConstraint("train_run_id", "seat_id", name="uq_run_seat_run_seat"),
        UniqueConstraint("run_seat_id", "train_run_id", name="uq_run_seat_id_run"),
    )

    def __repr__(self) -> str:
        return f"<RunSeat {self.run_seat_id} run={self.train_run_id} enabled={self.is_enabled}>"
