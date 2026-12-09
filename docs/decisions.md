# SeatLock Explicit Engineering Decisions

This document records the authoritative architecture and policy decisions for the route-based railway reservation system.

1. **Segment-Level Occupancy via Half-Open Intervals (`[from_stop_sequence, to_stop_sequence)`):**
   Occupancy is never tracked as a single global `AVAILABLE / BOOKED` boolean on `run_seats`. Instead, active occupancy is stored per passenger leg in `seat_allocations` using half-open intervals `[from, to)` so adjacent segments sharing a boundary station (e.g., `[1, 3)` NDLS→RTM and `[3, 6)` RTM→MMCT) coexist on the same physical seat without conflict.

2. **Dual-Layer Concurrency Protection (`SELECT FOR UPDATE` + `btree_gist` Exclusion):**
   Application transactions acquire `SELECT ... FOR UPDATE` on candidate `run_seats` rows sorted deterministically by `run_seat_id ASC` (eliminating multi-seat deadlocks), while PostgreSQL enforces `excl_seat_allocation_no_overlap EXCLUDE USING gist (run_seat_id WITH =, int4range(from_stop_sequence, to_stop_sequence, '[)') WITH &&) WHERE (status IN ('HELD', 'CONFIRMED'))` directly inside the database storage engine.

3. **All-or-Nothing Multi-Passenger PNR Allocation:**
   A booking with `N` passengers (`1..6`) either atomically locks and allocates `N` non-overlapping seats under one PNR or rolls back cleanly (`409 INSUFFICIENT_SEGMENT_SEATS`) with zero partial seat assignments.

4. **Lazy Expiration Before Overlap Checks:**
   Because PostgreSQL's partial exclusion constraint continues guarding `status = 'HELD'` rows even after `expires_at` passes until transitioned to `EXPIRED`, `create_booking` lazily expires any overlapping overdue holds *inside the locked transaction* prior to overlap evaluation, complemented every 5s by `app.workers.expiry_worker` (`FOR UPDATE SKIP LOCKED`).

5. **Backend-Authoritative Distance & Class Pricing (`fare_rules`):**
   Journey distance is computed strictly on the server from `train_run_stops.distance_from_origin` and priced using `Decimal` arithmetic (`ROUND_HALF_UP`) against `fare_rules`, with an immutable itemized snapshot persisted on `bookings`.

6. **Asia/Kolkata Boarding Date Filtering:**
   Train search evaluates `DATE(from_stop.departure_at AT TIME ZONE 'Asia/Kolkata') = requested_date`, ensuring overnight departures (e.g., Train `12951` leaving `NDLS` on Nov 10 and boarding `RTM` at `01:05 IST` on Nov 11) match the passenger's real boarding calendar date.

7. **Hold Duration, Payment Simulation, and Late Payment Protection:**
   Fixed **10-minute** holds (`clock_timestamp() + 10m`). Failed simulated payments return HTTP `402` and preserve the hold; expired holds hit on confirm record `REJECTED_EXPIRED`, transition to `EXPIRED`, commit, and return HTTP `410` without ever resurrecting an expired hold.

8. **Cancellation Policy:**
   Entire-PNR cancellation (`POST /api/v1/bookings/{pnr}/cancel` or `DELETE /api/v1/bookings/{pnr}`) is supported for both `HELD` and `CONFIRMED` bookings prior to departure, atomically marking all `seat_allocations` as `CANCELLED` (releasing segments immediately) while preserving full PNR, passenger, and payment audit trails.

9. **Additive Migration & Legacy Preservation:**
   Migration `4e21f5e477fd` extends `coaches`, `seats`, `payment_attempts`, and `idempotency_records` additively without dropping legacy `trips`, `trip_seats`, or `reservations`. Migration `941cd4f2f500` extends `ck_user_role` to `'CUSTOMER'`, `'OPERATOR'`, and `'ADMIN'`.

10. **Focused Passenger & Admin Areas:**
    To keep SeatLock focused as a railway reservation simulation, the standalone generic `Operations` and `Concurrency Lab` tabs/endpoints were removed from user-facing navigation. Dated `run_seats` maintenance and full railway entity management live cleanly under the `ADMIN`-gated `/admin/*` endpoints and UI, while concurrency invariants remain enforced internally and verified via automated tests and offline benchmarks.
