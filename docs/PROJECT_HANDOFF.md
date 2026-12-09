# SeatLock — Engineering Handoff (Route-Based Railway System)

**Branch:** `feature/route-based-bookings`  
**Database:** PostgreSQL 17.4 (`127.0.0.1:5433`, Alembic head `941cd4f2f500`)  
**Scope:** Route-based Indian Railway (IRCTC-inspired) reservation simulation with segment-level `[from_stop_sequence, to_stop_sequence)` seat allocation, PostgreSQL `btree_gist` exclusion constraints, multi-passenger PNRs, payment simulator, background expiry/outbox workers, authenticated Passenger + Admin RBAC UI.

---

## 1. Architecture Summary

- **Master & Scheduling (`app/db/models/`):**
  - `Station`, `Train`, `TrainRoute`, `RouteStop`, `TrainServiceDay` (`train.py`)
  - `TrainRun`, `TrainRunStop`, `RunSeat` (`train_run.py`)
  - `CoachClass`, `FareRule` (`coach_class.py`)
  - `Coach` (extended additively with `train_id`, `class_id`, `coach_position`), `Seat` (extended with `berth_type`, `position`)
- **Booking & Segment Allocation (`app/db/models/booking.py`):**
  - `Booking` (1 PNR = 1 journey segment `[from_stop_sequence, to_stop_sequence)` + immutable fare snapshot)
  - `BookingPassenger` (`1..6` passengers per PNR, unique `(booking_id, passenger_number)`)
  - `SeatAllocation` (1 passenger-seat-segment allocation guarded by 5 composite FKs and PostgreSQL GiST exclusion constraint `excl_seat_allocation_no_overlap`)
- **Legacy Compatibility:** `trips`, `trip_seats`, and `reservations` are preserved non-destructively.

---

## 2. Backend Services & Endpoints

- `app/services/route_run_service.py`: Materializes `TrainRun`, `TrainRunStop` (IST timestamps with `arrival_day_offset`/`departure_day_offset`), and `RunSeat` rows.
- `app/services/railway_pricing.py`: Computes `Decimal` fares from `fare_rules` (`base_fare + distance_km * fare_per_km + reservation_charge + service_charge`).
- `app/services/railway_search_service.py`: Dynamic O-D search over `train_run_stops` filtered by `DATE(departure_at AT TIME ZONE 'Asia/Kolkata')`, route timetable viewer, and segment-specific availability.
- `app/services/railway_booking_service.py`: Deadlock-free `run_seat_id ASC` `FOR UPDATE` locking, lazy expiry of overdue holds, all-or-nothing multi-passenger seat assignment, PNR lifecycle (`confirm`, `cancel`), and `Idempotency-Key` replay.
- `app/workers/expiry_worker.py`: Expires both route-based `Booking`/`SeatAllocation` holds (`FOR UPDATE SKIP LOCKED`) and legacy holds.
- `app/services/admin_service.py` & `app/api/v1/endpoints/admin.py`: Role-gated (`ADMIN`) dashboard statistics and full railway CRUD for stations, trains, routes/stops, dated schedule generation/cancellation, coaches/seats/run-seat maintenance, fare rules, and global PNR search/cancellation.
- `scripts/verify_invariants.py` & `benchmarks/`: Command-line database invariant verification and comparative concurrency benchmarks (PostgreSQL locking & segment reuse races).

---

## 3. Illustrative Seeded Network & Demonstration Workflow

All schedules and fares are explicitly labeled as illustrative demonstration data (not an official Indian Railways live feed).

- **Trains:** `12951` (Mumbai Rajdhani `NDLS→KOTA→RTM→BRC→ST→MMCT`), `12953` (August Kranti `NZM→MTJ→KOTA→RTM→BRC→ST→BVI→MMCT`), `12904` (Golden Temple Mail Demo `NDLS→MTJ→KOTA→RTM→BRC→ST→MMCT`), `12060` (Jan Shatabdi Demo `NDLS→MTJ→KOTA`), `12302` (Howrah Rajdhani Demo `NDLS→CNB→PRYJ→HWH`).
- **Travel Classes:** `1A`, `2A`, `3A`, `SL`, `CC`, `2S`.
- **Canonical Segment-Sharing Verification:**
  1. Book `B1-25` on Train `12951` from `NDLS` to `RTM` (`[1, 3)`).
  2. Book the same physical seat `B1-25` from `RTM` to `MMCT` (`[3, 6)`) — succeeds.
  3. Attempt to book `B1-25` from `KOTA` to `BRC` (`[2, 4)`) — rejected (`409 SEAT_SEGMENT_CONFLICT` + PostgreSQL `excl_seat_allocation_no_overlap`).

---

## 4. Known Limitations & Out-of-Scope Items

- Illustrative sample timetable & fare rules (not connected to live CRIS/IRCTC feeds).
- No Waitlist (`WL`), RAC, Tatkal, or dynamic reservation quotas (by design).
- Simulated payment authorization (`UPI` / `SIMULATED_CARD`) only; no external payment gateway.
- Whole-PNR cancellation only (no partial-passenger PNR splitting).
