import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, List
from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.coach import Coach
    from app.db.models.booking import Booking


class CoachClass(Base):
    """Travel class master definitions (1A, 2A, 3A, SL, CC, 2S)."""
    __tablename__ = "coach_classes"

    class_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    class_code: Mapped[str] = mapped_column(String(10), unique=True, index=True, nullable=False)
    class_name: Mapped[str] = mapped_column(String(100), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    coaches: Mapped[List["Coach"]] = relationship("Coach", back_populates="coach_class")
    fare_rules: Mapped[List["FareRule"]] = relationship("FareRule", back_populates="coach_class")
    bookings: Mapped[List["Booking"]] = relationship("Booking", back_populates="coach_class")

    def __repr__(self) -> str:
        return f"<CoachClass {self.class_code} ({self.class_name})>"


class FareRule(Base):
    """Distance-based pricing schedule per travel class and effective date window."""
    __tablename__ = "fare_rules"

    fare_rule_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    class_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("coach_classes.class_id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    base_fare: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    fare_per_km: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    reservation_charge: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    service_charge: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    coach_class: Mapped["CoachClass"] = relationship("CoachClass", back_populates="fare_rules")

    __table_args__ = (
        UniqueConstraint("class_id", "effective_from", name="uq_fare_rule_class_effective"),
        CheckConstraint("base_fare >= 0", name="ck_fare_rule_base_non_negative"),
        CheckConstraint("fare_per_km >= 0", name="ck_fare_rule_per_km_non_negative"),
        CheckConstraint("reservation_charge >= 0", name="ck_fare_rule_reservation_non_negative"),
        CheckConstraint("service_charge >= 0", name="ck_fare_rule_service_non_negative"),
        CheckConstraint(
            "effective_until IS NULL OR effective_until >= effective_from",
            name="ck_fare_rule_effective_range",
        ),
    )

    def __repr__(self) -> str:
        return f"<FareRule class={self.class_id} base={self.base_fare} per_km={self.fare_per_km}>"
