# SeatLock Interaction Patterns

Canonical interaction flows, loading states, error handling, and UX patterns for SeatLock. These patterns ensure the product behaves consistently across all four interfaces.

---

## Seat Selection Flow

The seat selection interaction is the most critical flow in SeatLock. It must correctly surface real-time availability, hold timers, and reservation state.

### States

```
Idle
  │
  ├─ User selects a seat ──────────────────────► Selected (local UI only)
  │                                                │
  │                                                ▼
  │                                          "Reserve" CTA enabled
  │                                                │
  │                                          User clicks Reserve
  │                                                │
  │                                          POST /api/reservations/hold
  │                                         ┌──────┴───────┐
  │                                         ▼              ▼
  │                                      Success         Conflict
  │                                         │              │
  │                                    HELD state     Show conflict
  │                                    + timer        toast + reset
  │                                         │         selection
  │                                         ▼
  │                                   Countdown active (10:00)
  │                                         │
  │                              ┌──────────┴──────────┐
  │                              ▼                     ▼
  │                        User confirms          Timer expires
  │                              │                     │
  │                        POST /confirm          PUT /expire
  │                              │                     │
  │                        CONFIRMED            EXPIRED + reset
  │                        state shown          to Available
  └─────────────────────────────────────────────────────────
```

### Selection Rules
- Only one seat selectable at a time in the initial implementation (extend to multi-seat later).
- Clicking a held or confirmed seat shows a tooltip: "This seat is unavailable."
- Clicking an already-selected seat deselects it.
- If hold API call fails (e.g. 409 Conflict): deselect the seat, show a toast with the specific reason, and re-fetch availability.

### Concurrency Consideration
Seat availability is eventually consistent. After a hold attempt fails, re-fetch the full seat grid before showing updated state — do not optimistically update from local state.

---

## Countdown and Expiry Indicators

A hold has a finite lifetime (default: 10 minutes). The countdown is a primary UX element, not a decoration.

### Visual design

```
┌───────────────────────────────┐
│  Your seat is held            │
│  Complete booking within      │
│                               │
│         08:42                 │  ← --text-3xl, --font-mono, --weight-semibold
│                               │
│  [────────────────────  ]     │  ← progress bar, drains left-to-right
│                               │
│  Seat SL-14C  ·  Row 14C     │
│  [Cancel hold]  [Confirm →]  │
└───────────────────────────────┘
```

**Progress bar:**
- Full width = full hold duration.
- Colour transitions: green (`> 60%`) → amber (`30–60%`) → red (`< 30%`).
- Use CSS `transition: width` with `var(--duration-slow)` per tick (1s).

**Urgency states:**
- `< 2 minutes`: progress bar turns red, countdown text turns `--color-status-expired-text`.
- `< 1 minute`: add a pulsing animation on the countdown number only (not the whole card).
- `0:00`: trigger expiry flow immediately — do not wait for a server push.

**Implementation notes:**
- Run countdown client-side from the `holdExpiresAt` timestamp returned by the API.
- Sync with server on visibility change (`visibilitychange` event) — refetch hold status when tab regains focus.
- `aria-live="polite"` on the countdown container. Update the aria value every 60s, not every second.

---

## Booking Confirmation Interface

After a successful `POST /api/reservations/confirm`:

```
┌────────────────────────────────────────────────────┐
│  ✓  Booking confirmed                               │  ← --color-status-confirmed-fg icon
│                                                     │
│  Reservation ID                                     │
│  SL-2024-00847291                                   │  ← --font-mono, --text-xl
│                                                     │
│  ───────────────────────────────────────────────   │
│                                                     │
│  Route          Delhi → Mumbai Express              │
│  Seat           14C  (Window, Coach 2)              │
│  Passenger      Arjun Mehta                         │
│  Date           10 Nov 2026, 06:45                  │
│  Confirmed at   09 Nov 2026, 22:14:33 IST           │  ← --font-mono
│  Payment        ₹ 1,250  (Simulated)               │
│                                                     │
│  ───────────────────────────────────────────────   │
│                                                     │
│  [Download ticket]        [Book another]            │
└────────────────────────────────────────────────────┘
```

