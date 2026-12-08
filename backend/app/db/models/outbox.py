import uuid
from datetime import datetime
from typing import Any, Dict
from sqlalchemy import String, Integer, DateTime, CheckConstraint, func, Index
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base


class OutboxEvent(Base):
    """
    Transactional Outbox Pattern.
    Guarantees reliable message publishing by persisting domain events
    in the same ACID database transaction as reservation state changes.
    """
    __tablename__ = "outbox_events"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    event_type: Mapped[str] = mapped_column(
        String(100),
        index=True,
        nullable=False,
    )
    aggregate_id: Mapped[str] = mapped_column(
        String(100),
        index=True,
        nullable=False,
    )
    payload: Mapped[Dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
    )
    processing_status: Mapped[str] = mapped_column(
        String(20),
        default="PENDING",
        nullable=False,
    )
    retry_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        index=True,
        nullable=False,
    )
    processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    __table_args__ = (
        CheckConstraint(
            "processing_status IN ('PENDING', 'PROCESSING', 'PUBLISHED', 'FAILED')",
            name="ck_outbox_processing_status",
        ),
        Index("ix_outbox_pending_events", "processing_status", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<OutboxEvent {self.event_type} aggregate={self.aggregate_id} status={self.processing_status}>"
