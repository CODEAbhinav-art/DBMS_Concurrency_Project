# SeatLock Database Invariants & Concurrency Integrity Architecture

This document formalizes the database integrity constraints, state transition matrices, and concurrency primitives governing SeatLock.

---

## 1. Core Invariants

### Invariant A: At Most One Active Reservation Per Trip-Seat
At any point in time, a given physical seat on a scheduled trip can belong to at most one customer in an active state (`HELD` or `CONFIRMED`).

**Database Implementation:**
```sql
CREATE UNIQUE INDEX uq_active_trip_seat
ON reservations (trip_id, seat_id)
WHERE status IN ('HELD', 'CONFIRMED');
```

#### Why Application-Level Checks Fail:
In a concurrent distributed environment, two users requesting the same seat simultaneously will both execute:
```sql
SELECT COUNT(*) FROM reservations WHERE trip_id = :t AND seat_id = :s AND status IN ('HELD', 'CONFIRMED');
```
Both queries observe `count = 0`. Both application threads proceed to insert reservations, leading to an **overbooking disaster**.

#### Why Ordinary Unique Constraints Fail:
A standard unique constraint on `(trip_id, seat_id)` would prevent a seat from ever having more than one reservation row in history. But when User A holds a seat and lets it expire or cancels it, the system needs to retain User A's reservation row for financial auditing, refund tracking, and analytics. If the index were unconditionally unique, User B could never reserve the seat after User A cancelled.

#### Why PostgreSQL Partial Unique Index is the Ideal Solution:
PostgreSQL partial unique indexes index **only the rows satisfying the `WHERE` clause**:
- Multiple rows with status `EXPIRED` or `CANCELLED` can freely coexist for the same `(trip_id, seat_id)`.
- At most **one** row with status `HELD` or `CONFIRMED` can ever exist for `(trip_id, seat_id)` simultaneously.
- PostgreSQL locks the corresponding leaf page in the B-Tree during insertion, providing an unbreakable hardware-level serialize guarantee independent of application race conditions.

---

### Invariant B: Valid Inventory States
Every seat inventory record (`trip_seats`) must occupy exactly one valid physical inventory state:
- `AVAILABLE`: Unlocked and bookable.
- `HELD`: Temporarily locked by a customer for up to 10 minutes.
- `BOOKED`: Committed to a confirmed booking.
- `DISABLED`: Taken out of service for operations or crew reserve.

**Constraint:**
```sql
CONSTRAINT ck_trip_seat_status CHECK (status IN ('AVAILABLE', 'HELD', 'BOOKED', 'DISABLED'))
```

---

### Invariant C: Valid Reservation Lifecycle
Every reservation record must transition strictly through valid states:
- `HELD`: Pending payment and confirmation.
- `CONFIRMED`: Finalized and ticketed.
- `EXPIRED`: Automatic timeout release after 10 minutes.
- `CANCELLED`: Explicit cancellation.

**Constraint:**
```sql
CONSTRAINT ck_reservation_status CHECK (status IN ('HELD', 'CONFIRMED', 'EXPIRED', 'CANCELLED'))
```

---

### Invariant D: Inventory and Reservation State Synchrony
The physical inventory state (`trip_seats.status`) and the active customer reservation state (`reservations.status`) must remain strictly synchronized within the **same atomic database transaction**.

#### Allowed State Transitions:

| Current Inventory (`trip_seats`) | Action / Event | Target Inventory (`trip_seats`) | Target Reservation (`reservations`) | Invariant Rule |
| :--- | :--- | :--- | :--- | :--- |
| `AVAILABLE` | Place 10m Hold | `HELD` | `HELD` | `held_expires_at = now() + 10m` |
| `HELD` | Confirm & Pay | `BOOKED` | `CONFIRMED` | `confirmation_timestamp = now()` |
| `HELD` | Hold Timeout (10m) | `AVAILABLE` | `EXPIRED` | Released back to general pool |
| `HELD` | User Aborts | `AVAILABLE` | `CANCELLED` | Released back to general pool |
| `BOOKED` | Customer Cancellation | `AVAILABLE` | `CANCELLED` | `cancellation_timestamp = now()` |
| `AVAILABLE` | Maintenance Mark | `DISABLED` | *(No reservation)* | Blocked from search selection |

### Invariant E: Inventory Referential Integrity (Composite Foreign Key)
Every customer reservation record must correspond to an actual, existing scheduled seat in the physical inventory table (`trip_seats`).

