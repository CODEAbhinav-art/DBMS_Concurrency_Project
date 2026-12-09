-- =============================================================================
-- SeatLock — Route-Based SQL Queries & Segment Invariant Verification (03_queries.sql)
-- =============================================================================

-- Query 1: Dynamic Train Search (NDLS -> RTM on 2026-11-10 in Asia/Kolkata)
SELECT
    t.train_number,
    t.train_name,
    tr.service_date,
    s_from.station_code AS from_code,
    rs_from.stop_sequence AS from_seq,
    rs_from.departure_at AT TIME ZONE 'Asia/Kolkata' AS departure_ist,
    s_to.station_code AS to_code,
    rs_to.stop_sequence AS to_seq,
    rs_to.arrival_at AT TIME ZONE 'Asia/Kolkata' AS arrival_ist,
    (rs_to.distance_from_origin - rs_from.distance_from_origin) AS distance_km
FROM train_runs tr
JOIN train_routes r ON r.route_id = tr.route_id
JOIN trains t ON t.train_id = r.train_id
JOIN train_run_stops rs_from ON rs_from.train_run_id = tr.train_run_id
JOIN stations s_from ON s_from.station_id = rs_from.station_id
JOIN train_run_stops rs_to ON rs_to.train_run_id = tr.train_run_id
JOIN stations s_to ON s_to.station_id = rs_to.station_id
WHERE s_from.station_code = 'NDLS'
  AND s_to.station_code = 'RTM'
  AND rs_from.stop_sequence < rs_to.stop_sequence
  AND DATE(rs_from.departure_at AT TIME ZONE 'Asia/Kolkata') = DATE '2026-11-10'
  AND tr.status IN ('SCHEDULED', 'ACTIVE')
ORDER BY rs_from.departure_at ASC;

-- Query 2: Segment-Level Seat Availability on 12951 Coach B1 for RTM (3) -> MMCT (6)
-- Demonstrates that seat B1-25 (booked on NDLS->RTM [1,3)) is AVAILABLE for RTM->MMCT [3,6).
SELECT
    c.coach_code,
    s.seat_number,
    s.berth_type,
    CASE
        WHEN NOT rs.is_enabled THEN 'DISABLED'
        WHEN EXISTS (
            SELECT 1 FROM seat_allocations sa
            WHERE sa.run_seat_id = rs.run_seat_id
              AND sa.status IN ('HELD', 'CONFIRMED')
              AND sa.from_stop_sequence < 6
              AND 3 < sa.to_stop_sequence
        ) THEN 'OCCUPIED'
        ELSE 'AVAILABLE'
    END AS segment_availability
FROM run_seats rs
JOIN train_runs tr ON tr.train_run_id = rs.train_run_id
JOIN train_routes r ON r.route_id = tr.route_id
JOIN trains t ON t.train_id = r.train_id
JOIN seats s ON s.id = rs.seat_id
JOIN coaches c ON c.id = s.coach_id
WHERE t.train_number = '12951'
  AND tr.service_date = DATE '2026-11-10'
  AND c.coach_code = 'B1'
  AND s.seat_number IN ('1', '2', '25', '26')
ORDER BY s.row_number, s.column_code;

-- Query 3: Multi-Table PNR Ledger with Passenger Allocations & Segment Bounds
SELECT
    b.pnr,
    u.full_name AS booked_by,
    t.train_number,
    s_from.station_code || ' -> ' || s_to.station_code AS segment,
    '[' || b.from_stop_sequence || ',' || b.to_stop_sequence || ')' AS interval_range,
    bp.passenger_name,
    c.coach_code || '-' || s.seat_number AS allocated_seat,
    sa.status AS allocation_status,
    b.total_amount
FROM bookings b
JOIN users u ON u.id = b.user_id
JOIN train_runs tr ON tr.train_run_id = b.train_run_id
JOIN train_routes r ON r.route_id = tr.route_id
JOIN trains t ON t.train_id = r.train_id
JOIN train_run_stops rs_from ON rs_from.train_run_id = b.train_run_id AND rs_from.stop_sequence = b.from_stop_sequence
JOIN stations s_from ON s_from.station_id = rs_from.station_id
JOIN train_run_stops rs_to ON rs_to.train_run_id = b.train_run_id AND rs_to.stop_sequence = b.to_stop_sequence
JOIN stations s_to ON s_to.station_id = rs_to.station_id
JOIN booking_passengers bp ON bp.booking_id = b.booking_id
JOIN seat_allocations sa ON sa.passenger_id = bp.passenger_id
JOIN run_seats rs ON rs.run_seat_id = sa.run_seat_id
JOIN seats s ON s.id = rs.seat_id
JOIN coaches c ON c.id = s.coach_id
ORDER BY b.created_at ASC, bp.passenger_number ASC;

-- Query 4: Segment Invariant A — Overlapping Active Allocations Check (Expected: 0 rows)
SELECT
    a.run_seat_id,
    a.allocation_id AS alloc_a,
    b.allocation_id AS alloc_b,
    a.from_stop_sequence || '..' || a.to_stop_sequence AS seg_a,
    b.from_stop_sequence || '..' || b.to_stop_sequence AS seg_b
FROM seat_allocations a
JOIN seat_allocations b
  ON a.run_seat_id = b.run_seat_id
 AND a.allocation_id < b.allocation_id
 AND a.status IN ('HELD', 'CONFIRMED')
 AND b.status IN ('HELD', 'CONFIRMED')
 AND a.from_stop_sequence < b.to_stop_sequence
 AND b.from_stop_sequence < a.to_stop_sequence;

-- Query 5: Segment Invariant B — Booking vs SeatAllocation Consistency Check (Expected: 0 rows)
SELECT
    b.pnr,
    b.booking_status,
    sa.status AS allocation_status,
    b.from_stop_sequence AS booking_from,
    sa.from_stop_sequence AS alloc_from
FROM seat_allocations sa
JOIN bookings b ON b.booking_id = sa.booking_id
WHERE sa.status <> b.booking_status
   OR sa.train_run_id <> b.train_run_id
   OR sa.from_stop_sequence <> b.from_stop_sequence
   OR sa.to_stop_sequence <> b.to_stop_sequence;
