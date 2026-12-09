# SeatLock Comparative Concurrency Benchmark Report

## 1. Environment & Methodology

- **Generated At:** `2026-12-08T16:00:58.349680+00:00`
- **Operating System:** `Windows 11`
- **Python Runtime:** `3.13.5`
- **Database:** `PostgreSQL 17.4 on x86_64-windows` (target: `seatlock_test`)
- **CPU Cores:** `8`
- **SQLAlchemy Pool:** `pool_size=30`, `max_overflow=35`
- **Dataset per Trial:** `120` seats across 3 coaches (`B1`, `B2`, `B3`)
- **Methodology:** Warmup pass across all 3 strategies followed by **3 repeated trials** per `(scenario, strategy)` pair using `threading.Barrier` synchronized start and SQL invariant verification after every trial.

## 2. Strategies Evaluated

1. **`select_for_update`**: `READ COMMITTED` + pessimistic `SELECT ... FROM run_seats FOR UPDATE` + half-open `[from, to)` overlap check on `seat_allocations`.
2. **`conditional_update`**: `READ COMMITTED` + optimistic overlap check backed directly by PostgreSQL's `btree_gist` GiST exclusion constraint (`excl_seat_allocation_no_overlap`).
3. **`serializable`**: `SERIALIZABLE` isolation + up to `5` bounded retries with exponential backoff and jitter on serialization failures (`SQLSTATE 40001`).

## 3. Summary Measurements (Mean Across 3 Trials)

| Scenario | Strategy | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 (ms) | Conflict Rate | Retry Rate | Error Rate | Overlaps | Inv Mismatch |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `low_contention` | `select_for_update` | 45.38 (±5.52) | 372.04 | 812.18 | 951.7 | 0.0% | 0.0% | 0.0% | 0 | 0 |
| `low_contention` | `conditional_update` | 53.95 (±1.71) | 328.06 | 492.49 | 563.46 | 0.0% | 0.0% | 0.0% | 0 | 0 |
| `low_contention` | `serializable` | 14.1 (±0.87) | 1539.97 | 2114.2 | 2274.73 | 45.0% | 86.67% | 0.0% | 0 | 0 |
| `moderate_contention` | `select_for_update` | 111.05 (±8.08) | 151.13 | 280.77 | 307.19 | 93.75% | 0.0% | 0.0% | 0 | 0 |
| `moderate_contention` | `conditional_update` | 108.76 (±4.6) | 135.81 | 328.02 | 401.8 | 93.75% | 0.0% | 0.0% | 0 | 0 |
| `moderate_contention` | `serializable` | 0.86 (±0.42) | 321.14 | 76082.14 | 79372.55 | 93.75% | 49.17% | 0.0% | 0 | 0 |
| `extreme_contention` | `select_for_update` | 35.87 (±8.7) | 1013.64 | 1311.95 | 1340.21 | 96.0% | 0.0% | 0.0% | 0 | 0 |
| `extreme_contention` | `conditional_update` | 54.88 (±3.12) | 732.45 | 861.2 | 876.86 | 96.67% | 0.0% | 0.0% | 0 | 0 |
| `extreme_contention` | `serializable` | 34.62 (±7.29) | 1193.45 | 1412.21 | 1436.26 | 96.67% | 72.0% | 0.0% | 0 | 0 |
| `retry_workload` | `select_for_update` | 113.12 (±23.96) | 112.54 | 158.37 | 165.62 | 0.0% | 0.0% | 0.0% | 0 | 0 |
| `retry_workload` | `conditional_update` | 93.41 (±35.59) | 116.07 | 264.96 | 273.79 | 0.0% | 0.0% | 0.0% | 0 | 0 |
| `retry_workload` | `serializable` | 38.95 (±3.98) | 292.26 | 543.87 | 594.52 | 0.0% | 70.83% | 0.0% | 0 | 0 |

## 4. Visual Comparisons

- Throughput comparison chart: [throughput_comparison.svg](../benchmarks/charts/throughput_comparison.svg)
- Tail latency comparison chart (p95 ms): [latency_p95_comparison.svg](../benchmarks/charts/latency_p95_comparison.svg)
- Contention & retry breakdown chart: [conflict_retry_rates.svg](../benchmarks/charts/conflict_retry_rates.svg)

## 5. Observed Key Findings

- **Low Contention (120 seats):** `conditional_update` achieved the highest mean throughput at **53.95 req/s** (p95 latency **492.49 ms**, 0 duplicate active reservations, 0 inventory inconsistencies).
- **Moderate (5 seats):** `select_for_update` achieved the highest mean throughput at **111.05 req/s** (p95 latency **280.77 ms**, 0 duplicate active reservations, 0 inventory inconsistencies).
- **Extreme Hot-Seat (1 seat):** `conditional_update` achieved the highest mean throughput at **54.88 req/s** (p95 latency **861.2 ms**, 0 duplicate active reservations, 0 inventory inconsistencies).
- **Idempotent Retries:** `select_for_update` achieved the highest mean throughput at **113.12 req/s** (p95 latency **158.37 ms**, 0 duplicate active reservations, 0 inventory inconsistencies).

### Interpretation of Trade-Offs
- **Correctness Gate:** Every single trial across all strategies and contention levels produced **0 overlapping segment allocations** and **0 booking/allocation mismatches**, enforced by row locks and PostgreSQL's GiST exclusion constraint `excl_seat_allocation_no_overlap`.
- **Contention Behaviour:** Under `READ COMMITTED`, `select_for_update` serializes only conflicting `run_seat` rows, while `conditional_update` delegates concurrent overlap enforcement to the GiST exclusion index (`SQLSTATE 23P01`), keeping retry overhead at `0%`. Under `SERIALIZABLE`, concurrent access triggers PostgreSQL `40001` predicate serialization failures and retries as contention rises.
- **Idempotency Replay:** In `retry_workload` (40 requests sharing 10 keys), each strategy created only the expected unique logical PNR bookings without duplicates.
