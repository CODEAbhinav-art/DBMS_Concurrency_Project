-- =============================================================================
-- SeatLock — Core SQL Queries & Verification Suite (03_queries.sql)
-- Demonstrates SELECT/WHERE, Multi-Table JOIN, GROUP BY Aggregates, Subqueries,
-- UPDATE, DELETE, plus SeatLock Inventory & Concurrency Invariant Checks.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Query 1 (SELECT with WHERE + SeatLock: Available seats for a trip & coach)
-- Lists all AVAILABLE seats in Coach B2 of Train 12951 with berth surcharges.
-- -----------------------------------------------------------------------------
SELECT
    t.train_number,
    c.coach_code,
    s.seat_number,
    s.berth_classification,
    ts.status AS inventory_status,
    (t.base_fare + ts.fare_surcharge + 150.00) AS total_payable_inr
FROM trip_seats ts
JOIN trips t ON t.id = ts.trip_id
JOIN seats s ON s.id = ts.seat_id
JOIN coaches c ON c.id = s.coach_id
WHERE t.train_number = '12951'
  AND c.coach_code = 'B2'
  AND ts.status = 'AVAILABLE'
ORDER BY s.row_number ASC, s.column_code ASC
LIMIT 12;

-- -----------------------------------------------------------------------------
-- Query 2 (Multi-table JOIN + SeatLock: Confirmed reservations ledger)
-- Joins 5 tables to inspect confirmed passenger bookings and schedules.
-- -----------------------------------------------------------------------------
SELECT
    r.reservation_reference,
    u.full_name AS passenger_name,
    u.email,
    t.train_number,
    t.origin_station_code || ' -> ' || t.destination_station_code AS route,
    c.coach_code,
    s.seat_number,
    s.berth_classification,
    r.status AS reservation_status,
    r.total_amount
FROM reservations r
JOIN users u ON u.id = r.user_id
JOIN trips t ON t.id = r.trip_id
JOIN seats s ON s.id = r.seat_id
JOIN coaches c ON c.id = s.coach_id
WHERE r.status = 'CONFIRMED'
ORDER BY t.train_number, c.coach_code, s.seat_number;

-- -----------------------------------------------------------------------------
-- Query 3 (Aggregate Functions with GROUP BY: Coach occupancy & revenue summary)
-- Summarizes seat inventory breakdown and confirmed revenue per train and coach.
-- -----------------------------------------------------------------------------
SELECT
    t.train_number,
    c.coach_code,
    c.travel_class,
    COUNT(ts.id) AS total_seats,
    COUNT(*) FILTER (WHERE ts.status = 'AVAILABLE') AS available_seats,
    COUNT(*) FILTER (WHERE ts.status = 'HELD') AS held_seats,
    COUNT(*) FILTER (WHERE ts.status = 'BOOKED') AS booked_seats,
    COUNT(*) FILTER (WHERE ts.status = 'DISABLED') AS disabled_seats,
    COALESCE(SUM(r.total_amount) FILTER (WHERE r.status = 'CONFIRMED'), 0.00) AS confirmed_revenue_inr
FROM coaches c
JOIN trips t ON t.id = c.trip_id
JOIN seats s ON s.coach_id = c.id
JOIN trip_seats ts ON ts.trip_id = t.id AND ts.seat_id = s.id
LEFT JOIN reservations r ON r.trip_id = ts.trip_id AND r.seat_id = ts.seat_id AND r.status = 'CONFIRMED'
GROUP BY t.train_number, c.coach_code, c.travel_class
ORDER BY t.train_number, c.coach_code;

-- -----------------------------------------------------------------------------
-- Query 4 (Nested Subquery + SeatLock: Reservation history & above-average fares)
-- Uses a correlated/nested subquery to find users and bookings whose total
-- fare exceeds the platform-wide average confirmed reservation amount.
-- -----------------------------------------------------------------------------
SELECT
    u.full_name,
    u.email,
    r.reservation_reference,
    r.status,
    r.total_amount
FROM reservations r
JOIN users u ON u.id = r.user_id
WHERE r.total_amount >= (
    SELECT AVG(total_amount)
    FROM reservations
    WHERE status = 'CONFIRMED'
)
ORDER BY r.total_amount DESC, r.created_at DESC;

