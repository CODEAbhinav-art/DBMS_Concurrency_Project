import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, List
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    column,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.coach_class import CoachClass
    from app.db.models.idempotency import IdempotencyRecord
    from app.db.models.payment_attempt import PaymentAttempt
    from app.db.models.train_run import RunSeat, TrainRun
    from app.db.models.user import User


class Booking(Base):
    """One PNR booking covering a segment [from_stop_sequence, to_stop_sequence) on one dated train run."""
    __tablename__ = "bookings"

    booking_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    pnr: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    train_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("train_runs.train_run_id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    class_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("coach_classes.class_id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    from_stop_sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    to_stop_sequence: Mapped[int] = mapped_column(Integer, nullable=False)

    booking_status: Mapped[str] = mapped_column(String(20), default="HELD", server_default="HELD", nullable=False)
    hold_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Immutable backend-calculated fare snapshot
    distance_km: Mapped[int] = mapped_column(Integer, nullable=False)
    base_fare: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    distance_charge: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    reservation_charge: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    service_charge: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    per_passenger_fare: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    passenger_count: Mapped[int] = mapped_column(Integer, nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", server_default="INR", nullable=False)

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

    user: Mapped["User"] = relationship("User", back_populates="bookings")
    train_run: Mapped["TrainRun"] = relationship("TrainRun", back_populates="bookings")
    coach_class: Mapped["CoachClass"] = relationship("CoachClass", back_populates="bookings")
    passengers: Mapped[List["BookingPassenger"]] = relationship(
        "BookingPassenger",
        back_populates="booking",
        cascade="all, delete-orphan",
        order_by="BookingPassenger.passenger_number",
    )
    allocations: Mapped[List["SeatAllocation"]] = relationship(
        "SeatAllocation",
        back_populates="booking",
        primaryjoin="Booking.booking_id == SeatAllocation.booking_id",
        foreign_keys="[SeatAllocation.booking_id]",
    )
    payment_attempts: Mapped[List["PaymentAttempt"]] = relationship(
        "PaymentAttempt",
        back_populates="booking",
        order_by="PaymentAttempt.created_at",
    )
    idempotency_records: Mapped[List["IdempotencyRecord"]] = relationship(
        "IdempotencyRecord",
        back_populates="booking",
    )

    __table_args__ = (
        CheckConstraint("from_stop_sequence < to_stop_sequence", name="ck_booking_stop_order"),
        CheckConstraint(
            "booking_status IN ('HELD', 'CONFIRMED', 'EXPIRED', 'CANCELLED')",
            name="ck_booking_status",
        ),
        CheckConstraint("passenger_count >= 1", name="ck_booking_passenger_count_positive"),
        CheckConstraint("distance_km >= 0 AND total_amount >= 0", name="ck_booking_amounts_non_negative"),
        ForeignKeyConstraint(
            ["train_run_id", "from_stop_sequence"],
            ["train_run_stops.train_run_id", "train_run_stops.stop_sequence"],
            name="fk_bookings_from_stop",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["train_run_id", "to_stop_sequence"],
            ["train_run_stops.train_run_id", "train_run_stops.stop_sequence"],
            name="fk_bookings_to_stop",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "booking_id",
            "train_run_id",
            "from_stop_sequence",
            "to_stop_sequence",
            name="uq_booking_identity_segment",
        ),
    )

    def __repr__(self) -> str:
        return f"<Booking {self.pnr} ({self.booking_status}) seg=[{self.from_stop_sequence},{self.to_stop_sequence})>"


class BookingPassenger(Base):
    """Individual passenger listed under a PNR booking."""
    __tablename__ = "booking_passengers"

    passenger_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    booking_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("bookings.booking_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    passenger_number: Mapped[int] = mapped_column(Integer, nullable=False)
    passenger_name: Mapped[str] = mapped_column(String(255), nullable=False)
    age: Mapped[int] = mapped_column(Integer, nullable=False)
    gender: Mapped[str] = mapped_column(String(16), nullable=False)
    berth_preference: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    booking: Mapped["Booking"] = relationship("Booking", back_populates="passengers")
    allocation: Mapped["SeatAllocation | None"] = relationship(
        "SeatAllocation",
        back_populates="passenger",
        uselist=False,
        primaryjoin="BookingPassenger.passenger_id == SeatAllocation.passenger_id",
        foreign_keys="[SeatAllocation.passenger_id]",
    )

    __table_args__ = (
        UniqueConstraint("booking_id", "passenger_number", name="uq_booking_passenger_number"),
        UniqueConstraint("passenger_id", "booking_id", name="uq_passenger_id_booking"),
        CheckConstraint("passenger_number >= 1", name="ck_booking_passenger_number_positive"),
        CheckConstraint("age BETWEEN 1 AND 120", name="ck_booking_passenger_age_valid"),
        CheckConstraint("gender IN ('MALE', 'FEMALE', 'OTHER')", name="ck_booking_passenger_gender"),
        CheckConstraint(
            "berth_preference IS NULL OR berth_preference IN "
            "('LOWER', 'MIDDLE', 'UPPER', 'SIDE_LOWER', 'SIDE_UPPER', 'WINDOW', 'AISLE', 'NONE')",
            name="ck_booking_passenger_berth_pref",
        ),
    )

    def __repr__(self) -> str:
        return f"<BookingPassenger #{self.passenger_number} {self.passenger_name}>"


class SeatAllocation(Base):
    """
    Segment-level physical seat occupancy record.
    Enforces non-overlapping active intervals [from_stop_sequence, to_stop_sequence)
    per run_seat_id using PostgreSQL btree_gist GiST exclusion constraints.
    """
    __tablename__ = "seat_allocations"

    allocation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    booking_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True, nullable=False)
    passenger_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True, nullable=False)
    train_run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True, nullable=False)
    run_seat_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True, nullable=False)
    from_stop_sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    to_stop_sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="HELD", server_default="HELD", nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True, nullable=True)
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

    booking: Mapped["Booking"] = relationship(
        "Booking",
        back_populates="allocations",
        primaryjoin="SeatAllocation.booking_id == Booking.booking_id",
        foreign_keys="[SeatAllocation.booking_id]",
    )
    passenger: Mapped["BookingPassenger"] = relationship(
        "BookingPassenger",
        back_populates="allocation",
        primaryjoin="SeatAllocation.passenger_id == BookingPassenger.passenger_id",
        foreign_keys="[SeatAllocation.passenger_id]",
    )
    run_seat: Mapped["RunSeat"] = relationship(
        "RunSeat",
        back_populates="allocations",
        primaryjoin="SeatAllocation.run_seat_id == RunSeat.run_seat_id",
        foreign_keys="[SeatAllocation.run_seat_id]",
    )

    __table_args__ = (
        CheckConstraint("from_stop_sequence < to_stop_sequence", name="ck_seat_alloc_stop_order"),
        CheckConstraint(
            "status IN ('HELD', 'CONFIRMED', 'EXPIRED', 'CANCELLED')",
            name="ck_seat_alloc_status",
        ),
        ForeignKeyConstraint(
            ["passenger_id", "booking_id"],
            ["booking_passengers.passenger_id", "booking_passengers.booking_id"],
            name="fk_alloc_passenger_booking",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["booking_id", "train_run_id", "from_stop_sequence", "to_stop_sequence"],
            [
                "bookings.booking_id",
                "bookings.train_run_id",
                "bookings.from_stop_sequence",
                "bookings.to_stop_sequence",
            ],
            name="fk_alloc_booking_segment",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["run_seat_id", "train_run_id"],
            ["run_seats.run_seat_id", "run_seats.train_run_id"],
            name="fk_alloc_run_seat",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["train_run_id", "from_stop_sequence"],
            ["train_run_stops.train_run_id", "train_run_stops.stop_sequence"],
            name="fk_alloc_from_stop",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["train_run_id", "to_stop_sequence"],
            ["train_run_stops.train_run_id", "train_run_stops.stop_sequence"],
            name="fk_alloc_to_stop",
            ondelete="RESTRICT",
        ),
        ExcludeConstraint(
            (column("run_seat_id"), "="),
            (func.int4range(column("from_stop_sequence"), column("to_stop_sequence"), "[)"), "&&"),
            name="excl_seat_allocation_no_overlap",
            using="gist",
            where=text("status IN ('HELD', 'CONFIRMED')"),
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<SeatAllocation run_seat={self.run_seat_id} "
            f"[{self.from_stop_sequence},{self.to_stop_sequence}) ({self.status})>"
        )
