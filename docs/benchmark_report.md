# SeatLock Comparative Concurrency Benchmark Report

## 1. Environment & Methodology

- **Generated At:** `2026-12-08T11:21:26.417260+00:00`
- **Operating System:** `Windows-11-10.0.26200-SP0`
- **Python Runtime:** `3.13.5`
- **Database:** `PostgreSQL 17.4 on x86_64-windows, compiled by msvc-19.42.34436, 64-bit` (target: `seatlock_test`)
- **CPU Cores:** `8`
- **SQLAlchemy Pool:** `pool_size=30`, `max_overflow=35`
- **Dataset per Trial:** `120` seats across 3 coaches (`B1`, `B2`, `B3`)
- **Methodology:** Warmup pass across all 3 strategies followed by **3 repeated trials** per `(scenario, strategy)` pair using `threading.Barrier` synchronized start and SQL invariant verification after every trial.

## 2. Strategies Evaluated

1. **`select_for_update`**: `READ COMMITTED` + pessimistic `SELECT ... FROM trip_seats FOR UPDATE`.
2. **`conditional_update`**: `READ COMMITTED` + single atomic `UPDATE trip_seats SET status = 'HELD', ... WHERE status = 'AVAILABLE' RETURNING id`.
3. **`serializable`**: `SERIALIZABLE` isolation + up to `5` bounded retries with exponential backoff and jitter on serialization failures (`SQLSTATE 40001`).

## 3. Summary Measurements (Mean Across 3 Trials)

| Scenario | Strategy | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 (ms) | Conflict Rate | Retry Rate | Error Rate | Dup Active | Inv Mismatch |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `low_contention` | `select_for_update` | 83.55 (±22.31) | 217.8 | 418.64 | 450.99 | 0.0% | 0.0% | 0.0% | 0 | 0 |
| `low_contention` | `conditional_update` | 97.97 (±10.95) | 191.75 | 240.78 | 263.09 | 0.0% | 0.0% | 0.0% | 0 | 0 |
| `low_contention` | `serializable` | 17.41 (±0.56) | 1207.67 | 1653.25 | 1773.35 | 58.33% | 90.83% | 0.0% | 0 | 0 |
| `moderate_contention` | `select_for_update` | 167.15 (±7.98) | 108.4 | 168.78 | 189.42 | 93.75% | 0.0% | 0.0% | 0 | 0 |
| `moderate_contention` | `conditional_update` | 173.31 (±7.8) | 107.0 | 144.04 | 161.98 | 93.75% | 0.0% | 0.0% | 0 | 0 |
| `moderate_contention` | `serializable` | 74.07 (±7.75) | 141.09 | 822.35 | 873.14 | 93.75% | 29.58% | 0.0% | 0 | 0 |
| `extreme_contention` | `select_for_update` | 46.65 (±5.06) | 584.79 | 891.35 | 948.86 | 98.0% | 0.0% | 0.0% | 0 | 0 |
| `extreme_contention` | `conditional_update` | 50.11 (±8.28) | 568.58 | 867.2 | 905.88 | 98.0% | 0.0% | 0.0% | 0 | 0 |
| `extreme_contention` | `serializable` | 31.24 (±11.16) | 621.99 | 1307.84 | 1383.69 | 98.0% | 4.0% | 0.0% | 0 | 0 |
| `retry_workload` | `select_for_update` | 104.81 (±28.94) | 119.37 | 180.94 | 189.87 | 0.0% | 0.0% | 0.0% | 0 | 0 |
| `retry_workload` | `conditional_update` | 149.67 (±11.74) | 81.94 | 118.75 | 123.5 | 0.0% | 0.0% | 0.0% | 0 | 0 |
| `retry_workload` | `serializable` | 37.48 (±5.4) | 246.35 | 623.14 | 640.44 | 40.83% | 59.17% | 0.0% | 0 | 0 |

## 4. Visual Comparisons

- Throughput comparison chart: [throughput_comparison.svg](../benchmarks/charts/throughput_comparison.svg)
- Tail latency comparison chart (p95 ms): [latency_p95_comparison.svg](../benchmarks/charts/latency_p95_comparison.svg)
- Contention & retry breakdown chart: [conflict_retry_rates.svg](../benchmarks/charts/conflict_retry_rates.svg)

## 5. Observed Key Findings

- **Low Contention (120 seats):** `conditional_update` achieved the highest mean throughput at **97.97 req/s** (p95 latency **240.78 ms**, 0 duplicate active reservations, 0 inventory inconsistencies).
- **Moderate (5 seats):** `conditional_update` achieved the highest mean throughput at **173.31 req/s** (p95 latency **144.04 ms**, 0 duplicate active reservations, 0 inventory inconsistencies).
- **Extreme Hot-Seat (1 seat):** `conditional_update` achieved the highest mean throughput at **50.11 req/s** (p95 latency **867.2 ms**, 0 duplicate active reservations, 0 inventory inconsistencies).
- **Idempotent Retries:** `conditional_update` achieved the highest mean throughput at **149.67 req/s** (p95 latency **118.75 ms**, 0 duplicate active reservations, 0 inventory inconsistencies).

### Interpretation of Trade-Offs
- **Correctness Gate:** Every single trial across all strategies and contention levels produced **0 duplicate active reservations** and **0 inventory inconsistencies** thanks to row locks / atomic updates backed by PostgreSQL partial unique index `uq_active_trip_seat`.
- **Contention Behaviour:** Under `READ COMMITTED`, `select_for_update` and `conditional_update` serialize only conflicting rows without transaction aborts, keeping retry overhead at `0%`. Under `SERIALIZABLE`, concurrent access to shared predicate/row sets triggers PostgreSQL `40001` serialization failures, causing retries and higher tail latencies as contention rises.
- **Idempotency Replay:** In `retry_workload` (40 requests sharing 10 keys), each strategy still created only the expected unique logical reservations (`<= 10`) without duplicate bookings.
