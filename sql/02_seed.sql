-- =============================================================================
-- SeatLock — Deterministic Sample Data Script (02_seed.sql)
-- Inserts sample users, trains, coaches, seats, trip_seats, reservations,
-- payment_attempts, idempotency_records, and outbox_events.
-- =============================================================================

BEGIN;

-- 1. Seed Sample Users & Operator
INSERT INTO users (id, full_name, email, phone_number, role) VALUES
    ('10000000-0000-0000-0000-000000000001', 'Arjun Mehta',       'arjun@example.com',        '+91 98765 43210', 'CUSTOMER'),
    ('10000000-0000-0000-0000-000000000002', 'Priya Sharma',      'priya.sharma@example.com', '+91 98123 45678', 'CUSTOMER'),
    ('10000000-0000-0000-0000-000000000003', 'Rohan Verma',       'rohan.verma@example.com',  '+91 98987 65432', 'CUSTOMER'),
    ('10000000-0000-0000-0000-000000000004', 'Ananya Iyer',       'ananya.iyer@example.com',  '+91 97654 32109', 'CUSTOMER'),
    ('10000000-0000-0000-0000-000000000005', 'SeatLock Operator', 'operator@seatlock.dev',    '+91 90000 00001', 'OPERATOR')
ON CONFLICT (email) DO NOTHING;

-- 2. Seed Scheduled Trips (IST = UTC+05:30)
INSERT INTO trips (id, train_number, train_name, origin_station_code, destination_station_code,
                   departure_timestamp, arrival_timestamp, travel_date, base_fare, currency) VALUES
    ('20000000-0000-0000-0000-000000000001', '12951', 'Mumbai Rajdhani Express',       'NDLS', 'MMCT',
     '2026-11-10 16:55:00+05:30', '2026-11-11 08:35:00+05:30', '2026-11-10', 1100.00, 'INR'),
    ('20000000-0000-0000-0000-000000000002', '12953', 'August Kranti Rajdhani Express', 'NZM',  'MMCT',
     '2026-11-10 17:15:00+05:30', '2026-11-11 10:05:00+05:30', '2026-11-10', 1050.00, 'INR')
ON CONFLICT (id) DO NOTHING;

-- 3. Seed Coaches (B1, B2, A1 for Train 12951; B1, B2, A1 for Train 12953)
INSERT INTO coaches (id, trip_id, coach_code, travel_class, capacity, rows, columns_per_row, layout_pattern) VALUES
    ('30000000-0000-0000-0000-000000000001', '20000000-0000-0000-0000-000000000001', 'B1', '2A', 48, 8, 6, '2-aisle-2-side-2'),
    ('30000000-0000-0000-0000-000000000002', '20000000-0000-0000-0000-000000000001', 'B2', '2A', 48, 8, 6, '2-aisle-2-side-2'),
    ('30000000-0000-0000-0000-000000000003', '20000000-0000-0000-0000-000000000001', 'A1', '1A', 24, 6, 4, '2-aisle-2'),
    ('30000000-0000-0000-0000-000000000004', '20000000-0000-0000-0000-000000000002', 'B1', '2A', 48, 8, 6, '2-aisle-2-side-2'),
    ('30000000-0000-0000-0000-000000000005', '20000000-0000-0000-0000-000000000002', 'B2', '2A', 48, 8, 6, '2-aisle-2-side-2'),
    ('30000000-0000-0000-0000-000000000006', '20000000-0000-0000-0000-000000000002', 'A1', '1A', 24, 6, 4, '2-aisle-2')
ON CONFLICT (trip_id, coach_code) DO NOTHING;

-- 4. Generate all 240 Seats across the 6 coaches
INSERT INTO seats (coach_id, seat_number, row_number, column_code, berth_classification)
SELECT
    c.id,
    r.row_num || col.col_code,
    r.row_num,
    col.col_code,
    CASE
        WHEN c.travel_class = '1A' AND col.col_code IN ('A', 'D') THEN 'WINDOW'
        WHEN c.travel_class = '1A' THEN 'AISLE'
        WHEN col.col_code IN ('A', 'D') THEN 'WINDOW'
        WHEN col.col_code IN ('B', 'C') THEN 'AISLE'
        WHEN col.col_code = 'E' THEN 'SIDE_LOWER'
        ELSE 'SIDE_UPPER'
    END
