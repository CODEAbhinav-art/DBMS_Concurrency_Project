# SeatLock Component Guidelines

Canonical patterns for every recurring UI component in SeatLock. When building a component, check here first. Deviate only when the component-guidelines.md does not cover your case — and document the deviation.

---

## Buttons

### Variants

| Variant | Use case |
|---|---|
| **Primary** | The single most important action on a view (Reserve seat, Confirm booking) |
| **Secondary** | Supporting actions (Cancel, View details, Export) |
| **Ghost** | Tertiary actions in toolbars or table rows |
| **Danger** | Destructive actions (Cancel reservation, Reset simulation) |
| **Link** | Inline navigation without button chrome |

### Specifications

```css
/* Primary */
.btn-primary {
  background: var(--color-accent-primary);
  color: var(--color-text-inverse);
  border: none;
  font-size: var(--text-sm);
  font-weight: var(--weight-medium);
  height: 36px;
  padding: 0 var(--space-4);
  border-radius: var(--radius-lg);
  transition: background var(--duration-fast) var(--ease-in-out);
}

.btn-primary:hover  { background: var(--color-accent-primary-hover); }
.btn-primary:focus  { box-shadow: var(--shadow-focus); outline: none; }
.btn-primary:disabled {
  background: var(--color-bg-muted);
  color: var(--color-text-disabled);
  cursor: not-allowed;
}

/* Secondary */
.btn-secondary {
  background: var(--color-bg-surface);
  color: var(--color-text-primary);
  border: 1px solid var(--color-border-default);
  font-size: var(--text-sm);
  font-weight: var(--weight-medium);
  height: 36px;
  padding: 0 var(--space-4);
  border-radius: var(--radius-lg);
}
.btn-secondary:hover { border-color: var(--color-border-strong); background: var(--color-bg-subtle); }

/* Ghost */
.btn-ghost {
  background: transparent;
  color: var(--color-text-secondary);
  border: none;
  height: 32px;
  padding: 0 var(--space-3);
  border-radius: var(--radius-lg);
}
.btn-ghost:hover { background: var(--color-bg-subtle); color: var(--color-text-primary); }

/* Danger */
.btn-danger {
  background: var(--color-bg-surface);
  color: var(--color-status-expired-text);
  border: 1px solid var(--color-status-expired-border);
  height: 36px;
  padding: 0 var(--space-4);
  border-radius: var(--radius-lg);
}
.btn-danger:hover { background: var(--color-status-expired-bg); }
```

### Rules
- One primary button per view. Never two blue buttons side by side.
- Button labels use sentence case: "Reserve seat", not "RESERVE SEAT" or "Reserve Seat".
- Never use a loading spinner inside a button without also disabling it.
- Icon buttons must have an accessible `aria-label`.
- Minimum touch target: 44×44px on mobile.

---

## Form Inputs

### Text Input

```css
.input {
  height: 36px;
  padding: 0 var(--space-3);
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-lg);
  font-size: var(--text-sm);
  font-family: var(--font-sans);
  color: var(--color-text-primary);
  background: var(--color-bg-surface);
  transition: border-color var(--duration-fast);
}
.input:focus {
  border-color: var(--color-accent-primary);
  box-shadow: var(--shadow-focus);
  outline: none;
}
.input:disabled {
  background: var(--color-bg-subtle);
  color: var(--color-text-disabled);
  cursor: not-allowed;
}
.input.error { border-color: var(--color-status-expired-fg); }
```

### Select

Same dimensions as text input. Use a custom dropdown chevron; never rely on the browser-native arrow.

### Textarea

```css
.textarea {
  min-height: 80px;
  padding: var(--space-3);
  /* inherits input border/radius/focus rules */
  resize: vertical;
}
```

### Form Labels

- Always above the input, never inside it (placeholder is not a label).
- Font: `--text-sm`, `--weight-medium`, `--color-text-primary`.
- Required indicator: a red asterisk `*` after the label text, `aria-required="true"` on the input.

### Validation Messages

- Inline, below the input.
- Error: `--color-status-expired-text`, prefixed with an error icon.
- Hint: `--color-text-secondary`, `--text-xs`.

---

## Data Tables

Tables are the primary data surface in SeatLock. They must be scrim-free, scannable, and filterable.

### Structure

```
┌─ Toolbar ──────────────────────────────────────────┐
│  [Search input]              [Filter] [Export]      │
├─ Table header ──────────────────────────────────────┤
│  Col A ↑  Col B  Col C  Status  Actions             │
├─────────────────────────────────────────────────────┤
│  row                                                 │
│  row (stripe)                                        │
│  row                                                 │
├─ Pagination ────────────────────────────────────────┤
│  Showing 1–25 of 142          [← Prev]  [Next →]    │
└─────────────────────────────────────────────────────┘
```

### Specifications

