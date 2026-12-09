import uuid
from datetime import date, datetime, time
from typing import TYPE_CHECKING, List
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Time,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.coach import Coach
    from app.db.models.station import Station
    from app.db.models.train_run import TrainRun


class Train(Base):
    """Permanent train master definition independent of individual calendar dates."""
    __tablename__ = "trains"

    train_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    train_number: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False)
    train_name: Mapped[str] = mapped_column(String(255), nullable=False)
    train_type: Mapped[str] = mapped_column(String(50), default="EXPRESS", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    routes: Mapped[List["TrainRoute"]] = relationship(
        "TrainRoute", back_populates="train", cascade="all, delete-orphan"
    )
    service_days: Mapped[List["TrainServiceDay"]] = relationship(
        "TrainServiceDay", back_populates="train", cascade="all, delete-orphan"
    )
    coaches: Mapped[List["Coach"]] = relationship(
        "Coach", back_populates="train", cascade="all, delete-orphan", order_by="Coach.coach_position"
    )

    def __repr__(self) -> str:
        return f"<Train {self.train_number} {self.train_name}>"


class TrainRoute(Base):
    """Directional versioned route for a train."""
    __tablename__ = "train_routes"

    route_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    train_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("trains.train_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    route_code: Mapped[str] = mapped_column(String(40), nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    train: Mapped["Train"] = relationship("Train", back_populates="routes")
    stops: Mapped[List["RouteStop"]] = relationship(
        "RouteStop", back_populates="route", cascade="all, delete-orphan", order_by="RouteStop.stop_sequence"
    )
    runs: Mapped[List["TrainRun"]] = relationship("TrainRun", back_populates="route")

    __table_args__ = (
        UniqueConstraint("train_id", "route_code", name="uq_train_route_code"),
        CheckConstraint(
            "effective_until IS NULL OR effective_until >= effective_from",
            name="ck_train_route_effective_range",
        ),
    )

    def __repr__(self) -> str:
        return f"<TrainRoute {self.route_code} train={self.train_id}>"


class RouteStop(Base):
    """Ordered intermediate station stop with arrival/departure day offsets for overnight journeys."""
    __tablename__ = "route_stops"

    route_stop_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    route_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("train_routes.route_id", ondelete="CASCADE"),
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
    arrival_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    departure_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    arrival_day_offset: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    departure_day_offset: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    distance_from_origin: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)

    route: Mapped["TrainRoute"] = relationship("TrainRoute", back_populates="stops")
    station: Mapped["Station"] = relationship("Station", back_populates="route_stops")

    __table_args__ = (
        UniqueConstraint("route_id", "stop_sequence", name="uq_route_stop_sequence"),
        UniqueConstraint("route_id", "station_id", name="uq_route_stop_station"),
        CheckConstraint("stop_sequence >= 1", name="ck_route_stop_sequence_positive"),
        CheckConstraint("distance_from_origin >= 0", name="ck_route_stop_distance_non_negative"),
        CheckConstraint("arrival_day_offset >= 0 AND departure_day_offset >= 0", name="ck_route_stop_day_offsets"),
        CheckConstraint("arrival_day_offset <= departure_day_offset", name="ck_route_stop_day_order"),
    )

    def __repr__(self) -> str:
        return f"<RouteStop seq={self.stop_sequence} station={self.station_id}>"


class TrainServiceDay(Base):
    """Operating weekday schedule (0=Monday .. 6=Sunday)."""
    __tablename__ = "train_service_days"

    train_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("trains.train_id", ondelete="CASCADE"),
        primary_key=True,
    )
    day_of_week: Mapped[int] = mapped_column(SmallInteger, primary_key=True)

    train: Mapped["Train"] = relationship("Train", back_populates="service_days")

    __table_args__ = (
        CheckConstraint("day_of_week BETWEEN 0 AND 6", name="ck_train_service_day_valid"),
    )