**Rules:**
- The reservation ID is the most prominent data element, in `--font-mono`.
- The confirmation screen must not auto-redirect. The user controls navigation.
- If the page is refreshed on this screen, re-fetch the reservation by ID — never reconstruct from memory.
- "Download ticket" is a future feature — render it as disabled with tooltip "Coming soon" until implemented.

---

## Loading States

### Full Page Load

Use a skeleton loader that matches the actual page layout. Never use a centred spinner for a page that will render a data table.

```
Skeleton pattern for table:
┌─────────────────────────────────────────┐
│  ████████████████    ████  ████         │  ← Header row
├─────────────────────────────────────────┤
│  ░░░░░░░░░░░░  ░░░░░░  ░░░░   ░░░░░   │  ← Skeleton rows
│  ░░░░░░░░░░░   ░░░░░░  ░░░░   ░░░░░   │
│  ░░░░░░░░░░░░  ░░░░░░  ░░░░   ░░░░░   │
└─────────────────────────────────────────┘
```

Skeleton colour: `--color-skeleton-base` with shimmer animation using `--color-skeleton-wave`.

```css
@keyframes shimmer {
  0%   { background-position: -400px 0; }
  100% { background-position:  400px 0; }
}
.skeleton-cell {
  background: linear-gradient(
    90deg,
    var(--color-skeleton-base) 25%,
    var(--color-skeleton-wave) 50%,
    var(--color-skeleton-base) 75%
  );
  background-size: 800px 100%;
  animation: shimmer 1.4s ease-in-out infinite;
  border-radius: var(--radius-md);
  height: 14px;
}

@media (prefers-reduced-motion: reduce) {
  .skeleton-cell { animation: none; opacity: 0.6; }
}
```

### Inline / Component Load

Small spinner for button loading states, inline data refresh:

```css
.spinner {
  width: 16px;
  height: 16px;
  border: 2px solid var(--color-border-default);
  border-top-color: var(--color-accent-primary);
  border-radius: var(--radius-full);
  animation: spin 0.7s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) {
  .spinner { animation-duration: 2s; }
}
```

### Seat Grid Load

The seat grid uses a placeholder grid of skeleton cells at the exact seat dimensions (`--seat-size` × `--seat-size`) before availability data loads. This prevents layout shift.

---

## Error States

### Inline Form Error

Appears immediately below the offending input on blur or on submit failure.

```
⚠ Passenger name is required
```

- Icon: 14px warning icon.
- Text: `--text-xs`, `--color-status-expired-text`.
- Never use a toast for a form validation error that can be shown inline.

### API Error — Component Level

When a component's data fetch fails, show an inline error within the component boundary:

```
┌────────────────────────────────┐
│  Could not load reservations   │
│  Check your connection         │
│                                │
│  [Try again]                   │
└────────────────────────────────┘
```

- Never show a full-page error for a component-level failure.
- "Try again" re-runs the same request. No page reload.

### API Error — Critical (Booking Flow)

When the booking flow itself fails (hold, confirm, payment), show a modal with:
- Specific error message (from API response or a mapped user-facing message).
- Clear next step: "Return to seat selection" or "Try again".
- Never show a raw error code or stack trace to the user.

**Error message mapping table:**

| API error code | User-facing message |
|---|---|
| `SEAT_UNAVAILABLE` | "Seat SL-14C is currently held by another session. Please choose another seat." |
| `HOLD_EXPIRED` | "Your hold on seat SL-14C has expired. Please select a seat again." |
| `CONCURRENCY_CONFLICT` | "This seat was just taken. Please choose another seat." |
| `PAYMENT_FAILED` | "Payment simulation failed. Please try again." |
| Generic `500` | "A server error occurred. Please try again in a moment." |

### Toast Error

For non-blocking errors (e.g. a background status refresh failure):

```
⚠ Could not refresh seat availability — retrying
```