FROM coaches c
CROSS JOIN LATERAL generate_series(1, c.rows) AS r(row_num)
CROSS JOIN LATERAL unnest(
    CASE WHEN c.columns_per_row = 6
         THEN ARRAY['A','B','C','D','E','F']
         ELSE ARRAY['A','B','C','D']
    END
) AS col(col_code)
ON CONFLICT (coach_id, seat_number) DO NOTHING;

-- 5. Populate Trip Seats Inventory (default AVAILABLE; specific sample states in B2)
INSERT INTO trip_seats (trip_id, seat_id, status, fare_surcharge, held_expires_at)
SELECT
    c.trip_id,
    s.id,
    CASE
        WHEN c.coach_code = 'B2' AND s.seat_number IN ('3A', '3B', '7D') THEN 'BOOKED'
        WHEN c.coach_code = 'B2' AND s.seat_number = '2E' THEN 'HELD'
        WHEN c.coach_code = 'B2' AND s.seat_number = '4F' THEN 'HELD'
        WHEN c.coach_code = 'B2' AND s.seat_number = '8E' THEN 'DISABLED'
        ELSE 'AVAILABLE'
    END,
    CASE
        WHEN c.travel_class = '1A' AND s.column_code IN ('A', 'D') THEN 100.00
        WHEN c.travel_class = '1A' THEN 50.00
        WHEN s.column_code IN ('A', 'D', 'E') THEN 50.00
        ELSE 0.00
    END,
    CASE
        WHEN c.coach_code = 'B2' AND s.seat_number = '2E' THEN NOW() + INTERVAL '10 minutes'
        WHEN c.coach_code = 'B2' AND s.seat_number = '4F' THEN NOW() - INTERVAL '5 minutes' -- Overdue hold for expiry query demo
        ELSE NULL
    END
FROM seats s
JOIN coaches c ON c.id = s.coach_id
ON CONFLICT (trip_id, seat_id) DO NOTHING;

-- 6. Insert Backing Reservations matching BOOKED, HELD, EXPIRED, and CANCELLED lifecycles
-- 6a. Confirmed reservation on Train 12951 Coach B2 Seat 3A (Arjun Mehta)
INSERT INTO reservations (
    id, reservation_reference, user_id, trip_id, seat_id, status,
    confirmation_timestamp, base_fare, seat_surcharge, reservation_fee, service_charge, total_amount, currency
)
SELECT
    '40000000-0000-0000-0000-000000000001',
    'SL-2026-10000001',
    '10000000-0000-0000-0000-000000000001',
    ts.trip_id,
    ts.seat_id,
    'CONFIRMED',
    NOW() - INTERVAL '1 hour',
    t.base_fare,
    ts.fare_surcharge,
    50.00,
    100.00,
    t.base_fare + ts.fare_surcharge + 150.00,
    'INR'
FROM trip_seats ts
JOIN trips t ON t.id = ts.trip_id
JOIN seats s ON s.id = ts.seat_id
JOIN coaches c ON c.id = s.coach_id
WHERE t.train_number = '12951' AND c.coach_code = 'B2' AND s.seat_number = '3A'
ON CONFLICT (reservation_reference) DO NOTHING;

-- 6b. Confirmed reservations on 3B and 7D across both trains (Priya Sharma)
INSERT INTO reservations (
    reservation_reference, user_id, trip_id, seat_id, status,
    confirmation_timestamp, base_fare, seat_surcharge, reservation_fee, service_charge, total_amount, currency
)
SELECT
    'SL-2026-' || t.train_number || '-' || s.seat_number,
    '10000000-0000-0000-0000-000000000002',
    ts.trip_id,
    ts.seat_id,
    'CONFIRMED',
    NOW() - INTERVAL '30 minutes',
    t.base_fare,
    ts.fare_surcharge,
    50.00,
    100.00,
    t.base_fare + ts.fare_surcharge + 150.00,
    'INR'