```css
.table { border-collapse: collapse; width: 100%; }

.table thead th {
  font-size: var(--text-xs);
  font-weight: var(--weight-semibold);
  color: var(--color-text-secondary);
  text-transform: none; /* Never ALL CAPS */
  letter-spacing: 0;
  padding: var(--space-3) var(--space-4);
  border-bottom: 2px solid var(--color-border-default);
  text-align: left;
  white-space: nowrap;
}

.table tbody tr {
  border-bottom: 1px solid var(--color-border-muted);
  transition: background var(--duration-fast);
}
.table tbody tr:hover { background: var(--color-bg-subtle); }
.table tbody tr:nth-child(even) { background: var(--color-bg-base); }

.table td {
  font-size: var(--text-sm);
  color: var(--color-text-primary);
  padding: var(--space-3) var(--space-4);
  vertical-align: middle;
}

/* Identifier cells — always monospace */
.table td.cell-id,
.table td.cell-timestamp {
  font-family: var(--font-mono);
  font-size: var(--type-mono-size);
  color: var(--color-text-secondary);
}
```

### Rules
- Sort icon appears only on sortable columns, only on hover unless actively sorted.
- Selected rows get a left-border accent: `3px solid var(--color-accent-primary)`.
- Reservation IDs, seat codes, and timestamps MUST render in `--font-mono`.
- Empty tables show a centred empty state (see `interaction-patterns.md`).
- Never truncate IDs with ellipsis — use horizontal scroll if necessary.

---

## Status Badges

Badges communicate reservation or seat state. They are the only coloured element in most list/table contexts.

### Variants

```
  ● Available     — green bg, green text
  ● Held          — amber bg, amber text
  ● Confirmed     — emerald bg, emerald text
  ● Expired       — red bg, red text
  ● Pending       — blue bg, blue text
  ● Cancelled     — grey bg, grey text
  ● Conflict      — orange bg, orange text
```

### Specification

```css
.badge {
  display: inline-flex;
  align-items: center;
  gap: var(--space-1);
  padding: 2px var(--space-2);
  border-radius: var(--radius-md);
  font-size: var(--text-xs);
  font-weight: var(--weight-medium);
  line-height: 1;
  white-space: nowrap;
  border: 1px solid transparent;
}

.badge-available  { background: var(--color-status-available-bg);  color: var(--color-status-available-text);  border-color: var(--color-status-available-border); }
.badge-held       { background: var(--color-status-held-bg);       color: var(--color-status-held-text);       border-color: var(--color-status-held-border); }
.badge-confirmed  { background: var(--color-status-confirmed-bg);  color: var(--color-status-confirmed-text);  border-color: var(--color-status-confirmed-border); }
.badge-expired    { background: var(--color-status-expired-bg);    color: var(--color-status-expired-text);    border-color: var(--color-status-expired-border); }
.badge-pending    { background: var(--color-status-pending-bg);    color: var(--color-status-pending-text);    border-color: var(--color-status-pending-border); }
.badge-cancelled  { background: var(--color-status-cancelled-bg);  color: var(--color-status-cancelled-text);  border-color: var(--color-status-cancelled-border); }
.badge-conflict   { background: var(--color-status-conflict-bg);   color: var(--color-status-conflict-text);   border-color: var(--color-status-conflict-border); }
```

### Status dot indicator

```css
.status-dot {
  width: 6px;
  height: 6px;
  border-radius: var(--radius-full);
  flex-shrink: 0;
}
.status-dot-available { background: var(--color-status-available-fg); }
.status-dot-held      { background: var(--color-status-held-fg); }
/* etc. */
```

---

## Cards and Panels

### Standard Card

```css
.card {
  background: var(--color-bg-surface);
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-xl);
  box-shadow: var(--shadow-sm);
  padding: var(--space-6);
}
```

**Rules:**
- Cards are not the default container. Only use a card when content genuinely needs visual separation.
- No gradient backgrounds on cards.
- No large icons centred in cards for metrics — use compact KPI rows instead.
- Card titles use `--type-card-title-*` tokens.

### Section Panel

Sections within a page separated by a horizontal rule or `--space-10` whitespace. No card wrapper needed for every section.

---

## Modal / Drawer

### Modal

```
┌──────────────────────────────────┐  ← max-width: 560px, centered
│  Title                      [×]  │
├──────────────────────────────────┤
│                                  │
│  Body content                    │
│                                  │
├──────────────────────────────────┤
│  [Cancel]           [Primary CTA]│
└──────────────────────────────────┘
```

```css
.modal-overlay {
  position: fixed;
  inset: 0;
  background: var(--color-overlay);
  z-index: var(--z-overlay);
}
.modal-panel {
  background: var(--color-bg-surface);
  border-radius: var(--radius-xl);
  box-shadow: var(--shadow-lg);
  max-width: 560px;
  width: 90%;
  padding: var(--space-6);
  z-index: var(--z-modal);
}
.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: var(--space-5);
  border-bottom: 1px solid var(--color-border-default);
  padding-bottom: var(--space-4);
}
.modal-footer {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-3);
  margin-top: var(--space-6);
  padding-top: var(--space-4);
  border-top: 1px solid var(--color-border-default);
}
```