Auto-dismiss after 6s. No action required from user.

---

## Empty States

Every list or table must have a designed empty state.

### No results (search/filter applied)

```
┌───────────────────────────────┐
│                               │
│   No reservations found       │
│   Try adjusting your filters  │
│                               │
│   [Clear filters]             │
│                               │
└───────────────────────────────┘
```

### First-run (no data at all)

```
┌───────────────────────────────┐
│                               │
│   No reservations yet         │
│   Reservations will appear    │
│   here once bookings begin.   │
│                               │
└───────────────────────────────┘
```

**Rules:**
- No decorative illustrations. Descriptive text only.
- The CTA (if present) must be the logical next action, not a generic "Get started".
- Empty states must be vertically centred within their container, not at the top.

---

## Concurrency Simulation Patterns

### Pre-simulation state

The simulation form is the full content of the view. No results are visible until a simulation is run.

```
  Target trip ___________  Seat ___________
  Concurrent requests  [────────●────────]  32
  Strategy  [Optimistic Locking ▾]
  
  [Start simulation]
```

### In-progress state

Replace the form with a live progress view:

```
  Running simulation...
  
  Sent      32 / 32  requests
  Success   ░░░░░░░░░░░░░░░░░░░░░░  pending
  Rejected  ░░░░░░░░░░░░░░░░░░░░░░  pending
  
  Elapsed   1.24s
```

Use a progress bar that fills as requests complete. Never show fake numbers.

### Results state

After all requests return:

```
  ─────────────────────────────
  Simulation complete
  32 requests  ·  2.1s total
  ─────────────────────────────
  
  Successful   1    (3.1%)
  Rejected    31   (96.9%)
  
  Latency distribution
  p50   48ms  ████████████████████████
  p90  124ms  ████████████████████████████████
  p99  312ms  ███████████████████████████████████████
  
  [Run again]  [Change settings]
```

**Rules:**
- Latency bars use relative widths — the longest bar fills the container, others scale proportionally.
- Never pre-fill results before the simulation runs.
- If the backend is unavailable: show an error state, not empty results.

---

## Responsive Behaviour

### Breakpoints

```
--bp-sm:  640px   /* Single-column mobile */
--bp-md:  768px   /* Tablet — navigation collapses */
--bp-lg:  1024px  /* Sidebar + content layout */
--bp-xl:  1280px  /* Full dashboard layout */
```

### Mobile priorities

- Seat selection grid: scrollable horizontally with snapping, seat cells shrink to `--seat-size-sm`.
- Tables: priority columns only. Non-essential columns hidden below `--bp-md`.
- Navigation: collapses to bottom tab bar on `< --bp-md`.
- Modals: full-screen sheet on `< --bp-sm`.

---

## Data Visualisation

### Rules

- Use bar charts for counts and comparisons (reservation volumes, seat availability).
- Use line charts for time series (booking rate over time).
- Use horizontal bar charts for latency distributions.
- Never use pie charts for operational data — percentages in text are clearer.
- Chart colours draw from the status palette — available, held, confirmed, expired.
- All charts must have visible axis labels and a legend.
- Never animate charts on scroll. Animate once on mount, respecting `prefers-reduced-motion`.
- Charts must have a text alternative for screen readers (data table or summary sentence).

### Latency distribution (Concurrency Dashboard)

```
p50  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 48ms
p90  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 124ms
p99  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 312ms
```

Rendered as CSS flexbox bars, not an SVG chart library, to minimise dependencies.

---

## Demo Data Policy

Any screen that displays placeholder/demo data **must** include a visible indicator:

```
┌─ Demo data — not connected to backend ──────────────┐
```

This banner:
- Appears at the top of any view rendering non-live data.
- Background: `--color-status-held-bg`.
- Border: `--color-status-held-border`.
- Text: `--color-status-held-text`, `--text-xs`, sentence case.
- Dismissed only when real data is connected — not by user action.

This applies to the visual prototype (Task 7) and any interim screen before backend integration.
