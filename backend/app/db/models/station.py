import uuid
from datetime import datetime
from typing import TYPE_CHECKING, List
from sqlalchemy import Boolean, DateTime, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.train import RouteStop
    from app.db.models.train_run import TrainRunStop


class Station(Base):
    """Master railway station directory keyed by official station code."""
    __tablename__ = "stations"

    station_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    station_code: Mapped[str] = mapped_column(
        String(10),
        unique=True,
        index=True,
        nullable=False,
    )
    station_name: Mapped[str] = mapped_column(String(255), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    route_stops: Mapped[List["RouteStop"]] = relationship("RouteStop", back_populates="station")
    run_stops: Mapped[List["TrainRunStop"]] = relationship("TrainRunStop", back_populates="station")

    def __repr__(self) -> str:
        return f"<Station {self.station_code} ({self.city})>"
