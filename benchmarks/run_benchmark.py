"""
Reproducible Comparative Concurrency Benchmark Runner for SeatLock (Segment-Allocation Schema).

Compares three PostgreSQL concurrency strategies against identical route-segment datasets and
workloads using real PostgreSQL 17 connections in `seatlock_test`:
1. Read Committed + SELECT ... FOR UPDATE (RunSeat row locks)
2. Read Committed + Optimistic Check + GiST Exclusion Constraint (`excl_seat_allocation_no_overlap`)
3. Serializable Isolation + Bounded Retry Policy (backoff + jitter on SQLSTATE 40001)

Verifies segment-level invariants (zero overlapping active seat_allocations, zero booking/allocation
status mismatches) after every single trial and writes CSV + JSON results.
"""
import concurrent.futures
import csv
from datetime import date, datetime, timedelta, timezone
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

from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.base import Base
from app.db.models.coach import Coach
from app.db.models.coach_class import CoachClass
from app.db.models.seat import Seat
from app.db.models.station import Station
from app.db.models.train import Train, TrainRoute
from app.db.models.train_run import RunSeat, TrainRun, TrainRunStop
from benchmarks.scenarios.definitions import SCENARIOS, ScenarioSpec, build_workload
from benchmarks.strategies import AttemptOutcome, StrategyName, execute_segment_claim

STRATEGIES: list[StrategyName] = ["select_for_update", "conditional_update", "serializable"]
TRIALS_PER_CASE = 3


def percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    idx = int(round((pct / 100.0) * (len(sorted_values) - 1)))
    return round(sorted_values[idx], 3)


def seed_benchmark_run(session_factory: sessionmaker, seat_count: int) -> dict:
    """Create a fresh isolated benchmark TrainRun with 6 stops and `seat_count` RunSeats."""
    train_id = uuid.uuid4()
    route_id = uuid.uuid4()
    run_id = uuid.uuid4()
    run_seat_ids: list[uuid.UUID] = []
    coach_ids: list[uuid.UUID] = []

    with session_factory() as s:
        cc = s.execute(select(CoachClass).where(CoachClass.class_code == "2A")).scalar_one_or_none()
        if not cc:
            cc = CoachClass(class_code="2A", class_name="AC 2 Tier", sort_order=2)
            s.add(cc)
            s.flush()
        class_id = cc.class_id

        stations = s.execute(select(Station).limit(6)).scalars().all()
        if len(stations) < 6:
            for k in range(6 - len(stations)):
                st = Station(
                    station_code=f"BM{k}{train_id.hex[:3]}".upper(),
                    station_name=f"Benchmark Stn {k}",
                    city="BenchCity",
                    state="BenchState",
                )
                s.add(st)
                s.flush()
                stations.append(st)

        s.add(
            Train(
                train_id=train_id,
                train_number=f"BM-{train_id.hex[:5].upper()}",
                train_name="Benchmark Route Express",
                train_type="BENCH",
            )
        )
        s.flush()
        s.add(
            TrainRoute(
                route_id=route_id,
                train_id=train_id,
                route_code=f"BM-R-{train_id.hex[:5]}",
                effective_from=date(2026, 1, 1),
            )
        )
        s.flush()
        s.add(TrainRun(train_run_id=run_id, route_id=route_id, service_date=date(2032, 6, 1), status="SCHEDULED"))
        s.flush()

        base_dt = datetime(2032, 6, 1, 6, 0, tzinfo=timezone.utc)
        for seq in range(1, 7):
            s.add(
                TrainRunStop(
                    train_run_id=run_id,
                    station_id=stations[seq - 1].station_id,
                    stop_sequence=seq,
                    arrival_at=base_dt + timedelta(hours=seq * 2) if seq > 1 else None,
                    departure_at=base_dt + timedelta(hours=seq * 2, minutes=10) if seq < 6 else None,
                    distance_from_origin=(seq - 1) * 250,
                )
            )

        coach_specs = [("B1", 48, 8), ("B2", 48, 8), ("B3", 24, 4)]
        cols = ["A", "B", "C", "D", "E", "F"]
        for pos, (c_code, cap, rows) in enumerate(coach_specs, start=1):
            if len(run_seat_ids) >= seat_count:
                break
            cid = uuid.uuid4()
            coach_ids.append(cid)
            s.add(
                Coach(
                    id=cid,
                    trip_id=None,
                    train_id=train_id,
                    class_id=class_id,
                    coach_position=pos,
                    coach_code=c_code,
                    travel_class="2A",
                    capacity=cap,
                    rows=rows,
                    columns_per_row=6,
                    layout_pattern="2-aisle-2-side-2",
                )
            )
            s.flush()
            for r in range(1, rows + 1):
                for col in cols:
                    if len(run_seat_ids) >= seat_count:
                        break
                    sid = uuid.uuid4()
                    rsid = uuid.uuid4()
                    run_seat_ids.append(rsid)
                    s.add(
                        Seat(
                            id=sid,
                            coach_id=cid,
                            seat_number=str((r - 1) * 6 + cols.index(col) + 1),
                            row_number=r,
                            column_code=col,
                            berth_classification="SIDE_LOWER" if col == "E" else "WINDOW" if col in ("A", "D") else "AISLE",
                            berth_type="LOWER" if col in ("A", "C") else "UPPER",
                            position="WINDOW" if col in ("A", "D") else "AISLE",
                        )
                    )
                    s.flush()
                    s.add(RunSeat(run_seat_id=rsid, train_run_id=run_id, seat_id=sid, is_enabled=True))
        s.commit()

    return {
        "train_id": train_id,
        "route_id": route_id,
        "run_id": run_id,
        "class_id": class_id,
        "coach_ids": coach_ids,
        "run_seat_ids": run_seat_ids,
    }


