"""
Reproducible Comparative Concurrency Benchmark Runner for SeatLock.

Compares three PostgreSQL concurrency strategies against identical datasets and
workloads using real PostgreSQL 17 connections in `seatlock_test`:
1. Read Committed + SELECT ... FOR UPDATE
2. Read Committed + Conditional Atomic UPDATE
3. Serializable Isolation + Bounded Retry Policy (backoff + jitter)

Verifies database invariants (zero duplicate active reservations, zero inventory
inconsistencies) after every single trial and writes CSV + JSON results.
"""
import concurrent.futures
import csv
from datetime import date, datetime, timezone
from decimal import Decimal
import json
import os
import platform
import statistics
import sys
import threading
import time
import uuid

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.base import Base
from app.db.models.coach import Coach
from app.db.models.seat import Seat
from app.db.models.trip import Trip
from app.db.models.trip_seat import TripSeat
from benchmarks.scenarios.definitions import SCENARIOS, ScenarioSpec, build_workload
from benchmarks.strategies import AttemptOutcome, StrategyName, execute_claim

STRATEGIES: list[StrategyName] = ["select_for_update", "conditional_update", "serializable"]
TRIALS_PER_CASE = 3


def percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    idx = int(round((pct / 100.0) * (len(sorted_values) - 1)))
    return round(sorted_values[idx], 3)


