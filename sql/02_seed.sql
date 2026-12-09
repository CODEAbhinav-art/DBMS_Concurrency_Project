-- =============================================================================
-- SeatLock — Deterministic Route-Based Railway Sample Data (02_seed.sql)
-- Illustrative Indian Railway network, coaches, fare rules, dated runs, and
-- canonical segment-sharing demo (Train 12951 seat B1-25 on NDLS->RTM & RTM->MMCT).
-- =============================================================================

BEGIN;

-- 1. Users & Operator
INSERT INTO users (id, full_name, email, phone_number, role) VALUES
    ('10000000-0000-0000-0000-000000000001', 'Arjun Mehta',       'arjun@example.com',        '+91 98765 43210', 'CUSTOMER'),
    ('10000000-0000-0000-0000-000000000002', 'Priya Sharma',      'priya.sharma@example.com', '+91 98123 45678', 'CUSTOMER'),
    ('10000000-0000-0000-0000-000000000003', 'Rohan Verma',       'rohan.verma@example.com',  '+91 98987 65432', 'CUSTOMER'),
    ('10000000-0000-0000-0000-000000000004', 'SeatLock Operator', 'operator@seatlock.dev',    '+91 90000 00001', 'OPERATOR'),
    ('10000000-0000-0000-0000-000000000005', 'SeatLock Admin',    'admin@seatlock.dev',       '+91 90000 00002', 'ADMIN')
ON CONFLICT (email) DO NOTHING;

-- 2. Railway Master Stations
INSERT INTO stations (station_id, station_code, station_name, city, state) VALUES
    ('11000000-0000-0000-0000-000000000001', 'NDLS', 'New Delhi Railway Station', 'New Delhi', 'Delhi'),
    ('11000000-0000-0000-0000-000000000002', 'KOTA', 'Kota Junction',             'Kota',      'Rajasthan'),
    ('11000000-0000-0000-0000-000000000003', 'RTM',  'Ratlam Junction',           'Ratlam',    'Madhya Pradesh'),
    ('11000000-0000-0000-0000-000000000004', 'BRC',  'Vadodara Junction',         'Vadodara',  'Gujarat'),
    ('11000000-0000-0000-0000-000000000005', 'ST',   'Surat',                     'Surat',     'Gujarat'),
    ('11000000-0000-0000-0000-000000000006', 'MMCT', 'Mumbai Central',            'Mumbai',    'Maharashtra')
ON CONFLICT (station_code) DO NOTHING;

-- 3. Coach Classes & Fare Rules
INSERT INTO coach_classes (class_id, class_code, class_name, sort_order) VALUES
    ('12000000-0000-0000-0000-000000000001', '1A', 'First AC',      1),
    ('12000000-0000-0000-0000-000000000002', '2A', 'AC 2 Tier',     2),
    ('12000000-0000-0000-0000-000000000003', '3A', 'AC 3 Tier',     3),
    ('12000000-0000-0000-0000-000000000004', 'SL', 'Sleeper',       4)
ON CONFLICT (class_code) DO NOTHING;

INSERT INTO fare_rules (class_id, base_fare, fare_per_km, reservation_charge, service_charge, effective_from) VALUES
    ('12000000-0000-0000-0000-000000000001', 650.00, 3.1000, 60.00, 120.00, DATE '2026-01-01'),
    ('12000000-0000-0000-0000-000000000002', 320.00, 1.8500, 50.00, 100.00, DATE '2026-01-01'),
    ('12000000-0000-0000-0000-000000000003', 210.00, 1.3000, 40.00,  80.00, DATE '2026-01-01'),
    ('12000000-0000-0000-0000-000000000004',  90.00, 0.5500, 20.00,  30.00, DATE '2026-01-01')
ON CONFLICT (class_id, effective_from) DO NOTHING;

-- 4. Train 12951 + Directional Route + Ordered Stops + Operating Days
INSERT INTO trains (train_id, train_number, train_name, train_type) VALUES
    ('13000000-0000-0000-0000-000000000001', '12951', 'Mumbai Rajdhani Express', 'RAJDHANI')
ON CONFLICT (train_number) DO NOTHING;

INSERT INTO train_service_days (train_id, day_of_week)
SELECT '13000000-0000-0000-0000-000000000001', d
FROM generate_series(0, 6) AS d
ON CONFLICT DO NOTHING;

INSERT INTO train_routes (route_id, train_id, route_code, effective_from) VALUES
    ('14000000-0000-0000-0000-000000000001', '13000000-0000-0000-0000-000000000001', '12951-UP-2026', DATE '2026-01-01')
ON CONFLICT (train_id, route_code) DO NOTHING;