def verify_and_cleanup_run(session_factory: sessionmaker, meta: dict) -> tuple[int, int]:
    """Verify PostgreSQL segment-overlap & status invariants and clean up benchmark rows."""
    run_id = meta["run_id"]
    with session_factory() as s:
        overlapping_allocs = s.execute(
            text(
                """
                SELECT COUNT(*)
                FROM seat_allocations a
                JOIN seat_allocations b
                  ON a.run_seat_id = b.run_seat_id
                 AND a.allocation_id < b.allocation_id
                 AND a.status IN ('HELD', 'CONFIRMED')
                 AND b.status IN ('HELD', 'CONFIRMED')
                 AND a.from_stop_sequence < b.to_stop_sequence
                 AND b.from_stop_sequence < a.to_stop_sequence
                WHERE a.train_run_id = :r
                """
            ),
            {"r": run_id},
        ).scalar_one()

        inconsistencies = s.execute(
            text(
                """
                SELECT COUNT(*)
                FROM seat_allocations sa
                JOIN bookings b ON b.booking_id = sa.booking_id
                WHERE b.train_run_id = :r
                  AND (
                    sa.status <> b.booking_status
                    OR sa.from_stop_sequence <> b.from_stop_sequence
                    OR sa.to_stop_sequence <> b.to_stop_sequence
                  )
                """
            ),
            {"r": run_id},
        ).scalar_one()

        s.execute(
            text("DELETE FROM outbox_events WHERE aggregate_id IN (SELECT pnr FROM bookings WHERE train_run_id = :r)"),
            {"r": run_id},
        )
        s.execute(
            text("DELETE FROM idempotency_records WHERE booking_id IN (SELECT booking_id FROM bookings WHERE train_run_id = :r)"),
            {"r": run_id},
        )
        s.execute(text("DELETE FROM seat_allocations WHERE train_run_id = :r"), {"r": run_id})
        s.execute(text("DELETE FROM bookings WHERE train_run_id = :r"), {"r": run_id})
        s.execute(text("DELETE FROM run_seats WHERE train_run_id = :r"), {"r": run_id})
        s.execute(text("DELETE FROM train_run_stops WHERE train_run_id = :r"), {"r": run_id})
        s.execute(text("DELETE FROM train_runs WHERE train_run_id = :r"), {"r": run_id})
        s.execute(text("DELETE FROM seats WHERE coach_id IN (SELECT id FROM coaches WHERE train_id = :t)"), {"t": meta["train_id"]})
        s.execute(text("DELETE FROM coaches WHERE train_id = :t"), {"t": meta["train_id"]})
        s.execute(text("DELETE FROM train_routes WHERE route_id = :rt"), {"rt": meta["route_id"]})
        s.execute(text("DELETE FROM trains WHERE train_id = :t"), {"t": meta["train_id"]})
        s.commit()

    return int(overlapping_allocs), int(inconsistencies)