-- -----------------------------------------------------------------------------
-- Query 5 (User Reservation History with Payment Attempts)
-- Retrieves full reservation lifecycle and payment attempts for Arjun Mehta.
-- -----------------------------------------------------------------------------
SELECT
    r.reservation_reference,
    t.train_number,
    c.coach_code || '-' || s.seat_number AS seat_label,
    r.status AS reservation_status,
    r.total_amount,
    COUNT(pa.id) AS payment_attempt_count,
    MAX(pa.status) AS latest_payment_status
FROM reservations r
JOIN users u ON u.id = r.user_id
JOIN trips t ON t.id = r.trip_id
JOIN seats s ON s.id = r.seat_id
JOIN coaches c ON c.id = s.coach_id
LEFT JOIN payment_attempts pa ON pa.reservation_id = r.id
WHERE u.email = 'arjun@example.com'
GROUP BY r.id, r.reservation_reference, t.train_number, c.coach_code, s.seat_number, r.status, r.total_amount
ORDER BY r.created_at DESC;

-- -----------------------------------------------------------------------------
-- Query 6 (SeatLock Invariant A Check: Duplicate active reservations detection)
-- Expected result: 0 rows (guaranteed by partial unique index uq_active_trip_seat).
-- -----------------------------------------------------------------------------
SELECT
    trip_id,
    seat_id,
    COUNT(*) AS active_reservations
FROM reservations
WHERE status IN ('HELD', 'CONFIRMED')
GROUP BY trip_id, seat_id
HAVING COUNT(*) > 1;

-- -----------------------------------------------------------------------------
-- Query 7 (SeatLock Invariant D Check: Inventory consistency verification)
-- Detects any mismatch between reservations.status and trip_seats.status.
-- Expected result: 0 rows.
-- -----------------------------------------------------------------------------
SELECT
    ts.trip_id,
    ts.seat_id,
    ts.status AS inventory_status,
    r.reservation_reference,
    r.status AS reservation_status
FROM trip_seats ts
FULL OUTER JOIN reservations r
  ON ts.trip_id = r.trip_id
 AND ts.seat_id = r.seat_id
 AND r.status IN ('HELD', 'CONFIRMED')
WHERE (r.status = 'HELD' AND (ts.status <> 'HELD' OR ts.held_expires_at IS DISTINCT FROM r.hold_expiration_timestamp))
   OR (r.status = 'CONFIRMED' AND ts.status <> 'BOOKED')
   OR (r.id IS NULL AND ts.status IN ('HELD', 'BOOKED'));

-- -----------------------------------------------------------------------------
-- Query 8 (SeatLock Expiry Queue: Overdue holds requiring worker processing)
-- Identifies HELD reservations past hold_expiration_timestamp.
-- -----------------------------------------------------------------------------
SELECT
    r.reservation_reference,
    t.train_number,
    s.seat_number,
    r.hold_expiration_timestamp,
    NOW() - r.hold_expiration_timestamp AS overdue_by
FROM reservations r
JOIN trips t ON t.id = r.trip_id
JOIN seats s ON s.id = r.seat_id
WHERE r.status = 'HELD'
  AND r.hold_expiration_timestamp <= NOW()
ORDER BY r.hold_expiration_timestamp ASC;

-- -----------------------------------------------------------------------------
-- Query 9 (UPDATE: Atomic expiry release of overdue HELD reservations)
-- Transitions expired holds to EXPIRED and returns seats to AVAILABLE inventory.
-- -----------------------------------------------------------------------------
BEGIN;

WITH expired_rows AS (
    UPDATE reservations
    SET status = 'EXPIRED',
        updated_at = NOW()
    WHERE status = 'HELD'
      AND hold_expiration_timestamp <= NOW()
    RETURNING trip_id, seat_id, reservation_reference
)
UPDATE trip_seats ts
SET status = 'AVAILABLE',
    held_expires_at = NULL,
    version = ts.version + 1,
    updated_at = NOW()
FROM expired_rows er
WHERE ts.trip_id = er.trip_id
  AND ts.seat_id = er.seat_id
  AND ts.status = 'HELD'
RETURNING er.reservation_reference, ts.status AS released_inventory_status;

COMMIT;

-- -----------------------------------------------------------------------------
-- Query 10 (DELETE: Prune published outbox events older than retention or scratch)
-- Demonstrates safe DELETE without breaking RESTRICT foreign keys on reservations.
-- -----------------------------------------------------------------------------
DELETE FROM outbox_events
WHERE processing_status = 'PUBLISHED'
  AND event_type = 'RESERVATION_CONFIRMED'
  AND aggregate_id = 'SL-2026-10000001'
RETURNING id, event_type, aggregate_id, processing_status;
