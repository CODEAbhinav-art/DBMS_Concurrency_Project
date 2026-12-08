"""
Interactive Concurrency Lab Engine.

Executes real multi-threaded PostgreSQL contention tests from the API against
temporary isolated trip/coach/seat fixtures, verifies SQL invariants after each run,
and cleans up the scratch rows so user-facing train schedules remain unaffected.
"""
import concurrent.futures
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal
import random
import secrets
import threading
import time
import uuid
from typing import Dict, List, Literal, Tuple

import psycopg.errors
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError, OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.db.models.coach import Coach
from app.db.models.idempotency import IdempotencyRecord
from app.db.models.outbox import OutboxEvent
from app.db.models.reservation import Reservation
from app.db.models.seat import Seat
from app.db.models.trip import Trip
from app.db.models.trip_seat import TripSeat
from app.db.models.user import User
from app.schemas.concurrency import (
    ConcurrencySimulationRequest,
    ConcurrencySimulationResponse,
    ConcurrencyStrategy,
    StrategyRunResult,
    ThreadOutcomeItem,
)
from app.services.idempotency import check_idempotency_record, compute_request_hash
from app.services.pricing import calculate_pricing

STRATEGY_LABELS: Dict[ConcurrencyStrategy, str] = {
    "select_for_update": "READ COMMITTED + SELECT FOR UPDATE",
    "conditional_update": "READ COMMITTED + Conditional Atomic UPDATE",
    "serializable": "SERIALIZABLE + Bounded Retry",
}

MAX_SERIALIZABLE_RETRIES = 5
_ENGINE_CACHE: Dict[str, Tuple[sessionmaker, sessionmaker]] = {}
_CACHE_LOCK = threading.Lock()


def _get_session_factories(db_url: str) -> Tuple[sessionmaker, sessionmaker]:
    with _CACHE_LOCK:
        if db_url not in _ENGINE_CACHE:
            rc_eng = create_engine(
                db_url, pool_size=25, max_overflow=40, pool_pre_ping=True, isolation_level="READ COMMITTED"
            )
            ser_eng = create_engine(
                db_url, pool_size=25, max_overflow=40, pool_pre_ping=True, isolation_level="SERIALIZABLE"
            )
            rc_fac = sessionmaker(autocommit=False, autoflush=False, bind=rc_eng, expire_on_commit=False)
            ser_fac = sessionmaker(autocommit=False, autoflush=False, bind=ser_eng, expire_on_commit=False)
            _ENGINE_CACHE[db_url] = (rc_fac, ser_fac)
        return _ENGINE_CACHE[db_url]


