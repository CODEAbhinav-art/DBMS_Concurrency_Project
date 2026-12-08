# SeatLock Design Tokens

Complete CSS custom property token set for SeatLock. All tokens should be declared on `:root` and consumed via `var(--token-name)` throughout the application. Never use raw hex values or pixel values in component CSS — always reference a token.

---

## Colour Tokens

### Base Palette

```css
:root {
  /* Backgrounds */
  --color-bg-base:        #F8FAFC;  /* Page background */
  --color-bg-surface:     #FFFFFF;  /* Cards, panels, sidebars */
  --color-bg-subtle:      #F1F5F9;  /* Table row stripes, hover states */
  --color-bg-muted:       #E2E8F0;  /* Disabled surfaces, skeleton loaders */

  /* Text */
  --color-text-primary:   #172B4D;  /* Headlines, labels, primary body */
  --color-text-secondary: #64748B;  /* Supporting text, placeholders, metadata */
  --color-text-disabled:  #94A3B8;  /* Disabled state text */
  --color-text-inverse:   #FFFFFF;  /* Text on dark/accent surfaces */

  /* Borders */
  --color-border-default: #E2E8F0;  /* Standard borders, table rules */
  --color-border-strong:  #CBD5E1;  /* Focused inputs, active sections */
  --color-border-muted:   #F1F5F9;  /* Hairline separators */

  /* Primary accent — Blue */
  --color-accent-primary:        #356AE6;  /* CTA buttons, active nav, links */
  --color-accent-primary-hover:  #2558CF;  /* Hover on primary accent */
  --color-accent-primary-subtle: #EEF3FD;  /* Background for primary-tinted areas */
  --color-accent-primary-text:   #1E3A8A;  /* Text on subtle primary bg */

  /* Secondary accent — Teal */
  --color-accent-secondary:        #0D9488;  /* Success, confirmations, secondary CTA */
  --color-accent-secondary-hover:  #0B7C71;
  --color-accent-secondary-subtle: #ECFDF5;
  --color-accent-secondary-text:   #065F46;
}
```

### Status / Semantic Colours

```css
:root {
  /* Available — Seat is bookable */
  --color-status-available-bg:     #D1FAE5;
  --color-status-available-border: #6EE7B7;
  --color-status-available-text:   #065F46;
  --color-status-available-fg:     #059669;  /* Icon/indicator */

  /* Held — Seat is temporarily reserved */
  --color-status-held-bg:          #FEF3C7;
  --color-status-held-border:      #FCD34D;
  --color-status-held-text:        #92400E;
  --color-status-held-fg:          #D97706;

  /* Confirmed — Booking is finalised */
  --color-status-confirmed-bg:     #ECFDF5;
  --color-status-confirmed-border: #6EE7B7;
  --color-status-confirmed-text:   #047857;
  --color-status-confirmed-fg:     #059669;

  /* Expired / Failed */
  --color-status-expired-bg:       #FEF2F2;
  --color-status-expired-border:   #FCA5A5;
  --color-status-expired-text:     #991B1B;
  --color-status-expired-fg:       #B91C1C;

  /* Pending / Processing */
  --color-status-pending-bg:       #EFF6FF;
  --color-status-pending-border:   #BFDBFE;
  --color-status-pending-text:     #1D4ED8;
  --color-status-pending-fg:       #2563EB;

  /* Cancelled */
  --color-status-cancelled-bg:     #F8FAFC;
  --color-status-cancelled-border: #E2E8F0;
  --color-status-cancelled-text:   #64748B;
  --color-status-cancelled-fg:     #94A3B8;

  /* Conflict (concurrency collision) */
  --color-status-conflict-bg:      #FFF7ED;
  --color-status-conflict-border:  #FDBA74;
  --color-status-conflict-text:    #9A3412;
  --color-status-conflict-fg:      #EA580C;
}
```

### Interactive States

```css
:root {
  --color-focus-ring:    rgba(53, 106, 230, 0.35); /* 3px focus outline */
  --color-overlay:       rgba(23, 43, 77, 0.40);   /* Modal backdrop */
  --color-skeleton-base: #F1F5F9;
  --color-skeleton-wave: #E2E8F0;
}
```

---

## Typography Tokens

```css
:root {
  /* Font families */
  --font-sans: 'Geist', 'Inter', system-ui, -apple-system, sans-serif;
  --font-mono: 'IBM Plex Mono', 'Fira Code', 'Consolas', monospace;

  /* Type scale */
  --text-xs:   0.75rem;    /* 12px */
  --text-sm:   0.875rem;   /* 14px */
  --text-base: 1rem;       /* 16px */
  --text-lg:   1.125rem;   /* 18px */
  --text-xl:   1.25rem;    /* 20px */
  --text-2xl:  1.5rem;     /* 24px */
  --text-3xl:  1.875rem;   /* 30px */
  --text-4xl:  2.25rem;    /* 36px */

  /* Font weights */
  --weight-regular:  400;
  --weight-medium:   500;
  --weight-semibold: 600;
  --weight-bold:     700;

  /* Line heights */
  --leading-tight:  1.25;
  --leading-snug:   1.375;
  --leading-normal: 1.5;
  --leading-relaxed:1.625;

  /* Letter spacing */
  --tracking-tight:  -0.015em;
  --tracking-normal:  0em;
  --tracking-wide:    0.025em;
}
```

### Semantic Typography Roles

