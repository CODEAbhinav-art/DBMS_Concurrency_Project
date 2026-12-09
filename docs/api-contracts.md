# SeatLock API Contract Specification

All backend endpoints are scoped under the `/api/v1` namespace. This document specifies the contract governing all interactions between the SeatLock frontend client and the backend PostgreSQL reservation service.

---

## 1. Global Conventions

- **Base URL:** `/api/v1`
- **Content-Type:** `application/json`
- **Date & Time Format:** ISO 8601 UTC (`YYYY-MM-DDTHH:mm:ssZ`) or standard journey date (`YYYY-MM-DD`) and 24h clock (`HH:mm`).
- **Currency:** ISO 4217 code (`INR` default).

### Status Separation Principle

SeatLock enforces a strict separation between physical inventory availability and customer reservation lifecycles:

- **`SeatInventoryStatus`** (Physical berth state in inventory):
  - `AVAILABLE`: Seat is free and can be held or booked.
  - `HELD`: Seat is temporarily locked by an active, unexpired hold session.
  - `BOOKED`: Seat has been committed to a confirmed reservation.
  - `DISABLED`: Seat is taken out of service (maintenance / emergency crew reserve).

- **`ReservationStatus`** (Customer booking lifecycle):
  - `HELD`: Temporary 10-minute hold active pending customer confirmation.
  - `CONFIRMED`: Hold successfully converted into a confirmed booking.
  - `EXPIRED`: Hold timer lapsed before confirmation; seat released back to inventory.
  - `CANCELLED`: Explicitly aborted by user or system before confirmation.

### Unified Pricing Engine Specification

All pricing calculations follow a single deterministic formula:

$$\text{Total Fare} = \text{Journey Base Fare} + \text{Berth Preference Modifier} + \text{Reservation Fee (₹50)} + \text{Service Fee (₹100)}$$

- **Standard Aisle / Upper Berth (`AISLE`, `SIDE_UPPER`):** Modifier = ₹0. Total = Base + ₹150.
- **Premium Window / Lower Berth (`WINDOW`, `SIDE_LOWER`):** Modifier = ₹50. Total = Base + ₹200.

---

## 2. Standard Error Response Schema

All error responses from `/api/v1` endpoints return a consistent JSON structure:

```json
{
  "code": "CONCURRENCY_CONFLICT",
  "message": "Seat B2-1E was just acquired by another concurrent session.",
  "details": {
    "tripId": "TRP-12951-20261110",
    "seatId": "SEAT-B2-1E",
    "conflictType": "HELD_BY_ANOTHER_CLIENT",
    "retryable": false
  }
}
```

### Standard Error Codes

| HTTP Status | Error Code | Description |
|---|---|---|
| `400 Bad Request` | `VALIDATION_ERROR` | Malformed request parameters or invalid payload. |
| `404 Not Found` | `TRIP_NOT_FOUND` | Specified trip ID does not exist. |
| `404 Not Found` | `RESERVATION_NOT_FOUND` | Reservation reference was not found. |
| `409 Conflict` | `CONCURRENCY_CONFLICT` | Target seat row was updated or locked by another concurrent transaction. |
| `409 Conflict` | `SEAT_UNAVAILABLE` | Seat is already `BOOKED`, `HELD`, or `DISABLED`. |
| `410 Gone` | `HOLD_EXPIRED` | The 10-minute hold window lapsed; seat has been released. |
| `500 Server Error` | `INTERNAL_SERVER_ERROR` | Unhandled backend exception or database connection failure. |

---

## 3. Endpoints

### 3.1. Search Trips

- **Method:** `GET`
- **Path:** `/api/v1/trips`
- **Query Parameters:**
  - `origin` *(optional, string)*: Exact station code (`NDLS`, `NZM`) or city filter (`ALL_DEL`).
  - `destination` *(optional, string)*: Exact station code (`MMCT`, `CSMT`) or city filter (`ALL_BOM`).
  - `date` *(optional, string, YYYY-MM-DD)*: Scheduled journey departure date.
  - `travelClass` *(optional, string)*: Filter by class (`1A`, `2A`, `3A`, `SL`, `CC`, `EC`).