FROM trip_seats ts
JOIN trips t ON t.id = ts.trip_id
JOIN seats s ON s.id = ts.seat_id
JOIN coaches c ON c.id = s.coach_id
WHERE c.coach_code = 'B2' AND s.seat_number IN ('3B', '7D')
   OR (t.train_number = '12953' AND c.coach_code = 'B2' AND s.seat_number = '3A')
ON CONFLICT (reservation_reference) DO NOTHING;

-- 6c. Active & Overdue HELD reservations on 2E and 4F (Rohan Verma / Ananya Iyer)
INSERT INTO reservations (
    reservation_reference, user_id, trip_id, seat_id, status,
    hold_expiration_timestamp, base_fare, seat_surcharge, reservation_fee, service_charge, total_amount, currency
)
SELECT
    'SL-HOLD-' || t.train_number || '-' || s.seat_number,
    CASE WHEN s.seat_number = '2E' THEN '10000000-0000-0000-0000-000000000003'::uuid
         ELSE '10000000-0000-0000-0000-000000000004'::uuid END,
    ts.trip_id,
    ts.seat_id,
    'HELD',
    ts.held_expires_at,
    t.base_fare,
    ts.fare_surcharge,
    50.00,
    100.00,
    t.base_fare + ts.fare_surcharge + 150.00,
    'INR'
FROM trip_seats ts
JOIN trips t ON t.id = ts.trip_id
JOIN seats s ON s.id = ts.seat_id
JOIN coaches c ON c.id = s.coach_id
WHERE c.coach_code = 'B2' AND s.seat_number IN ('2E', '4F')
ON CONFLICT (reservation_reference) DO NOTHING;

-- 6d. Historical CANCELLED reservation (audit row on seat 1E of Train 12951 Coach B2)
INSERT INTO reservations (
    id, reservation_reference, user_id, trip_id, seat_id, status,
    hold_expiration_timestamp, cancellation_timestamp, base_fare, seat_surcharge, reservation_fee, service_charge, total_amount, currency
)
SELECT
    '40000000-0000-0000-0000-000000000002',
    'SL-2026-10000002',
    '10000000-0000-0000-0000-000000000001',
    ts.trip_id,
    ts.seat_id,
    'CANCELLED',
    NOW() - INTERVAL '40 minutes',
    NOW() - INTERVAL '35 minutes',
    t.base_fare,
    ts.fare_surcharge,
    50.00,
    100.00,
    t.base_fare + ts.fare_surcharge + 150.00,
    'INR'
FROM trip_seats ts
JOIN trips t ON t.id = ts.trip_id
JOIN seats s ON s.id = ts.seat_id
JOIN coaches c ON c.id = s.coach_id
WHERE t.train_number = '12951' AND c.coach_code = 'B2' AND s.seat_number = '1E'
ON CONFLICT (reservation_reference) DO NOTHING;

-- 7. Seed Payment Attempt & Idempotency & Outbox examples
INSERT INTO payment_attempts (reservation_id, amount, currency, payment_method, status, provider_reference, failure_reason)
VALUES
    ('40000000-0000-0000-0000-000000000001', 1300.00, 'INR', 'SIMULATED_CARD', 'FAILED',    'SIM-PAY-SEEDFAIL01', 'Simulated authorization declined'),
    ('40000000-0000-0000-0000-000000000001', 1300.00, 'INR', 'SIMULATED_UPI',  'SUCCEEDED', 'SIM-PAY-SEEDOK0001', NULL)
ON CONFLICT (provider_reference) DO NOTHING;

INSERT INTO idempotency_records (user_id, idempotency_key, request_hash, processing_status, stored_response, reservation_id)
VALUES
    ('10000000-0000-0000-0000-000000000001', 'seed-key-001', repeat('a', 64), 'SUCCEEDED',
     '{"reservationId": "SL-2026-10000001", "status": "CONFIRMED"}'::jsonb,
     '40000000-0000-0000-0000-000000000001')
ON CONFLICT (user_id, idempotency_key) DO NOTHING;

INSERT INTO outbox_events (event_type, aggregate_id, payload, processing_status, processed_at)
VALUES
    ('RESERVATION_CONFIRMED', 'SL-2026-10000001', '{"reservationId": "SL-2026-10000001", "totalFare": 1300.0}'::jsonb, 'PUBLISHED', NOW());

COMMIT;
