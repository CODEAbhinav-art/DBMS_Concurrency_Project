"""
Transactional Outbox Worker.

Processes PENDING and retryable FAILED domain events persisted in `outbox_events`
in small batches using FOR UPDATE SKIP LOCKED. No external broker (Kafka/RabbitMQ)
is used; this local worker dispatches idempotently to structured logging / local sink.
"""
import argparse
import logging
import time
from typing import Callable, Dict, Optional
from sqlalchemy import select, text
from sqlalchemy.orm import sessionmaker

from app.db.session import SessionLocal
from app.db.models.outbox import OutboxEvent

log = logging.getLogger(__name__)


def default_event_handler(event: OutboxEvent) -> None:
    """
    Default local idempotent event consumer: logs event delivery cleanly.
    """
    log.info(
        "Outbox delivered event_id=%s type=%s aggregate=%s",
        event.id,
        event.event_type,
        event.aggregate_id,
    )


def process_outbox_batch(
    session_factory: sessionmaker = SessionLocal,
    limit: int = 50,
    max_retries: int = 5,
    handler: Optional[Callable[[OutboxEvent], None]] = None,
) -> Dict[str, int]:
    """
    Process up to `limit` PENDING or retryable FAILED outbox events.
    Each event is handled inside its own nested savepoint so a single handler
    failure records retry metadata without blocking valid events in the same batch.
    """
    event_handler = handler or default_event_handler
    session = session_factory()
    stats = {"processed": 0, "published": 0, "failed": 0}

    try:
        now = session.execute(text("SELECT clock_timestamp()")).scalar_one()

        events = (
            session.execute(
                select(OutboxEvent)
                .where(
                    OutboxEvent.processing_status.in_(["PENDING", "FAILED"]),
                    OutboxEvent.retry_count < max_retries,
                )
                .order_by(OutboxEvent.created_at.asc(), OutboxEvent.id.asc())
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
            .scalars()
            .all()
        )

        for event in events:
            stats["processed"] += 1
            try:
                with session.begin_nested():
                    event.processing_status = "PROCESSING"
                    event_handler(event)
                    event.processing_status = "PUBLISHED"
                    event.processed_at = now
                stats["published"] += 1
            except Exception as exc:
                log.warning(
                    "Outbox event delivery failed event_id=%s retry=%s error=%s",
                    event.id,
                    event.retry_count + 1,
                    exc,
                )
                event.retry_count += 1
                event.processing_status = "FAILED"
                stats["failed"] += 1

        session.commit()
        return stats
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def run_loop(poll_interval_seconds: int = 5, batch_size: int = 50, max_retries: int = 5) -> None:
    """Continuously poll and publish pending transactional outbox events."""
    log.info("Starting SeatLock outbox worker (interval=%ss, batch=%s)", poll_interval_seconds, batch_size)
    while True:
        try:
            stats = process_outbox_batch(limit=batch_size, max_retries=max_retries)
            if stats["processed"]:
                log.info("Outbox batch: %s", stats)
        except Exception:
            log.exception("Outbox worker batch failed; continuing after sleep")
        time.sleep(poll_interval_seconds)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="SeatLock Transactional Outbox Worker")
    parser.add_argument("--once", action="store_true", help="Process a single batch and exit")
    parser.add_argument("--interval", type=int, default=5, help="Poll interval in seconds")
    parser.add_argument("--limit", type=int, default=50, help="Batch size")
    parser.add_argument("--max-retries", type=int, default=5, help="Maximum retry attempts per event")
    args = parser.parse_args()

    if args.once:
        result = process_outbox_batch(limit=args.limit, max_retries=args.max_retries)
        log.info("Single outbox batch complete: %s", result)
    else:
        run_loop(poll_interval_seconds=args.interval, batch_size=args.limit, max_retries=args.max_retries)