#### Success Response (`200 OK`):

```json
[
  {
    "id": "TRP-12951-20261110",
    "tripNumber": "12951",
    "name": "Mumbai Rajdhani Express",
    "origin": {
      "code": "NDLS",
      "name": "New Delhi Railway Station",
      "city": "New Delhi"
    },
    "destination": {
      "code": "MMCT",
      "name": "Mumbai Central",
      "city": "Mumbai"
    },
    "departureTime": "16:55",
    "arrivalTime": "08:35",
    "departureDate": "2026-11-10",
    "arrivalDate": "2026-11-11",
    "durationMinutes": 940,
    "travelClass": "2A",
    "coachCount": 3,
    "totalSeats": 120,
    "availableSeats": 50,
    "baseFare": 1100,
    "currency": "INR"
  }
]
```

---

### 3.2. Get Trip Details

- **Method:** `GET`
- **Path:** `/api/v1/trips/{id}`
- **URL Parameters:**
  - `id` *(string, required)*: Unique trip identifier.

#### Success Response (`200 OK`):

Returns a single `Trip` object.

---

### 3.3. Get Coach Manifest

- **Method:** `GET`
- **Path:** `/api/v1/trips/{id}/coaches`
- **URL Parameters:**
  - `id` *(string, required)*: Trip identifier.

#### Success Response (`200 OK`):

```json
[
  {
    "id": "COACH-B1",
    "tripId": "TRP-12951-20261110",
    "code": "B1",
    "coachClass": "2A",
    "totalSeats": 48,
    "availableSeats": 25,
    "rows": 8,
    "columnsPerRow": 6,
    "layoutPattern": "2-aisle-2-side-2"
  },
  {
    "id": "COACH-B2",
    "tripId": "TRP-12951-20261110",
    "code": "B2",
    "coachClass": "2A",
    "totalSeats": 48,
    "availableSeats": 25,
    "rows": 8,
    "columnsPerRow": 6,
    "layoutPattern": "2-aisle-2-side-2"
  }
]
```

---

### 3.4. Get Seat Layout and Inventory Status

- **Method:** `GET`
- **Path:** `/api/v1/trips/{id}/seats`
- **Query Parameters:**
  - `coachId` *(string, required)*: Identifier of the coach to inspect.

#### Success Response (`200 OK`):

```json
[
  {
    "id": "SEAT-B2-1E",
    "tripId": "TRP-12951-20261110",
    "coachId": "COACH-B2",
    "coachCode": "B2",
    "seatNumber": "1E",
    "rowNumber": 1,
    "columnLetter": "E",
    "position": "SIDE_LOWER",
    "inventoryStatus": "AVAILABLE",
    "priceModifier": 50,
    "heldExpiresAt": null
  },
  {
    "id": "SEAT-B2-1F",
    "tripId": "TRP-12951-20261110",
    "coachId": "COACH-B2",
    "coachCode": "B2",
    "seatNumber": "1F",
    "rowNumber": 1,
    "columnLetter": "F",
    "position": "SIDE_UPPER",
    "inventoryStatus": "DISABLED",
    "priceModifier": 0,
    "heldExpiresAt": null
  }
]
```

---

### 3.5. Create Temporary Seat Hold

Acquires a concurrency-safe temporary hold on a specific seat for 10 minutes (600 seconds).

- **Method:** `POST`
- **Path:** `/api/v1/reservations`
- **Request Body:**

```json
{
  "tripId": "TRP-12951-20261110",
  "seatId": "SEAT-B2-1E",
  "seatNumber": "1E",
  "coachCode": "B2",
  "position": "SIDE_LOWER",
  "priceModifier": 50,
  "passenger": {
    "fullName": "Arjun Mehta",
    "email": "arjun@example.com",
    "phoneNumber": "+91-9876543210"
  }
}
```

#### Success Response (`201 Created`):

