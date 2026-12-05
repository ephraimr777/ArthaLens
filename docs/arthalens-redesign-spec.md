# ARTHALENS Redesign Specification

## Product Theme

- Brand: ARTHALENS
- Theme: premium warm-neutral fintech dashboard
- Visual direction: Stripe, Linear, Ramp, and Mercury-inspired restraint without copying brand assets

## Color Tokens

| Token | Value | Use |
|---|---|---|
| Canvas | `#F7F5F0` | Main warm off-white background |
| Surface | `#FFFFFF` | Cards and chart containers |
| Primary text | `#14283F` | Headings and primary values |
| Muted text | `#718198` | Labels and descriptions |
| Deep navy | `#10243A` | Sidebar |
| Emerald accent | `#087F75` | Primary actions and highlights |
| Positive | `#16835D` | Income and favorable states |
| Warning | `#B7791F` | Review and caution states |
| Negative | `#C04F52` | Expense and anomaly states |
| Border | `#E2E9EF` | Dividers and card borders |

## Typography

- Font stack: Inter, Segoe UI, system sans-serif
- H1: 28-34px, weight 720
- H2/section: 16px, weight 680
- Body: 14-16px
- Label: 11-12px, uppercase for small KPI labels

## Spacing

- 4px base rhythm
- Card padding: 18-20px
- Section gap: 24-26px
- Main horizontal padding: clamp(16px, 3vw, 44px)
- Card radius: 14px
- Control radius: 8-9px

## Chart Palette

Use coordinated, restrained colors:

```text
Deep navy: #376B8A
Emerald: #087F75
Teal: #36A99A
Positive: #16835D
Warning: #B7791F
Negative: #C04F52
Neutral: #8996A0
```

## Component Examples

### Page Header

```text
EYEBROW
Page title
Concise contextual description
```

### KPI Card

```text
LABEL
Primary value
Optional supporting context
```

### Data Surface

```text
White surface
1px neutral border
14px radius
Subtle 2-4px shadow
No nested outlines
```

## Interaction States

- Hover: border and surface transition, 1px lift for buttons
- Focus: 3px emerald focus ring with 2px offset
- Disabled: muted fill and non-interactive pointer
- Reduced motion: transitions reduced to 0.01ms

## Accessibility

- Maintain light-theme contrast for text and controls
- Preserve semantic headings and native Streamlit controls
- Do not rely on color alone for KPI status
- Keep keyboard focus visible
- Use native charts, tables, tabs, file upload, and buttons
- Avoid DOM-dependent selectors; prefer component and theme selectors

## Responsive Breakpoints

| Width | Behavior |
|---|---|
| 1440px | Full desktop dashboard |
| 1280px | Standard desktop, six KPIs may wrap if needed |
| 1024px | Reduced main padding |
| 768px | Mobile layout, compact KPI/card sizing |
| 390px / 360px | Single-column page content and horizontally contained tables |