INSERT INTO route_stops (route_id, station_id, stop_sequence, arrival_time, departure_time, arrival_day_offset, departure_day_offset, distance_from_origin) VALUES
    ('14000000-0000-0000-0000-000000000001', '11000000-0000-0000-0000-000000000001', 1, NULL,           TIME '16:55:00', 0, 0,    0),
    ('14000000-0000-0000-0000-000000000001', '11000000-0000-0000-0000-000000000002', 2, TIME '21:30:00', TIME '21:40:00', 0, 0,  465),
    ('14000000-0000-0000-0000-000000000001', '11000000-0000-0000-0000-000000000003', 3, TIME '00:55:00', TIME '01:05:00', 1, 1,  731),
    ('14000000-0000-0000-0000-000000000001', '11000000-0000-0000-0000-000000000004', 4, TIME '04:30:00', TIME '04:40:00', 1, 1,  992),
    ('14000000-0000-0000-0000-000000000001', '11000000-0000-0000-0000-000000000005', 5, TIME '06:10:00', TIME '06:15:00', 1, 1, 1121),
    ('14000000-0000-0000-0000-000000000001', '11000000-0000-0000-0000-000000000006', 6, TIME '08:35:00', NULL,           1, 1, 1384)
ON CONFLICT (route_id, stop_sequence) DO NOTHING;

-- 5. Coaches & Physical Seats for Train 12951 (Coach B1 has 48 seats including B1-25)
INSERT INTO coaches (id, train_id, class_id, coach_position, coach_code, travel_class, capacity, rows, columns_per_row, layout_pattern) VALUES
    ('15000000-0000-0000-0000-000000000001', '13000000-0000-0000-0000-000000000001', '12000000-0000-0000-0000-000000000002', 1, 'B1', '2A', 48, 8, 6, '2-aisle-2-side-2'),
    ('15000000-0000-0000-0000-000000000002', '13000000-0000-0000-0000-000000000001', '12000000-0000-0000-0000-000000000001', 2, 'A1', '1A', 24, 6, 4, '2-aisle-2')
ON CONFLICT DO NOTHING;

INSERT INTO seats (coach_id, seat_number, row_number, column_code, berth_classification, berth_type, position)
SELECT
    c.id,
    (((r.row_num - 1) * c.columns_per_row) + col.col_ord)::TEXT,
    r.row_num,
    col.col_code,
    CASE
        WHEN c.travel_class = '1A' AND col.col_code IN ('A', 'D') THEN 'WINDOW'
        WHEN c.travel_class = '1A' THEN 'AISLE'
        WHEN col.col_code IN ('A', 'D') THEN 'WINDOW'
        WHEN col.col_code IN ('B', 'C') THEN 'AISLE'
        WHEN col.col_code = 'E' THEN 'SIDE_LOWER'
        ELSE 'SIDE_UPPER'
    END,
    CASE
        WHEN col.col_code IN ('A', 'C') THEN 'LOWER'
        WHEN col.col_code IN ('B', 'D') THEN 'UPPER'
        WHEN col.col_code = 'E' THEN 'SIDE_LOWER'
        ELSE 'SIDE_UPPER'
    END,
    CASE
        WHEN col.col_code IN ('A', 'D') THEN 'WINDOW'
        WHEN col.col_code IN ('B', 'C') THEN 'AISLE'
        WHEN col.col_code = 'E' THEN 'SIDE_LOWER'
        ELSE 'SIDE_UPPER'
    END
FROM coaches c
CROSS JOIN LATERAL generate_series(1, c.rows) AS r(row_num)
CROSS JOIN LATERAL unnest(
    CASE WHEN c.columns_per_row = 6 THEN ARRAY['A','B','C','D','E','F'] ELSE ARRAY['A','B','C','D'] END
) WITH ORDINALITY AS col(col_code, col_ord)
WHERE c.train_id = '13000000-0000-0000-0000-000000000001'
ON CONFLICT (coach_id, seat_number) DO NOTHING;

-- 6. Dated Train Run (2026-11-10) + Overnight TrainRunStops + RunSeats
INSERT INTO train_runs (train_run_id, route_id, service_date, status) VALUES
    ('16000000-0000-0000-0000-000000000001', '14000000-0000-0000-0000-000000000001', DATE '2026-11-10', 'SCHEDULED')
ON CONFLICT (route_id, service_date) DO NOTHING;

INSERT INTO train_run_stops (train_run_id, station_id, stop_sequence, arrival_at, departure_at, distance_from_origin)
SELECT
    '16000000-0000-0000-0000-000000000001',
    rs.station_id,
    rs.stop_sequence,
    CASE WHEN rs.arrival_time IS NOT NULL
         THEN ((DATE '2026-11-10' + rs.arrival_day_offset) + rs.arrival_time) AT TIME ZONE 'Asia/Kolkata'
         ELSE NULL END,
    CASE WHEN rs.departure_time IS NOT NULL
         THEN ((DATE '2026-11-10' + rs.departure_day_offset) + rs.departure_time) AT TIME ZONE 'Asia/Kolkata'
         ELSE NULL END,
    rs.distance_from_origin