```json
{
  "reservationId": "SL-2026-84729103",
  "tripId": "TRP-12951-20261110",
  "seatId": "SEAT-B2-1E",
  "seatNumber": "1E",
  "coachCode": "B2",
  "seatPosition": "SIDE_LOWER",
  "passenger": {
    "fullName": "Arjun Mehta",
    "email": "arjun@example.com",
    "phoneNumber": "+91-9876543210"
  },
  "status": "HELD",
  "holdExpiresAt": "2026-11-09T23:20:00Z",
  "totalFare": 1300,
  "currency": "INR"
}
```

#### Conflict Response (`409 Conflict`):

Triggered when another client locks the seat between UI refresh and the hold request:

```json
{
  "code": "CONCURRENCY_CONFLICT",
  "message": "Seat B2-1E is currently held by another session.",
  "details": {
    "seatId": "SEAT-B2-1E",
    "currentStatus": "HELD",
    "heldUntil": "2026-11-09T23:25:12Z"
  }
}
```

---

### 3.6. Get Reservation Details

- **Method:** `GET`
- **Path:** `/api/v1/reservations/{id}`
- **URL Parameters:**
  - `id` *(string, required)*: Reservation reference ID (e.g. `SL-2026-84729103`).

#### Success Response (`200 OK`):

```json
{
  "id": "SL-2026-84729103",
  "reservationId": "SL-2026-84729103",
  "trip": {
    "id": "TRP-12951-20261110",
    "tripNumber": "12951",
    "name": "Mumbai Rajdhani Express",
    "origin": { "code": "NDLS", "name": "New Delhi Railway Station", "city": "New Delhi" },
    "destination": { "code": "MMCT", "name": "Mumbai Central", "city": "Mumbai" },
    "departureTime": "16:55",
    "arrivalTime": "08:35",
    "departureDate": "2026-11-10",
    "arrivalDate": "2026-11-11",
    "travelClass": "2A",
    "baseFare": 1100,
    "currency": "INR"
  },
  "coachCode": "B2",
  "seatNumber": "1E",
  "seatPosition": "SIDE_LOWER",
  "passenger": {
    "fullName": "Arjun Mehta",
    "email": "arjun@example.com"
  },
  "status": "HELD",
  "createdAt": "2026-11-09T23:10:00Z",
  "heldExpiresAt": "2026-11-09T23:20:00Z",
  "confirmedAt": null,
  "fareBreakdown": {
    "baseFare": 1100,
    "berthModifier": 50,
    "reservationFee": 50,
    "serviceFee": 100,
    "total": 1300
  }
}
```

---

### 3.7. Confirm Reservation

Commits an active hold into a confirmed booking. Must be executed prior to `heldExpiresAt`.

- **Method:** `POST`
- **Path:** `/api/v1/reservations/{id}/confirm`
- **URL Parameters:**
  - `id` *(string, required)*: Reservation reference ID.
- **Request Body:**

```json
{
  "reservationId": "SL-2026-84729103",
  "paymentReference": "SIM-PAY-9832104"
}
```

#### Success Response (`200 OK`):

```json
{
  "id": "SL-2026-84729103",
  "reservationId": "SL-2026-84729103",
  "status": "CONFIRMED",
  "confirmedAt": "2026-11-09T23:12:15Z",
  "heldExpiresAt": null,
  "seatNumber": "1E",
  "seatPosition": "SIDE_LOWER",
  "coachCode": "B2",
  "fareBreakdown": {
    "baseFare": 1100,
    "berthModifier": 50,
    "reservationFee": 50,
    "serviceFee": 100,
    "total": 1300
  }
}
```

#### Expired Hold Error Response (`410 Gone`):

```json
{
  "code": "HOLD_EXPIRED",
  "message": "The hold for reservation SL-2026-84729103 expired at 2026-11-09T23:20:00Z. Seat was released.",
  "details": {
    "reservationId": "SL-2026-84729103",
    "expiredAt": "2026-11-09T23:20:00Z"
  }
}
```

---

### 3.8. Cancel / Release Hold

Explicitly releases a seat hold prior to timer expiration.

- **Method:** `DELETE`
- **Path:** `/api/v1/reservations/{id}`
- **URL Parameters:**
  - `id` *(string, required)*: Reservation reference ID.