**Constraint:**
```sql
ALTER TABLE reservations
ADD CONSTRAINT fk_reservations_trip_seat_inventory
FOREIGN KEY (trip_id, seat_id)
REFERENCES trip_seats (trip_id, seat_id)
ON DELETE RESTRICT;
```
This guarantees at the database level that no reservation can reference an orphaned seat, a mismatched trip, or an unscheduled berth fixture.

---

## 2. Concurrency Primitives: Transactions, Row Locks & Constraints

In Stage 2 (Reservation Concurrency Engine), SeatLock combines five complementary database primitives:

### 2.1 Database Transactions (ACID Boundary)
- **Scope:** Defines the atomic failure boundary (`BEGIN ... COMMIT / ROLLBACK`).
- **Function:** Ensures that updates to `trip_seats`, insertions into `reservations`, and event emission to `outbox_events` either succeed entirely or roll back cleanly without partial mutations.
- **Limitation:** Standard `READ COMMITTED` transactions do not prevent two concurrent transactions from simultaneously modifying different rows or inserting conflicting records.

### 2.2 Row-Level Locking (`SELECT ... FOR UPDATE`)
- **Scope:** Active during a transaction on existing physical rows.
- **Function:** Serializes concurrent access to a specific seat in `trip_seats`:
  ```sql
  SELECT * FROM trip_seats
  WHERE trip_id = :trip_id AND seat_id = :seat_id AND status = 'AVAILABLE'
  FOR UPDATE;
  ```
  The first transaction acquires an exclusive row lock (`X-Lock`). The second transaction waiting on `FOR UPDATE` blocks until the first transaction commits or aborts. If `SKIP LOCKED` or `NOWAIT` is used, the second transaction fails immediately with a `409 Conflict`.
- **Limitation:** Row locks only work on *existing* rows; they cannot prevent phantom inserts or insert races into new tables.

### 2.3 Unique Constraints & Partial Unique Indexes (Physical Invariant Guard)
- **Scope:** Enforced by PostgreSQL engine at the storage level upon index modification.
- **Function:** Acts as the fail-safe boundary. Even if application-level locking is misconfigured or bypassed, PostgreSQL will abort the offending transaction with a `23505 unique_violation` (`uq_active_trip_seat`).

### 2.4 Deadlock Prevention via Canonical Lock Ordering
Deadlocks occur when two or more transactions request mutual locks in differing orders (e.g., Transaction 1 locks Table A then Table B; Transaction 2 locks Table B then Table A).
SeatLock strictly eliminates deadlocks by establishing a global canonical lock acquisition hierarchy across all endpoints:
1. **First Resource:** `trip_seats` row (`SELECT FOR UPDATE WHERE trip_id = :t AND seat_id = :s`)
2. **Second Resource:** `reservations` row (`SELECT FOR UPDATE WHERE id = :id`)

Because every concurrent operation (hold creation, confirmation, cancellation, lazy expiration) accesses resources in this invariant sequence, cyclic wait dependency graphs cannot form.

### 2.5 Scoped Idempotency & Replay Protection
Network retries from client dropouts are handled deterministically using the `idempotency_records` table:
- Scoped to `(user_id, idempotency_key)`.
- SHA-256 canonical hash of the request body prevents payload alteration under the same key.
- Identical payload returns the originally committed HTTP response without re-executing booking mutations.
- Mismatched payload under the same key immediately raises `422 Unprocessable Content`.

---

## 3. Data Integrity & Type Constraints

1. **UUID Primary Keys:** All tables use native 128-bit UUIDs (`gen_random_uuid()` / `uuid_generate_v4()`), eliminating sequential ID prediction and enumeration attacks.
2. **Numeric Currency Precision:** All financial values (`base_fare`, `seat_surcharge`, `reservation_fee`, `service_charge`, `total_amount`) use `NUMERIC(10, 2)` to eliminate floating-point rounding errors.
3. **Timezone Awareness:** All timestamps (`TIMESTAMPTZ`) store absolute UTC offsets, eliminating ambiguity across multi-regional Indian railway time calculations.
4. **Foreign Key Integrity:**
   - Parent cascades (`coaches` -> `trips`, `seats` -> `coaches`, `trip_seats` -> `trips`) cascade deletion cleanly when a draft schedule is cleared.
   - Financial and audit records (`reservations` -> `users`, `trips`, `seats`) enforce `ON DELETE RESTRICT` to guarantee historical booking and accounting immutability.