FROM route_stops rs
WHERE rs.route_id = '14000000-0000-0000-0000-000000000001'
ON CONFLICT (train_run_id, stop_sequence) DO NOTHING;

INSERT INTO run_seats (train_run_id, seat_id, is_enabled)
SELECT '16000000-0000-0000-0000-000000000001', s.id, TRUE
FROM seats s
JOIN coaches c ON c.id = s.coach_id
WHERE c.train_id = '13000000-0000-0000-0000-000000000001'
ON CONFLICT (train_run_id, seat_id) DO NOTHING;

-- 7. Canonical Segment-Reuse Demonstration on Seat B1-25
-- Booking A: Arjun Mehta on NDLS (1) -> RTM (3) [1,3)
-- Booking B: Priya Sharma on RTM (3) -> MMCT (6) [3,6)
INSERT INTO bookings (
    booking_id, pnr, user_id, train_run_id, class_id,
    from_stop_sequence, to_stop_sequence, booking_status, confirmed_at,
    distance_km, base_fare, distance_charge, reservation_charge, service_charge,
    per_passenger_fare, passenger_count, total_amount, currency
) VALUES
    ('17000000-0000-0000-0000-000000000001', 'PNR2026B125A', '10000000-0000-0000-0000-000000000001',
     '16000000-0000-0000-0000-000000000001', '12000000-0000-0000-0000-000000000002',
     1, 3, 'CONFIRMED', NOW(), 731, 320.00, 1352.35, 50.00, 100.00, 1822.35, 1, 1822.35, 'INR'),
    ('17000000-0000-0000-0000-000000000002', 'PNR2026B125B', '10000000-0000-0000-0000-000000000002',
     '16000000-0000-0000-0000-000000000001', '12000000-0000-0000-0000-000000000002',
     3, 6, 'CONFIRMED', NOW(), 653, 320.00, 1208.05, 50.00, 100.00, 1678.05, 1, 1678.05, 'INR')
ON CONFLICT (pnr) DO NOTHING;

INSERT INTO booking_passengers (passenger_id, booking_id, passenger_number, passenger_name, age, gender, berth_preference) VALUES
    ('18000000-0000-0000-0000-000000000001', '17000000-0000-0000-0000-000000000001', 1, 'Arjun Mehta',  28, 'MALE',   'LOWER'),
    ('18000000-0000-0000-0000-000000000002', '17000000-0000-0000-0000-000000000002', 1, 'Priya Sharma', 26, 'FEMALE', 'LOWER')
ON CONFLICT (booking_id, passenger_number) DO NOTHING;

INSERT INTO seat_allocations (booking_id, passenger_id, train_run_id, run_seat_id, from_stop_sequence, to_stop_sequence, status)
SELECT
    '17000000-0000-0000-0000-000000000001',
    '18000000-0000-0000-0000-000000000001',
    '16000000-0000-0000-0000-000000000001',
    rs.run_seat_id,
    1, 3, 'CONFIRMED'
FROM run_seats rs
JOIN seats s ON s.id = rs.seat_id
JOIN coaches c ON c.id = s.coach_id
WHERE rs.train_run_id = '16000000-0000-0000-0000-000000000001'
  AND c.coach_code = 'B1' AND s.seat_number = '25';

INSERT INTO seat_allocations (booking_id, passenger_id, train_run_id, run_seat_id, from_stop_sequence, to_stop_sequence, status)
SELECT
    '17000000-0000-0000-0000-000000000002',
    '18000000-0000-0000-0000-000000000002',
    '16000000-0000-0000-0000-000000000001',
    rs.run_seat_id,
    3, 6, 'CONFIRMED'
FROM run_seats rs
JOIN seats s ON s.id = rs.seat_id
JOIN coaches c ON c.id = s.coach_id
WHERE rs.train_run_id = '16000000-0000-0000-0000-000000000001'
  AND c.coach_code = 'B1' AND s.seat_number = '25';

INSERT INTO payment_attempts (booking_id, amount, currency, payment_method, status, provider_reference) VALUES
    ('17000000-0000-0000-0000-000000000001', 1822.35, 'INR', 'UPI', 'SUCCEEDED', 'PAY-SQL-B125A'),
    ('17000000-0000-0000-0000-000000000002', 1678.05, 'INR', 'UPI', 'SUCCEEDED', 'PAY-SQL-B125B')
ON CONFLICT (provider_reference) DO NOTHING;

INSERT INTO outbox_events (event_type, aggregate_id, payload, processing_status, processed_at) VALUES
    ('BOOKING_CONFIRMED', 'PNR2026B125A', '{"pnr": "PNR2026B125A", "seat": "B1-25", "segment": "[1,3)"}'::jsonb, 'PUBLISHED', NOW()),
    ('BOOKING_CONFIRMED', 'PNR2026B125B', '{"pnr": "PNR2026B125B", "seat": "B1-25", "segment": "[3,6)"}'::jsonb, 'PUBLISHED', NOW());

COMMIT;