#### Success Response (`200 OK`):

```json
{
  "success": true,
  "message": "Reservation hold released successfully. Seat returned to AVAILABLE inventory."
}
```

---

## 4. Authentication, Route-Based Railway & Admin Extensions

All booking mutations, booking lookups (`GET /bookings*`), and Admin APIs require an `Authorization: Bearer <accessToken>` header. Admin endpoints enforce `user.role == 'ADMIN'` via `require_admin` (`403 ADMIN_ROLE_REQUIRED`).

### 4.1 Authentication Endpoints
- `POST /api/v1/auth/register` — Creates a `CUSTOMER` user (`scrypt` password hash) and active session token (`201 Created`).
- `POST /api/v1/auth/login` — Verifies credentials and issues a 24-hour DB-backed bearer session token (`200 OK`).
- `GET /api/v1/auth/me` — Returns current authenticated `UserProfileResponse` (`CUSTOMER | OPERATOR | ADMIN`).
- `POST /api/v1/auth/logout` — Revokes the active session token (`revoked_at = NOW()`).

### 4.2 Route-Based Search & PNR Booking Endpoints
- `GET /api/v1/stations` & `GET /api/v1/classes` — Active station master directory and coach classes (`1A`, `2A`, `3A`, `SL`, `CC`, `2S`).
- `GET /api/v1/trains/search?from=&to=&date=&travelClass=` — Dynamic origin-destination search over `train_run_stops`.
- `GET /api/v1/train-runs/{train_run_id}/route` — Complete ordered station timetable for a train run.
- `GET /api/v1/train-runs/{train_run_id}/availability?from=&to=&travelClass=&passengers=` — Segment-level coach/seat availability (`[from_stop_sequence, to_stop_sequence)`) and backend fare breakdown.
- `POST /api/v1/bookings` (supports `Idempotency-Key`) — Places a 10-minute atomic PNR hold with `1..6` passengers.
- `POST /api/v1/bookings/{pnr}/confirm` — Simulated payment confirmation (`SUCCESS | FAILURE`; `402` preserves hold, `410` rejects expired holds).
- `GET /api/v1/bookings`, `GET /api/v1/bookings/{pnr}`, `POST /api/v1/bookings/{pnr}/cancel` — PNR retrieval and whole-PNR cancellation releasing segment allocations.

### 4.3 Admin Panel Endpoints (`ADMIN` Role Required)
- `GET /api/v1/admin/dashboard` — Live counts for stations, trains, active routes, scheduled runs, coaches, seats, bookings, plus recent bookings.
- `GET/POST/PUT/PATCH /api/v1/admin/stations*` — Manage railway stations and safe deactivation.
- `GET/POST/PUT/PATCH /api/v1/admin/trains*` & `PUT /api/v1/admin/trains/{train_id}/service-days` — Manage trains and operating weekdays (`0..6`).
- `GET/POST /api/v1/admin/routes` & `PUT /api/v1/admin/routes/{route_id}/stops` — Manage ordered route stops with contiguous stop sequences & increasing distances.
- `GET /api/v1/admin/schedules`, `POST /api/v1/admin/schedules/generate`, `POST /api/v1/admin/schedules/{train_run_id}/cancel` — Generate or cancel dated `train_runs` with copied `train_run_stops` & `run_seats`.
- `GET/POST/PUT /api/v1/admin/coaches*`, `GET/POST/PUT /api/v1/admin/coaches/{coach_id}/seats*` — Manage coaches & physical seats.
- `GET /api/v1/admin/schedules/{train_run_id}/run-seats` & `PATCH /api/v1/admin/run-seats/{run_seat_id}/status` — Enable/disable physical run seats on a dated run for maintenance.
- `GET /api/v1/admin/fares` & `PUT /api/v1/admin/fares/{fare_rule_id}` — Update class fare rules (preserving snapshots on historical bookings).
- `GET /api/v1/admin/bookings*` & `POST /api/v1/admin/bookings/{pnr}/cancel` — Search/filter global PNRs and cancel active bookings.
