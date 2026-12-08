---
name: seatlock-product-design
description: SeatLock-specific design system and visual identity instructions. Apply this skill whenever building or modifying any SeatLock UI. Governs colour, typography, component conventions, and product voice for a concurrency-safe reservation and seat allocation platform.
---

# SeatLock Product Design

SeatLock is a **concurrency-safe reservation and seat allocation platform** — a backend-first engineering product whose UI surfaces operational state, database behaviour, and system integrity in a way that earns trust from both end users and engineers.

This skill governs every visual and interaction decision in the SeatLock frontend. Read it before writing a single line of UI code.

---

## Product Identity

SeatLock communicates:

- **Engineering precision** — layouts are grid-perfect, spacing is systematic, nothing is arbitrary.
- **Reliability** — the interface never lies about system state; loading and error conditions are handled with equal care as the happy path.
- **Operational transparency** — reservation status, hold timers, seat availability, and concurrency results are always truthful and legible.
- **Technical sophistication** — identifiers, timestamps, and database-tier data use monospace type; the interface acknowledges it is backed by real infrastructure.
- **Professional product quality** — the standard is enterprise SaaS, not a hackathon demo.

---

## Theme

**SeatLock uses a premium light theme exclusively.**

Do not introduce dark backgrounds, dark-mode toggles, or dark surface variants in any SeatLock interface. The palette is clean, high-contrast, and high-information-density with generous whitespace.

---

## Colour System

Refer to `design-tokens.md` for the full token set. The canonical palette:

| Role | Hex |
|---|---|
| Background | `#F8FAFC` |
| Surface | `#FFFFFF` |
| Primary text | `#172B4D` |
| Secondary text | `#64748B` |
| Primary accent | `#356AE6` |
| Secondary accent | `#0D9488` |
| Border | `#E2E8F0` |
| Available (seat) | `#D1FAE5` / `#059669` |
| Held (seat) | `#FEF3C7` / `#D97706` |
| Confirmed | `#ECFDF5` / `#047857` |
| Expired / Failed | `#FEF2F2` / `#B91C1C` |

**Colour discipline:**
- Status colours carry semantic meaning. Never repurpose them decoratively.
- Use `#356AE6` (Primary accent) sparingly: primary CTA buttons, active nav states, focused inputs.
- Use `#0D9488` (Secondary accent) for confirmations and success feedback.
- Borders are always `#E2E8F0` or lighter — never prominent.
- Shadows are restrained: `0 1px 3px rgba(0,0,0,0.08)` for cards; `0 4px 12px rgba(0,0,0,0.10)` for elevated modals.

---

## Typography

| Role | Family | Weight | Notes |
|---|---|---|---|
| Interface (all UI text) | Geist, Inter (fallback), system-ui | 400 / 500 / 600 | Primary sans-serif |
| Technical identifiers | IBM Plex Mono | 400 / 500 | Reservation IDs, seat codes, timestamps, DB values |

**Type scale (rem):**

```
--text-xs:   0.75rem   / 12px  — labels, badges, caption
--text-sm:   0.875rem  / 14px  — secondary text, table rows, metadata
--text-base: 1rem      / 16px  — body, form inputs, default
--text-lg:   1.125rem  / 18px  — section headings, card titles
--text-xl:   1.25rem   / 20px  — page sub-headings
--text-2xl:  1.5rem    / 24px  — page titles
--text-3xl:  1.875rem  / 30px  — primary page heading
```

**Typographic discipline:**
- Never accent a single word in a headline with a different colour or weight.
- Never use ALL CAPS labels (use sentence case or title case consistently instead).
- IBM Plex Mono is exclusively for data values — never use it for copy or headings.
- Hierarchy comes from size and weight, not decorative marks.
- Line length maximum: 72 characters for prose; tables and data displays are exempt.

---

## Layout and Spacing

SeatLock uses an **8px base grid**. All spacing values are multiples of 4px.

```
--space-1:  4px
--space-2:  8px
--space-3:  12px
--space-4:  16px
--space-5:  20px
--space-6:  24px
--space-8:  32px
--space-10: 40px
--space-12: 48px
--space-16: 64px
```

**Layout conventions:**
- Page content max-width: `1200px`, centered.
- Side navigation width: `220px` (collapsed: `56px`).
- Sidebar + content gap: `--space-6`.
- Section internal padding: `--space-6` to `--space-8`.
- Card internal padding: `--space-5` to `--space-6`.
- Generous whitespace is intentional — do not collapse it to fit more content.

---

## Visual Principles

**Apply these without exception:**

1. **Whitespace is load-bearing.** Dense screens are not clever — they are unread. Give every element room.
2. **Status is always visible.** A reservation in `HELD` state must look different from `CONFIRMED`. Never let ambiguous state persist in the UI.
3. **Data is primary.** The interface exists to surface data, not to decorate it. Every visual element must serve information or navigation.
4. **Motion answers action.** Transitions are limited to: drawer open/close (200ms ease), modal appear (150ms ease), status change feedback (300ms). No scroll-triggered entrance animations.
5. **Consistency before creativity.** Use established patterns from `component-guidelines.md` for tables, buttons, inputs, and modals. Reserve creative latitude for the seat selection layout.

**Explicitly prohibited:**
- Dark backgrounds on any surface.
- Purple gradients or any gradient as decoration.
- Excessive border-radius (max `8px` for cards, `6px` for inputs, `4px` for badges).
- Glassmorphism / backdrop blur effects.
- Generic dashboard card grids with large icon + number + label.
- Scroll-triggered section reveal animations.
- Fake/placeholder data displayed without a visible "Demo data" label.
- AI-ism copy: "Welcome back!", "Let's get started!", excessive exclamation marks.

---

## Product Voice

SeatLock's written interface is:

- **Direct and factual.** "Reserve seat" not "Let's find you a spot!"
- **Status-precise.** "Reservation expires in 8:42" not "Hurry up!"
- **Error-honest.** "Seat SL-14C is currently held by another session" not "Something went wrong."
- **Technically literate.** It is acceptable to surface reservation IDs, database terms (hold, confirmed, expired), and concurrency concepts without over-explaining them.

---

## Interface-Specific Notes

### Customer Booking
The seat selection grid is the centrepiece of this interface. It must be pixel-precise, clearly show availability states, and update in real time when the hold timer is active. The booking summary panel is a data surface, not a marketing panel.

### Reservation Management
Prioritise scannability. Tables over cards. Monospace for IDs and timestamps. Status badges are the only colour on this screen.

### Operations Dashboard
Metrics must come from real backend queries. The layout should not resemble a generic analytics dashboard. Surface the data that operations engineers actually need: hold expiry queue, failed reservation counts, seat turnover rate.

### Concurrency Simulation
This is an engineering tool. Use technical vocabulary freely. Show latency distributions, not just averages. Never fabricate simulation results.

---

## Skill Interaction

This skill works alongside the `frontend-design` skill (Anthropic official). Apply both:

- Use `frontend-design` for general aesthetic rigour, typographic discipline, and anti-cliché checks.
- Use this skill for SeatLock-specific palette, component conventions, product voice, and interface requirements.

When the two conflict, **this skill takes precedence** for all SeatLock-specific decisions.

---

## References

- `design-tokens.md` — full CSS custom property token set
- `component-guidelines.md` — button, input, table, modal, badge, seat grid conventions
- `interaction-patterns.md` — flows, loading/error/empty states, countdown, seat selection, confirmation