def _percentile(sorted_vals: List[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = int(round((pct / 100.0) * (len(sorted_vals) - 1)))
    return round(sorted_vals[idx], 2)


def _is_serialization_error(exc: BaseException) -> bool:
    orig = getattr(exc, "orig", exc)
    sqlstate = getattr(orig, "sqlstate", None)
    if sqlstate in ("40001", "40P01"):
        return True
    return isinstance(orig, (psycopg.errors.SerializationFailure, psycopg.errors.DeadlockDetected))


def _get_or_create_sim_user(session: Session, email: str, full_name: str) -> User:
    stmt = select(User).where(User.email == email)
    user = session.execute(stmt).scalar_one_or_none()
    if not user:
        try:
            with session.begin_nested():
                user = User(full_name=full_name, email=email, phone_number="+91 90000 11111")
                session.add(user)
                session.flush()
        except IntegrityError:
            user = session.execute(stmt).scalar_one()
    return user


def _setup_scratch_trip(rc_factory: sessionmaker, seat_count: int) -> Tuple[uuid.UUID, List[uuid.UUID], Decimal, Decimal]:
    trip_id = uuid.uuid4()
    coach_id = uuid.uuid4()
    base_fare = Decimal("1100.00")
    surcharge = Decimal("50.00")
    seat_ids: List[uuid.UUID] = []

    with rc_factory() as s:
        s.add(
            Trip(
                id=trip_id,
                train_number=f"LAB-{trip_id.hex[:4]}",
                train_name="Concurrency Lab Express",
                origin_station_code="NDLS",
                destination_station_code="MMCT",
                departure_timestamp=datetime(2026, 11, 10, 16, 55, tzinfo=timezone.utc),
                arrival_timestamp=datetime(2026, 11, 11, 8, 35, tzinfo=timezone.utc),
                travel_date=date(2026, 11, 10),
                base_fare=base_fare,
                currency="INR",
            )
        )
        s.flush()
        s.add(
            Coach(
                id=coach_id,
                trip_id=trip_id,
                coach_code="LAB",
                travel_class="2A",
                capacity=max(seat_count, 1),
                rows=max(seat_count, 1),
                columns_per_row=1,
                layout_pattern="2-aisle-2-side-2",
            )
        )
        s.flush()
        for idx in range(seat_count):
            sid = uuid.uuid4()
            seat_ids.append(sid)
            s.add(
                Seat(
                    id=sid,
                    coach_id=coach_id,
                    seat_number=f"{idx + 1}E",
                    row_number=idx + 1,
                    column_code="E",
                    berth_classification="SIDE_LOWER",
                )
            )
            s.add(
                TripSeat(
                    id=uuid.uuid4(),
                    trip_id=trip_id,
                    seat_id=sid,
                    status="AVAILABLE",
                    fare_surcharge=surcharge,
                )
            )
        s.commit()

    return trip_id, seat_ids, base_fare, surcharge


def _verify_and_cleanup(rc_factory: sessionmaker, trip_id: uuid.UUID) -> Tuple[int, int]:
    with rc_factory() as s:
        dup_active = s.execute(
            text(
                """
                SELECT COUNT(*) FROM (
                    SELECT trip_id, seat_id
                    FROM reservations
                    WHERE trip_id = :t AND status IN ('HELD', 'CONFIRMED')
                    GROUP BY trip_id, seat_id
                    HAVING COUNT(*) > 1
                ) d
                """
            ),
            {"t": trip_id},
        ).scalar_one()

        inconsistencies = s.execute(
            text(
                """
                SELECT COUNT(*)
                FROM trip_seats ts
                FULL OUTER JOIN reservations r
                  ON ts.trip_id = r.trip_id AND ts.seat_id = r.seat_id AND r.status IN ('HELD', 'CONFIRMED')
                WHERE (ts.trip_id = :t OR r.trip_id = :t)
                  AND (
                    (r.id IS NOT NULL AND ts.status = 'AVAILABLE')
                    OR (ts.status IN ('HELD', 'BOOKED') AND r.id IS NULL)
                  )
                """
            ),
            {"t": trip_id},
        ).scalar_one()

        s.execute(
            text("DELETE FROM outbox_events WHERE aggregate_id IN (SELECT reservation_reference FROM reservations WHERE trip_id = :t)"),
            {"t": trip_id},
        )
        s.execute(
            text("DELETE FROM idempotency_records WHERE reservation_id IN (SELECT id FROM reservations WHERE trip_id = :t)"),
            {"t": trip_id},
        )
        s.execute(text("DELETE FROM reservations WHERE trip_id = :t"), {"t": trip_id})
        s.execute(text("DELETE FROM trip_seats WHERE trip_id = :t"), {"t": trip_id})
        s.execute(text("DELETE FROM seats WHERE coach_id IN (SELECT id FROM coaches WHERE trip_id = :t)"), {"t": trip_id})
        s.execute(text("DELETE FROM coaches WHERE trip_id = :t"), {"t": trip_id})
        s.execute(text("DELETE FROM trips WHERE id = :t"), {"t": trip_id})
        s.commit()

    return int(dup_active), int(inconsistencies)


def _claim_once(
    strategy: ConcurrencyStrategy,
    session: Session,
    trip_id: uuid.UUID,
    seat_id: uuid.UUID,
    base_fare: Decimal,
    surcharge: Decimal,
    email: str,
    name: str,
    idemp_key: str,
) -> Tuple[Literal["SUCCESS", "CONFLICT"], str]:
    user = _get_or_create_sim_user(session, email, name)
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:scope, 0))"),
        {"scope": f"{user.id}:{idemp_key}"},
    )
    payload_hash = compute_request_hash({"tripId": str(trip_id), "seatId": str(seat_id), "email": email})
    cached = check_idempotency_record(session, user.id, idemp_key, payload_hash)
    if cached is not None:
        return ("SUCCESS", cached["reservationId"])

    db_now = session.execute(text("SELECT clock_timestamp()")).scalar_one()
    if db_now.tzinfo is None:
        db_now = db_now.replace(tzinfo=timezone.utc)
    expires_at = db_now + timedelta(minutes=10)

    if strategy == "conditional_update":
        claimed = session.execute(
            text(
                """
                UPDATE trip_seats
                SET status = 'HELD',
                    held_expires_at = :exp,
                    version = version + 1,
                    updated_at = :now
                WHERE trip_id = :t AND seat_id = :s AND status = 'AVAILABLE'
                RETURNING id
                """
            ),
            {"t": trip_id, "s": seat_id, "exp": expires_at, "now": db_now},
        ).scalar_one_or_none()
        if claimed is None:
            session.rollback()
            return ("CONFLICT", "CONDITIONAL_UPDATE_ZERO_ROWS")
    elif strategy == "select_for_update":
        trip_seat = session.execute(
            select(TripSeat).where(TripSeat.trip_id == trip_id, TripSeat.seat_id == seat_id).with_for_update()
        ).scalar_one_or_none()
        if not trip_seat or trip_seat.status != "AVAILABLE":
            session.rollback()
            return ("CONFLICT", "SEAT_ALREADY_HELD")
        trip_seat.status = "HELD"
        trip_seat.held_expires_at = expires_at
        trip_seat.version += 1
        trip_seat.updated_at = db_now
    else:
        trip_seat = session.execute(
            select(TripSeat).where(TripSeat.trip_id == trip_id, TripSeat.seat_id == seat_id)
        ).scalar_one_or_none()
        if not trip_seat or trip_seat.status != "AVAILABLE":
            session.rollback()
            return ("CONFLICT", "SEAT_ALREADY_HELD")
        trip_seat.status = "HELD"
        trip_seat.held_expires_at = expires_at
        trip_seat.version += 1
        trip_seat.updated_at = db_now

    pricing = calculate_pricing(base_fare, surcharge)
    res_ref = f"SL-LAB-{secrets.token_hex(4).upper()}"
    reservation = Reservation(
        id=uuid.uuid4(),
        reservation_reference=res_ref,
        user_id=user.id,
        trip_id=trip_id,
        seat_id=seat_id,
        status="HELD",
        hold_expiration_timestamp=expires_at,
        base_fare=pricing.base_fare,
        seat_surcharge=pricing.berth_modifier,
        reservation_fee=pricing.reservation_fee,
        service_charge=pricing.service_fee,
        total_amount=pricing.total_amount,
        currency="INR",
        created_at=db_now,
        updated_at=db_now,
    )
    session.add(reservation)
    session.add(
        OutboxEvent(
            event_type="RESERVATION_HELD",
            aggregate_id=res_ref,
            payload={"reservationId": res_ref, "tripId": str(trip_id), "seatId": str(seat_id)},
            processing_status="PENDING",
            created_at=db_now,
        )
    )
    session.add(
        IdempotencyRecord(
            user_id=user.id,
            idempotency_key=idemp_key,
            request_hash=payload_hash,
            processing_status="SUCCEEDED",
            stored_response={"reservationId": res_ref, "status": "HELD"},
            reservation_id=reservation.id,
            created_at=db_now,
            updated_at=db_now,
        )
    )
    session.commit()
    return ("SUCCESS", res_ref)


