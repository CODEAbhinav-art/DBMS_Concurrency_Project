# SeatLock — System Architecture (Route-Based Railway Reservation Model)

## 1. Architectural Overview

SeatLock is a concurrency-safe, route-based railway reservation platform inspired by Indian Railways (IRCTC), anchored on **PostgreSQL 17.4** as the single source of truth. Rather than storing static origin-destination trip duplicates or maintaining a single global `AVAILABLE / BOOKED` flag per seat, SeatLock models ordered train routes, dated train runs, physical coaches/seats, PNR bookings, and **segment-level seat allocations** over half-open stop intervals `[from_stop_sequence, to_stop_sequence)`.

```
Browser (React 19 + TypeScript + TanStack Query, :5173)
   ├── Passenger Section
   │    ├── Search Trains (JourneySearchForm, TrainResultsCard, Route Stops Viewer)
   │    ├── SegmentSeatGrid (per-segment availability + non-overlapping reuse indicators)
   │    ├── PassengerListEditor (1..6 passengers) + BookingSummaryPanel (10m hold + payment sim)
   │    └── My Bookings (PNR ledger & cancellation)
   └── Admin Section (ADMIN role RBAC)
        └── Dashboard, Stations, Trains, Routes, Schedules, Coaches & Seats (incl. run_seats), Fares, Bookings
         │
         ▼ Vite /api proxy
FastAPI (:8000, /api/v1)
   ├── railway.py -> railway_search_service.py (stations, dynamic search, routes, segment availability)
   ├── bookings.py -> railway_booking_service.py (FOR UPDATE on run_seats, lazy expiry, PNR holds/confirm/cancel)
   ├── railway_pricing.py (server-side distance * fare_per_km Decimal calculation)
   ├── auth.py -> auth_service.py (scrypt password hashes + DB-backed bearer sessions; CUSTOMER/OPERATOR/ADMIN)
   ├── admin.py -> admin_service.py (require_admin CRUD for stations, trains, routes, schedules, coaches, fares, bookings)
   └── expiry_worker.py & outbox_worker.py (FOR UPDATE SKIP LOCKED background daemons)
         │
         ▼
PostgreSQL 17.4 (:5433, btree_gist enabled)
   ├── Master & Schedule: stations, trains, train_routes, route_stops, train_service_days, train_runs, train_run_stops
   ├── Inventory & Pricing: coach_classes, coaches, seats, run_seats, fare_rules
   ├── Booking & Segments: bookings, booking_passengers, seat_allocations (GiST excl_seat_allocation_no_overlap)
   └── Auth & Reliability: users, user_sessions, payment_attempts, idempotency_records, outbox_events
```

## 2. Dynamic Train Search & Journey Combinations

For any `(from_station_code, to_station_code, journey_date)` query:
1. Validate `from_station_code != to_station_code`.
2. Join `train_runs` → `train_routes` → `trains` with two aliases of `train_run_stops` (`stop_from`, `stop_to`) on the **same `train_run_id`**.
3. Enforce directional sequence: `stop_from.stop_sequence < stop_to.stop_sequence`.
4. Filter boarding date strictly using `DATE(stop_from.departure_at AT TIME ZONE 'Asia/Kolkata') = journey_date` so overnight trains boarding after midnight match their local boarding calendar date cleanly.
5. Filter by `train_runs.status IN ('SCHEDULED', 'ACTIVE')` and optional `travelClass`.
6. Compute duration (`stop_to.arrival_at - stop_from.departure_at`), `distance_km` (`stop_to.distance_from_origin - stop_from.distance_from_origin`), backend fare from `fare_rules`, and live segment availability.

## 3. Segment-Level Seat Allocation & Database Protection

A physical seat (`run_seat_id`) can host multiple non-overlapping bookings on the same dated run. Two intervals `[a_from, a_to)` and `[b_from, b_to)` conflict if and only if:

```sql
a_from < b_to AND b_from < a_to
```

This rule is enforced at two independent layers:
1. **Application Transaction (`railway_booking_service.py`):** Candidate `run_seats` rows are locked deterministically via `SELECT ... FROM run_seats ... ORDER BY run_seat_id ASC FOR UPDATE`, overdue `HELD` allocations (`expires_at <= clock_timestamp()`) are lazily transitioned to `EXPIRED`, and active overlapping allocations (`status IN ('HELD', 'CONFIRMED')`) are checked before inserting `bookings`, `booking_passengers`, and `seat_allocations`.
2. **PostgreSQL Storage Engine (`btree_gist` Exclusion Constraint):**
   ```sql
   ALTER TABLE seat_allocations
   ADD CONSTRAINT excl_seat_allocation_no_overlap
   EXCLUDE USING gist (
       run_seat_id WITH =,
       int4range(from_stop_sequence, to_stop_sequence, '[)') WITH &&
   )
   WHERE (status IN ('HELD', 'CONFIRMED'));
   ```
   Five composite foreign keys (`fk_alloc_passenger_booking`, `fk_alloc_booking_segment`, `fk_alloc_run_seat`, `fk_alloc_from_stop`, `fk_alloc_to_stop`) additionally bind every allocation to valid run stops, physical run seats, and parent PNR booking segments.
