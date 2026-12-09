# SeatLock — Booking Transaction Lifecycle, Concurrency & API Reference

## 1. State Machine (`bookings` & `seat_allocations`)

```
   POST /api/v1/bookings
           │ (Atomic FOR UPDATE on sorted run_seats + lazy expiry + overlap check)
           ▼
        [ HELD ]  <─── 10-minute TTL; Simulated Payment FAILURE (HTTP 402) keeps HELD
         │   │   │
         │   │   └─── Cancel / Release (POST /bookings/{pnr}/cancel or DELETE) ──> [ CANCELLED ]
         │   │
         │   └─── Expiry Worker (SKIP LOCKED) or Late Payment (HTTP 410) ───────> [ EXPIRED ]
         │
         └─── Simulated Payment SUCCESS (POST /bookings/{pnr}/confirm) ────────> [ CONFIRMED ]
                                                                                      │
                                                       Cancel prior to departure ─────┴──> [ CANCELLED ]
```

Because `excl_seat_allocation_no_overlap` filters `WHERE (status IN ('HELD', 'CONFIRMED'))`, transitioning allocations to `EXPIRED` or `CANCELLED` **immediately frees `[from_stop_sequence, to_stop_sequence)`** for subsequent bookings while retaining full booking, passenger, and payment audit rows.

---

## 2. 16-Step Atomic Hold Transaction (`create_booking`)

1. Compute SHA-256 `request_hash` of normalized booking payload; acquire transaction advisory lock on `(user_id, Idempotency-Key)` if supplied; replay `stored_response` (`200`) or reject payload mismatch (`422`).
2. Validate `train_run` exists and status is `SCHEDULED` or `ACTIVE`.
3. Validate `fromStationCode != toStationCode`, both exist on `train_run_stops`, and `from_stop_sequence < to_stop_sequence`.
4. Validate passenger count (`1..6`), names, ages (`1..120`), gender, and berth preferences.
5. Compute `distance_km = to_stop.distance_from_origin - from_stop.distance_from_origin` and authoritative fare via `fare_rules`.
6. Resolve candidate `run_seats` in `(train_run_id, class_id)` (manual `preferredRunSeatIds` or all enabled seats in class).
7. **Lock candidate `run_seats` in deterministic `run_seat_id ASC` order (`SELECT ... FOR UPDATE`)** to eliminate lock-order deadlocks.
8. Process any overdue `HELD` allocations (`expires_at <= clock_timestamp()`) on those seats overlapping `[from_seq, to_seq)`, transitioning them to `EXPIRED` + `OutboxEvent`.
9. Evaluate remaining active overlapping allocations (`from_stop_sequence < req_to AND req_from < to_stop_sequence`).
10. Allocate either requested manual seats or optimal berth-preference seats **all-or-nothing** (`409` if insufficient seats or overlap conflict).
11. Insert `bookings` row with unique PNR (`SL...`) and immutable fare snapshot.
12. Insert `booking_passengers` rows (`1..N`).
13. Insert `seat_allocations` rows (`status='HELD'`, backed by GiST exclusion constraint).
14. Persist `idempotency_records` with `booking_id` and JSON response.
15. Persist `outbox_events` (`BOOKING_HELD`).
16. Commit atomically.

---

## 3. Route-Based API Reference

| Method & Path | Auth | Description |
|---|---|---|
| `GET /api/v1/stations` | Public | List active railway stations (`stationCode`, `stationName`, `city`, `state`) |
| `GET /api/v1/classes` | Public | List travel classes (`1A`, `2A`, `3A`, `SL`, `CC`, `2S`) |
| `GET /api/v1/trains/search?from=&to=&date=&travelClass=` | Public | Dynamic route search filtering boarding date in `Asia/Kolkata` with live segment availability & starting fare |
| `GET /api/v1/train-runs/{id}/route?from=&to=` | Public | Ordered intermediate stations, IST arrival/departure timestamps, day numbers, and cumulative km |
| `GET /api/v1/train-runs/{id}/availability?from=&to=&travelClass=&passengers=` | Public | Coach/seat layout with per-segment availability (`AVAILABLE`, `HELD`, `BOOKED`, `DISABLED`), non-overlapping segment tags, and backend fare breakdown |
| `POST /api/v1/bookings` | Bearer | Create PNR hold (`Idempotency-Key` supported, manual or auto-assigned seats) |
| `GET /api/v1/bookings?status=&scope=` | Bearer | List user's PNR bookings (`scope=all` permitted for `OPERATOR` / `ADMIN`) |
| `GET /api/v1/bookings/{pnr}` | Bearer | Fetch PNR details, passengers, allocations, and payment attempts |
| `POST /api/v1/bookings/{pnr}/confirm` | Bearer | Simulate payment (`SUCCESS` / `FAILURE`), recording `payment_attempts` |
| `POST /api/v1/bookings/{pnr}/cancel` | Bearer | Cancel `HELD` or `CONFIRMED` PNR and release all segment allocations |
| `PATCH /api/v1/admin/run-seats/{run_seat_id}/status` | `ADMIN` | Enable/disable a physical `run_seat` on a dated run (rejects `409` if active allocations exist) |
| `GET/POST/PUT /api/v1/admin/*` | `ADMIN` | Admin dashboard & management of stations, trains, routes, schedules, coaches/seats, fares, and PNRs |
