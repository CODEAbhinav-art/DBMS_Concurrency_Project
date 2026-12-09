import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any, Dict
from sqlalchemy import String, DateTime, ForeignKey, UniqueConstraint, CheckConstraint, func
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.booking import Booking
    from app.db.models.user import User
    from app.db.models.reservation import Reservation


class IdempotencyRecord(Base):
    """
    Prevents duplicate transactions, double-charges, and duplicate holds
    when clients retry network requests with the same idempotency key.
    """
    __tablename__ = "idempotency_records"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    idempotency_key: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    request_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )
    processing_status: Mapped[str] = mapped_column(
        String(20),
        default="STARTED",
        nullable=False,
    )
    stored_response: Mapped[Dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
    )
    reservation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("reservations.id", ondelete="SET NULL"),
        nullable=True,
    )
    booking_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("bookings.booking_id", ondelete="SET NULL"),
        index=True,
        nullable=True,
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
    user: Mapped["User"] = relationship("User", back_populates="idempotency_records")
    reservation: Mapped["Reservation | None"] = relationship(
        "Reservation", back_populates="idempotency_records"
    )
    booking: Mapped["Booking | None"] = relationship(
        "Booking", back_populates="idempotency_records"
    )

    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_user_idempotency_key"),
        CheckConstraint(
            "processing_status IN ('STARTED', 'SUCCEEDED', 'FAILED')",
            name="ck_idempotency_processing_status",
        ),
    )

    def __repr__(self) -> str:
        return f"<IdempotencyRecord user={self.user_id} key={self.idempotency_key} status={self.processing_status}>"