def seed_benchmark_trip(session_factory: sessionmaker, seat_count: int) -> tuple[uuid.UUID, list[uuid.UUID], Decimal, Decimal]:
    """Create a fresh isolated benchmark trip with `seat_count` AVAILABLE seats."""
    trip_id = uuid.uuid4()
    base_fare = Decimal("1100.00")
    surcharge = Decimal("50.00")
    seat_ids: list[uuid.UUID] = []

    with session_factory() as s:
        trip = Trip(
            id=trip_id,
            train_number=f"BM-{trip_id.hex[:4]}",
            train_name="Benchmark Express",
            origin_station_code="NDLS",
            destination_station_code="MMCT",
            departure_timestamp=datetime(2026, 11, 10, 16, 55, tzinfo=timezone.utc),
            arrival_timestamp=datetime(2026, 11, 11, 8, 35, tzinfo=timezone.utc),
            travel_date=date(2026, 11, 10),
            base_fare=base_fare,
            currency="INR",
        )
        s.add(trip)
        s.flush()

        # Split into 3 coaches of 48/48/24 = 120 seats
        coach_specs = [
            ("B1", "2A", 48, 8, 6),
            ("B2", "2A", 48, 8, 6),
            ("B3", "2A", 24, 4, 6),
        ]
        cols = ["A", "B", "C", "D", "E", "F"]
        for c_code, t_class, cap, rows, cpr in coach_specs:
            if len(seat_ids) >= seat_count:
                break
            coach = Coach(
                id=uuid.uuid4(),
                trip_id=trip_id,
                coach_code=c_code,
                travel_class=t_class,
                capacity=cap,
                rows=rows,
                columns_per_row=cpr,
                layout_pattern="2-aisle-2-side-2",
            )
            s.add(coach)
            s.flush()
            for r in range(1, rows + 1):
                for col in cols:
                    if len(seat_ids) >= seat_count:
                        break
                    sid = uuid.uuid4()
                    seat_ids.append(sid)
                    s.add(
                        Seat(
                            id=sid,
                            coach_id=coach.id,
                            seat_number=f"{r}{col}",
                            row_number=r,
                            column_code=col,
                            berth_classification="SIDE_LOWER" if col == "E" else "WINDOW" if col in ("A", "D") else "AISLE",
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


def verify_and_cleanup_trip(session_factory: sessionmaker, trip_id: uuid.UUID) -> tuple[int, int]:
    """Verify PostgreSQL invariants for this trip and remove benchmark fixture rows."""
    with session_factory() as s:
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

        # Clean up child rows safely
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


def run_single_trial(
    strategy: StrategyName,
    spec: ScenarioSpec,
    trial_num: int,
    rc_factory: sessionmaker,
    ser_factory: sessionmaker,
) -> dict:
    trip_id, seat_ids, base_fare, surcharge = seed_benchmark_trip(rc_factory, spec.seat_pool_size)
    workload = build_workload(spec, seed=100 + trial_num)
    barrier = threading.Barrier(min(spec.concurrency, len(workload)))

    def _worker(req_spec):
        if req_spec.request_index < spec.concurrency:
            try:
                barrier.wait(timeout=10)
            except threading.BrokenBarrierError:
                pass
        return execute_claim(
            strategy=strategy,
            rc_session_factory=rc_factory,
            serializable_session_factory=ser_factory,
            trip_id=trip_id,
            seat_id=seat_ids[req_spec.seat_index],
            base_fare=base_fare,
            surcharge=surcharge,
            user_email=req_spec.user_email,
            user_name=req_spec.user_name,
            idempotency_key=req_spec.idempotency_key,
        )

    wall_start = time.perf_counter()
    outcomes: list[AttemptOutcome] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=spec.concurrency) as pool:
        futures = [pool.submit(_worker, req) for req in workload]
        for fut in concurrent.futures.as_completed(futures):
            outcomes.append(fut.result())
    wall_elapsed_s = time.perf_counter() - wall_start

    dup_active, inconsistencies = verify_and_cleanup_trip(rc_factory, trip_id)

    latencies = sorted(o.latency_ms for o in outcomes)
    success_count = sum(1 for o in outcomes if o.outcome == "SUCCESS")
    conflict_count = sum(1 for o in outcomes if o.outcome == "CONFLICT")
    error_count = sum(1 for o in outcomes if o.outcome == "ERROR")
    total_retries = sum(o.retries for o in outcomes)
    retried_requests = sum(1 for o in outcomes if o.retries > 0)
    unique_refs = len({o.reservation_ref for o in outcomes if o.reservation_ref})

    total = len(outcomes)
    return {
        "strategy": strategy,
        "scenario": spec.name,
        "trial": trial_num,
        "concurrency": spec.concurrency,
        "total_requests": total,
        "success_count": success_count,
        "unique_reservations_created": unique_refs,
        "conflict_count": conflict_count,
        "error_count": error_count,
        "total_retries": total_retries,
        "retried_requests": retried_requests,
        "wall_time_s": round(wall_elapsed_s, 4),
        "throughput_rps": round(total / wall_elapsed_s, 2) if wall_elapsed_s > 0 else 0.0,
        "p50_ms": percentile(latencies, 50),
        "p95_ms": percentile(latencies, 95),
        "p99_ms": percentile(latencies, 99),
        "conflict_rate_pct": round((conflict_count / total) * 100.0, 2),
        "retry_rate_pct": round((retried_requests / total) * 100.0, 2),
        "error_rate_pct": round((error_count / total) * 100.0, 2),
        "duplicate_active_reservations": dup_active,
        "inventory_inconsistencies": inconsistencies,
    }


def main() -> int:
    test_url = settings.get_test_database_url()
    rc_engine = create_engine(
        test_url,
        pool_size=30,
        max_overflow=35,
        pool_pre_ping=True,
        isolation_level="READ COMMITTED",
    )
    ser_engine = create_engine(
        test_url,
        pool_size=30,
        max_overflow=35,
        pool_pre_ping=True,
        isolation_level="SERIALIZABLE",
    )
    Base.metadata.create_all(bind=rc_engine)

    rc_factory = sessionmaker(autocommit=False, autoflush=False, bind=rc_engine, expire_on_commit=False)
    ser_factory = sessionmaker(autocommit=False, autoflush=False, bind=ser_engine, expire_on_commit=False)

    with rc_factory() as s:
        pg_version = s.execute(text("SELECT version()")).scalar_one()

    # Warmup pass across all 3 strategies
    print("Warming up PostgreSQL connection pools and strategies...")
    warmup_spec = ScenarioSpec("warmup", "Warmup", 20, 10, 5, 5)
    for strat in STRATEGIES:
        run_single_trial(strat, warmup_spec, 0, rc_factory, ser_factory)

    raw_rows: list[dict] = []
    for spec in SCENARIOS:
        for strat in STRATEGIES:
            for trial in range(1, TRIALS_PER_CASE + 1):
                print(f"Running strategy={strat} scenario={spec.name} trial={trial}/{TRIALS_PER_CASE}...")
                row = run_single_trial(strat, spec, trial, rc_factory, ser_factory)
                assert row["duplicate_active_reservations"] == 0, f"Invariant failure: {row}"
                assert row["inventory_inconsistencies"] == 0, f"Inventory mismatch: {row}"
                raw_rows.append(row)

    results_dir = os.path.join(os.path.dirname(__file__), "results")
    os.makedirs(results_dir, exist_ok=True)

    raw_csv_path = os.path.join(results_dir, "raw_trials.csv")
    fieldnames = list(raw_rows[0].keys())
    with open(raw_csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(raw_rows)

    # Aggregate mean metrics across trials per (scenario, strategy)
    summary_rows: list[dict] = []
    for spec in SCENARIOS:
        for strat in STRATEGIES:
            grp = [r for r in raw_rows if r["scenario"] == spec.name and r["strategy"] == strat]
            summary_rows.append(
                {
                    "scenario": spec.name,
                    "strategy": strat,
                    "trials": len(grp),
                    "concurrency": spec.concurrency,
                    "total_requests": spec.total_requests,
                    "mean_throughput_rps": round(statistics.mean(r["throughput_rps"] for r in grp), 2),
                    "stdev_throughput_rps": round(statistics.stdev(r["throughput_rps"] for r in grp), 2),
                    "mean_p50_ms": round(statistics.mean(r["p50_ms"] for r in grp), 2),
                    "mean_p95_ms": round(statistics.mean(r["p95_ms"] for r in grp), 2),
                    "mean_p99_ms": round(statistics.mean(r["p99_ms"] for r in grp), 2),
                    "mean_success_count": round(statistics.mean(r["success_count"] for r in grp), 2),
                    "mean_unique_reservations": round(statistics.mean(r["unique_reservations_created"] for r in grp), 2),
                    "mean_conflict_rate_pct": round(statistics.mean(r["conflict_rate_pct"] for r in grp), 2),
                    "mean_retry_rate_pct": round(statistics.mean(r["retry_rate_pct"] for r in grp), 2),
                    "mean_error_rate_pct": round(statistics.mean(r["error_rate_pct"] for r in grp), 2),
                    "total_duplicate_active_reservations": sum(r["duplicate_active_reservations"] for r in grp),
                    "total_inventory_inconsistencies": sum(r["inventory_inconsistencies"] for r in grp),
                }
            )

    summary_csv_path = os.path.join(results_dir, "summary.csv")
    with open(summary_csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()))
        writer.writeheader()
        writer.writerows(summary_rows)

    metadata = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "os": platform.platform(),
        "python_version": platform.python_version(),
        "postgresql_version": pg_version,
        "cpu_count": os.cpu_count(),
        "pool_size": 30,
        "max_overflow": 35,
        "dataset_seats_per_trial": 120,
        "trials_per_case": TRIALS_PER_CASE,
        "max_serializable_retries": 5,
        "database_target": "seatlock_test",
    }

    summary_json_path = os.path.join(results_dir, "summary.json")
    with open(summary_json_path, "w", encoding="utf-8") as f:
        json.dump({"environment": metadata, "summary": summary_rows, "raw_trials": raw_rows}, f, indent=2)

    print(f"Benchmark completed! Saved:\n- {raw_csv_path}\n- {summary_csv_path}\n- {summary_json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