```css
:root {
  /* Page heading — 30px semibold, tight tracking */
  --type-page-heading-size:    var(--text-3xl);
  --type-page-heading-weight:  var(--weight-semibold);
  --type-page-heading-leading: var(--leading-tight);
  --type-page-heading-tracking:var(--tracking-tight);

  /* Section heading — 20px semibold */
  --type-section-heading-size:   var(--text-xl);
  --type-section-heading-weight: var(--weight-semibold);

  /* Card title — 18px medium */
  --type-card-title-size:   var(--text-lg);
  --type-card-title-weight: var(--weight-medium);

  /* Body — 16px regular */
  --type-body-size:   var(--text-base);
  --type-body-weight: var(--weight-regular);

  /* Label — 14px medium */
  --type-label-size:   var(--text-sm);
  --type-label-weight: var(--weight-medium);

  /* Caption / meta — 12px regular */
  --type-caption-size:   var(--text-xs);
  --type-caption-weight: var(--weight-regular);

  /* Mono / identifier — 13px regular, IBM Plex Mono */
  --type-mono-size:   0.8125rem;  /* 13px */
  --type-mono-weight: var(--weight-regular);
  --type-mono-family: var(--font-mono);
}
```

---

## Spacing Tokens

```css
:root {
  --space-0:  0;
  --space-px: 1px;
  --space-1:  0.25rem;   /* 4px */
  --space-2:  0.5rem;    /* 8px */
  --space-3:  0.75rem;   /* 12px */
  --space-4:  1rem;      /* 16px */
  --space-5:  1.25rem;   /* 20px */
  --space-6:  1.5rem;    /* 24px */
  --space-8:  2rem;      /* 32px */
  --space-10: 2.5rem;    /* 40px */
  --space-12: 3rem;      /* 48px */
  --space-16: 4rem;      /* 64px */
  --space-20: 5rem;      /* 80px */
  --space-24: 6rem;      /* 96px */
}
```

---

## Border Radius Tokens

```css
:root {
  --radius-none: 0;
  --radius-sm:   2px;   /* Badges, chips (tight) */
  --radius-md:   4px;   /* Badges, status indicators (default) */
  --radius-lg:   6px;   /* Inputs, selects, small cards */
  --radius-xl:   8px;   /* Cards, panels, dropdowns */
  --radius-full: 9999px; /* Pills only — use sparingly */
}
```

---

## Shadow Tokens

```css
:root {
  --shadow-none: none;
  --shadow-xs:   0 1px 2px rgba(0, 0, 0, 0.05);           /* Row hover */
  --shadow-sm:   0 1px 3px rgba(0, 0, 0, 0.08),
                 0 1px 2px rgba(0, 0, 0, 0.04);            /* Cards */
  --shadow-md:   0 4px 8px rgba(0, 0, 0, 0.08),
                 0 2px 4px rgba(0, 0, 0, 0.04);            /* Popovers */
  --shadow-lg:   0 8px 24px rgba(0, 0, 0, 0.10),
                 0 2px 8px  rgba(0, 0, 0, 0.06);           /* Modals */
  --shadow-focus: 0 0 0 3px var(--color-focus-ring);       /* Focus ring */
}
```

---

## Transition Tokens

```css
:root {
  --duration-instant: 0ms;
  --duration-fast:    100ms;
  --duration-normal:  200ms;
  --duration-slow:    300ms;

  --ease-default:  cubic-bezier(0.16, 1, 0.3, 1);   /* Drawer, modal open */
  --ease-in-out:   cubic-bezier(0.45, 0, 0.55, 1);  /* State transitions */
  --ease-out:      cubic-bezier(0.0, 0.0, 0.2, 1);  /* Element exit */
}
```

---

## Z-Index Tokens

```css
:root {
  --z-base:    0;
  --z-raised:  10;    /* Sticky table headers */
  --z-dropdown:200;   /* Menus, selects */
  --z-sticky:  300;   /* Sticky nav bar */
  --z-overlay: 400;   /* Modal backdrop */
  --z-modal:   500;   /* Modal panel */
  --z-toast:   600;   /* Toast notifications */
}
```

---

## Layout Tokens

```css
:root {
  --layout-max-width:    1200px;
  --layout-nav-width:    220px;
  --layout-nav-collapsed:56px;
  --layout-content-gap:  var(--space-6);
  --layout-page-padding: var(--space-6);
  --layout-section-gap:  var(--space-8);
}
```

---

## Seat Grid Tokens

```css
:root {
  --seat-size:        36px;   /* Default seat cell size */
  --seat-size-sm:     28px;   /* Compact layout */
  --seat-gap:         6px;    /* Gap between seats */
  --seat-row-gap:     8px;    /* Gap between seat rows */
  --seat-radius:      var(--radius-md);
  --seat-aisle-width: 24px;   /* Aisle gap in aircraft/theatre layout */
}
```

---

## Usage Rules

1. **Never use raw values** in component styles — always reference a token.
2. **Status colours are semantic** — never apply `--color-status-held-bg` to anything other than a held-state element.
3. **Shadow discipline** — card shadows (`--shadow-sm`) only. Modal shadows (`--shadow-lg`) only for elevated overlays. Never apply `--shadow-lg` to flat cards.
4. **Radius discipline** — inputs use `--radius-lg`, cards use `--radius-xl`, badges use `--radius-md`. Do not use `--radius-full` on anything except pill tags.
5. **Font family** — `--font-mono` is for data values, identifiers, timestamps. Never use it for headings or prose copy.