def _execute_strategy_run(
    strategy: ConcurrencyStrategy,
    mode: str,
    concurrency: int,
    seat_count: int,
    rc_factory: sessionmaker,
    ser_factory: sessionmaker,
) -> StrategyRunResult:
    effective_seats = 1 if mode == "idempotency_storm" else seat_count
    trip_id, seat_ids, base_fare, surcharge = _setup_scratch_trip(rc_factory, effective_seats)
    shared_key = f"lab-shared-{uuid.uuid4().hex[:10]}"
    barrier = threading.Barrier(concurrency)

    def _worker(idx: int) -> ThreadOutcomeItem:
        try:
            barrier.wait(timeout=10)
        except threading.BrokenBarrierError:
            pass

        seat_id = seat_ids[idx % len(seat_ids)]
        if mode == "idempotency_storm":
            email = "lab.idempotent@seatlock.dev"
            name = "Idempotent Passenger"
            idemp_key = shared_key
        else:
            email = f"lab.worker.{idx}.{uuid.uuid4().hex[:5]}@seatlock.dev"
            name = f"Lab Worker {idx}"
            idemp_key = f"lab-key-{idx}-{uuid.uuid4().hex[:8]}"

        t0 = time.perf_counter()
        retries = 0

        if strategy != "serializable":
            s = rc_factory()
            try:
                status_str, detail = _claim_once(
                    strategy, s, trip_id, seat_id, base_fare, surcharge, email, name, idemp_key
                )
                ms = round((time.perf_counter() - t0) * 1000.0, 2)
                if status_str == "SUCCESS":
                    return ThreadOutcomeItem(workerIndex=idx, outcome="SUCCESS", retries=0, latencyMs=ms, reservationRef=detail)
                return ThreadOutcomeItem(workerIndex=idx, outcome="CONFLICT", retries=0, latencyMs=ms, detail=detail)
            except IntegrityError:
                s.rollback()
                ms = round((time.perf_counter() - t0) * 1000.0, 2)
                return ThreadOutcomeItem(workerIndex=idx, outcome="CONFLICT", retries=0, latencyMs=ms, detail="PARTIAL_INDEX_CONFLICT")
            except Exception as exc:
                s.rollback()
                ms = round((time.perf_counter() - t0) * 1000.0, 2)
                return ThreadOutcomeItem(workerIndex=idx, outcome="ERROR", retries=0, latencyMs=ms, detail=str(exc))
            finally:
                s.close()

        for attempt in range(MAX_SERIALIZABLE_RETRIES + 1):
            s = ser_factory()
            try:
                status_str, detail = _claim_once(
                    strategy, s, trip_id, seat_id, base_fare, surcharge, email, name, idemp_key
                )
                ms = round((time.perf_counter() - t0) * 1000.0, 2)
                if status_str == "SUCCESS":
                    return ThreadOutcomeItem(workerIndex=idx, outcome="SUCCESS", retries=retries, latencyMs=ms, reservationRef=detail)
                return ThreadOutcomeItem(workerIndex=idx, outcome="CONFLICT", retries=retries, latencyMs=ms, detail=detail)
            except (DBAPIError, OperationalError) as exc:
                s.rollback()
                if _is_serialization_error(exc) and attempt < MAX_SERIALIZABLE_RETRIES:
                    retries += 1
                    time.sleep(min(0.06, 0.004 * (2 ** attempt)) + random.uniform(0.001, 0.006))
                    continue
                ms = round((time.perf_counter() - t0) * 1000.0, 2)
                if _is_serialization_error(exc):
                    return ThreadOutcomeItem(workerIndex=idx, outcome="CONFLICT", retries=retries, latencyMs=ms, detail="SERIALIZABLE_RETRY_EXHAUSTED")
                return ThreadOutcomeItem(workerIndex=idx, outcome="ERROR", retries=retries, latencyMs=ms, detail=str(exc))
            except Exception as exc:
                s.rollback()
                ms = round((time.perf_counter() - t0) * 1000.0, 2)
                return ThreadOutcomeItem(workerIndex=idx, outcome="ERROR", retries=retries, latencyMs=ms, detail=str(exc))
            finally:
                s.close()

        ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return ThreadOutcomeItem(workerIndex=idx, outcome="CONFLICT", retries=retries, latencyMs=ms, detail="RETRY_EXHAUSTED")

    wall_start = time.perf_counter()
    outcomes: List[ThreadOutcomeItem] = []
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
            futures = [pool.submit(_worker, i) for i in range(concurrency)]
            for f in concurrent.futures.as_completed(futures):
                outcomes.append(f.result())
    finally:
        wall_ms = round((time.perf_counter() - wall_start) * 1000.0, 2)
        dup_active, inv_mismatch = _verify_and_cleanup(rc_factory, trip_id)

    outcomes.sort(key=lambda o: o.workerIndex)
    latencies = sorted(o.latencyMs for o in outcomes)
    success_items = [o for o in outcomes if o.outcome == "SUCCESS"]
    conflict_count = sum(1 for o in outcomes if o.outcome == "CONFLICT")
    error_count = sum(1 for o in outcomes if o.outcome == "ERROR")
    unique_refs = {o.reservationRef for o in success_items if o.reservationRef}
    throughput = round(len(outcomes) / (wall_ms / 1000.0), 2) if wall_ms > 0 else 0.0

    return StrategyRunResult(
        strategy=strategy,
        strategyLabel=STRATEGY_LABELS[strategy],
        concurrency=concurrency,
        totalRequests=len(outcomes),
        successCount=len(success_items),
        uniqueReservationsCreated=len(unique_refs),
        conflictCount=conflict_count,
        errorCount=error_count,
        totalRetries=sum(o.retries for o in outcomes),
        wallTimeMs=wall_ms,
        throughputRps=throughput,
        minMs=round(min(latencies), 2) if latencies else 0.0,
        p50Ms=_percentile(latencies, 50),
        p95Ms=_percentile(latencies, 95),
        p99Ms=_percentile(latencies, 99),
        maxMs=round(max(latencies), 2) if latencies else 0.0,
        duplicateActiveReservations=dup_active,
        inventoryInconsistencies=inv_mismatch,
        winnerRef=next(iter(unique_refs), None),
        threadSample=outcomes[:25],
    )


