# Frontend skill — Demo Health Cover

Use this when changing anything under `frontend/`. Read `SDD.md` §3 (journey) and §8 first.

## Stack and layout

- React 18 + TypeScript (strict) + Vite + React Router 6. No UI framework; styles in `src/styles.css`.
- `src/api/client.ts` — the only place that calls `fetch`. Every request goes to `/svc/<service>/api/v1/...` (same origin), proxied by Vite (dev) or nginx (Docker). Never call `/internal/` routes or service ports directly.
- `src/api/types.ts` — response types mirroring the backend Pydantic models. Update both sides together.
- `src/components/ui.tsx` — shared primitives: `DemoBanner`, `PageTitle`, `Field`, `Alert`, `ErrorAlert`, `StatusBadge`, `Timeline`, `useAsync`.
- `src/pages/client/*` — client module (`/`); `src/pages/staff/*` — staff module (`/staff`). Route guards via `RequireRole` in `App.tsx`.
- `src/lib/format.ts` — status labels, money formatting, enums.

## Commands

```bash
cd frontend
npm install
npm run dev         # http://localhost:5173, backend services must run on 8001-8008 (scripts/run_local.py)
npm run typecheck   # tsc --noEmit
npm test            # vitest + Testing Library (jsdom)
npm run build       # typecheck + production build to dist/
```

Set `SERVICES_HOST` to point the dev proxy at another host (default `localhost`).

## Patient-centred UX rules

1. **Honesty about the demo.** `DemoBanner` is on every page. Every price is rendered with `illustrativeMoney()` (adds "(illustrative)"). Never show a price without that label.
2. **Synthetic data only.** Forms that collect person-like data show a "synthetic data only" warning and require an explicit confirmation checkbox. Never add health/medical-history questions.
3. **Payments can't be mistaken for real.** The sandbox checkout is visually distinct (dashed border, "SANDBOX" stamp), its heading says "no real charge", buttons say "Simulate … test payment", and there are **no card, bank or CVV fields** — a test enforces this.
4. **Plain language, next step always visible.** Use `statusLabel()` (e.g. "Information requested", "Approved (demo decision)") and tell the user what happens next (`nextStepText`). Avoid internal codes in the UI.
5. **Staff decisions are deliberate.** Decision forms require a reason and a "this is a test decision" acknowledgement; buttons are disabled until both are given.
6. **Errors are helpful and non-blaming.** Use `ErrorAlert`; surface backend `detail` text; keep the user's input on error.
7. **Idempotent actions.** Generate one `Idempotency-Key` per checkout attempt (`newIdempotencyKey()` in a `useRef`) and disable buttons while busy.

## Accessibility expectations (WCAG 2.2 AA target)

- Semantic HTML first: real `<button>`, `<a>`, `<label>`, `<table>` with `<caption>`, `scope` on headers, `<fieldset>/<legend>` for radio groups.
- Every input has a visible label via `Field` (wires `id`, `aria-describedby` for hints/errors, `aria-invalid`).
- `PageTitle` moves focus to the `<h1>` on navigation and sets `document.title`. One `<h1>` per page.
- Skip link to `#main`; landmarks (`header`, `nav` with `aria-label`, `main`).
- Status is never colour-only: badges always contain text. Contrast ≥ 4.5:1 for text.
- Visible focus (`:focus-visible` outline), touch targets ≥ 44px, works at 200% zoom and 320px width.
- Live regions: errors `role="alert"`, other updates `role="status"` / `aria-live="polite"`.
- Respect `prefers-reduced-motion`.
- Test with keyboard only and a screen reader before merging UI changes.

## Testing conventions

- Tests live in `src/test/*.test.tsx`; query by role/label/text as a user would (`getByRole`, `getByLabelText`).
- Keep presentational pieces (e.g. `SandboxCheckout`, `CompareTable`) exported and prop-driven so they can be tested without a backend.
- End-to-end behaviour is covered by the backend suite (`python -m pytest`) and `scripts/smoke_test.py`.