### Drawer

Slides in from the right. Max-width: 480px. Used for reservation detail view, seat details.

---

## Navigation

### Top Navigation Bar

Height: 56px. Background: `--color-bg-surface`. Bottom border: `--color-border-default`. Shadow: `--shadow-xs`.

Contents:
- Left: SeatLock wordmark (logotype, not icon only)
- Centre (or right of wordmark): nav links
- Right: User menu, notifications (future)

### Side Navigation (Dashboard views)

Width: 220px. Background: `--color-bg-surface`. Right border: `--color-border-default`.

Nav item:
```css
.nav-item {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-2) var(--space-4);
  border-radius: var(--radius-lg);
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
  font-weight: var(--weight-medium);
  transition: background var(--duration-fast);
}
.nav-item:hover { background: var(--color-bg-subtle); color: var(--color-text-primary); }
.nav-item.active {
  background: var(--color-accent-primary-subtle);
  color: var(--color-accent-primary);
}
```

---

## Seat Selection Grid

The seat grid is SeatLock's signature UI element. It must be precise and immediately legible.

### Seat Cell

```css
.seat {
  width: var(--seat-size);
  height: var(--seat-size);
  border-radius: var(--seat-radius);
  border: 1.5px solid transparent;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: var(--text-xs);
  font-family: var(--font-mono);
  font-weight: var(--weight-medium);
  transition: transform var(--duration-fast), box-shadow var(--duration-fast);
}

.seat-available {
  background: var(--color-status-available-bg);
  border-color: var(--color-status-available-border);
  color: var(--color-status-available-text);
}
.seat-available:hover {
  transform: scale(1.08);
  box-shadow: var(--shadow-sm);
  border-color: var(--color-status-available-fg);
}

.seat-held {
  background: var(--color-status-held-bg);
  border-color: var(--color-status-held-border);
  color: var(--color-status-held-text);
  cursor: not-allowed;
}

.seat-confirmed {
  background: var(--color-status-confirmed-bg);
  border-color: var(--color-status-confirmed-border);
  color: var(--color-status-confirmed-text);
  cursor: not-allowed;
}

.seat-selected {
  background: var(--color-accent-primary);
  border-color: var(--color-accent-primary-hover);
  color: var(--color-text-inverse);
  box-shadow: var(--shadow-sm);
}

.seat-disabled {
  background: var(--color-bg-muted);
  border-color: var(--color-bg-muted);
  color: var(--color-text-disabled);
  cursor: not-allowed;
}
```

### Grid Legend

Always visible alongside the seat grid:

```
● Available   ● Your selection   ● Held   ● Confirmed
```

---

## Toast Notifications

Slide in from top-right. Auto-dismiss after 4s. Stack vertically with 8px gap.

```css
.toast {
  display: flex;
  align-items: flex-start;
  gap: var(--space-3);
  padding: var(--space-4);
  background: var(--color-bg-surface);
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-xl);
  box-shadow: var(--shadow-md);
  min-width: 320px;
  max-width: 400px;
  z-index: var(--z-toast);
}
.toast-success { border-left: 3px solid var(--color-status-confirmed-fg); }
.toast-error   { border-left: 3px solid var(--color-status-expired-fg); }
.toast-info    { border-left: 3px solid var(--color-accent-primary); }
.toast-warning { border-left: 3px solid var(--color-status-held-fg); }
```

---

## KPI / Metric Rows

For the Operations Dashboard, do not use large icon cards. Use compact metric rows:

```
┌──────────────────────────────────────────────────────┐
│  Total seats   Available   Active holds   Confirmed   │
│  2 400         1 847       312            241         │
│  ─────         ─────       ─────          ─────       │
│  Capacity      76.9%       13.0%          10.0%       │
└──────────────────────────────────────────────────────┘
```

Each column: label (`--type-label-*`) + value (`--text-2xl`, `--weight-semibold`) + sub-label (`--type-caption-*`, `--color-text-secondary`). Separated by thin vertical rules.

---

## Accessibility Checklist

- [ ] All interactive elements are keyboard-reachable via tab.
- [ ] Focus states are visible (3px focus ring using `--shadow-focus`).
- [ ] Colour is never the only means of conveying information (always pair with text or icon).
- [ ] All images and icons have `alt` text or `aria-label`.
- [ ] Status badges have `role="status"` where live-updated.
- [ ] Countdown timers have `aria-live="polite"`.
- [ ] Modals trap focus and restore on close.
- [ ] Minimum touch targets: 44×44px.
- [ ] Motion respects `prefers-reduced-motion`.
- [ ] Colour contrast: 4.5:1 minimum for body text, 3:1 for large text and UI elements.