def run_concurrency_simulation(
    session: Session,
    req: ConcurrencySimulationRequest,
) -> ConcurrencySimulationResponse:
    """Execute a live PostgreSQL concurrency simulation for the Concurrency Lab UI."""
    bind = session.get_bind()
    engine = getattr(bind, "engine", bind)
    db_url = engine.url.render_as_string(hide_password=False)
    pg_version = session.execute(text("SELECT version()")).scalar_one()

    rc_factory, ser_factory = _get_session_factories(db_url)

    if req.mode == "compare_strategies":
        strategies_to_run: List[ConcurrencyStrategy] = ["select_for_update", "conditional_update", "serializable"]
    else:
        strategies_to_run = [req.strategy]

    results = [
        _execute_strategy_run(
            strategy=strat,
            mode=req.mode,
            concurrency=req.concurrency,
            seat_count=req.seatCount,
            rc_factory=rc_factory,
            ser_factory=ser_factory,
        )
        for strat in strategies_to_run
    ]

    invariant_ok = all(r.duplicateActiveReservations == 0 and r.inventoryInconsistencies == 0 for r in results)

    return ConcurrencySimulationResponse(
        mode=req.mode,
        concurrency=req.concurrency,
        databaseEngine=pg_version.split(",")[0],
        isolationNote=(
            "Executed using real independent PostgreSQL sessions synchronized at a threading.Barrier "
            "on temporary trip fixtures, followed by SQL invariant verification and cleanup."
        ),
        invariantPassed=invariant_ok,
        results=results,
    )