def run_single_trial(
    strategy: StrategyName,
    spec: ScenarioSpec,
    trial_num: int,
    rc_factory: sessionmaker,
    ser_factory: sessionmaker,
) -> dict:
    meta = seed_benchmark_run(rc_factory, spec.seat_pool_size)
    workload = build_workload(spec, seed=100 + trial_num)
    barrier = threading.Barrier(min(spec.concurrency, len(workload)))

    def _worker(req_spec):
        if req_spec.request_index < spec.concurrency:
            try:
                barrier.wait(timeout=10)
            except threading.BrokenBarrierError:
                pass
        return execute_segment_claim(
            strategy=strategy,
            rc_session_factory=rc_factory,
            serializable_session_factory=ser_factory,
            train_run_id=meta["run_id"],
            run_seat_id=meta["run_seat_ids"][req_spec.seat_index],
            class_id=meta["class_id"],
            from_seq=req_spec.from_seq,
            to_seq=req_spec.to_seq,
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

    dup_active, inconsistencies = verify_and_cleanup_run(rc_factory, meta)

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
    with rc_engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
    Base.metadata.create_all(bind=rc_engine)

    rc_factory = sessionmaker(autocommit=False, autoflush=False, bind=rc_engine, expire_on_commit=False)
    ser_factory = sessionmaker(autocommit=False, autoflush=False, bind=ser_engine, expire_on_commit=False)

    with rc_factory() as s:
        pg_version = s.execute(text("SELECT version()")).scalar_one()

    print("Warming up PostgreSQL connection pools and segment-allocation strategies...")
    warmup_spec = ScenarioSpec("warmup", "Warmup", 20, 10, 5, 5, ((1, 3), (3, 6)))
    for strat in STRATEGIES:
        run_single_trial(strat, warmup_spec, 0, rc_factory, ser_factory)

    raw_rows: list[dict] = []
    for spec in SCENARIOS:
        for strat in STRATEGIES:
            for trial in range(1, TRIALS_PER_CASE + 1):
                print(f"Running strategy={strat} scenario={spec.name} trial={trial}/{TRIALS_PER_CASE}...")
                row = run_single_trial(strat, spec, trial, rc_factory, ser_factory)
                assert row["duplicate_active_reservations"] == 0, f"Overlap violation: {row}"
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

    summary_json_path = os.path.join(results_dir, "summary.json")
    with open(summary_json_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "environment": {
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "postgresql_version": pg_version.split(",")[0],
                    "database_target": "seatlock_test",
                    "python_version": platform.python_version(),
                    "os": f"{platform.system()} {platform.release()}",
                    "cpu_count": os.cpu_count() or 1,
                    "pool_size": 30,
                    "max_overflow": 35,
                    "dataset_seats_per_trial": 120,
                    "trials_per_case": TRIALS_PER_CASE,
                    "max_serializable_retries": 5,
                    "workload_model": "segment_level_half_open_intervals",
                    "strategies": STRATEGIES,
                },
                "summary": summary_rows,
            },
            f,
            indent=2,
        )

    print(f"Benchmark complete! Wrote {len(raw_rows)} trials to {raw_csv_path} and {summary_json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
