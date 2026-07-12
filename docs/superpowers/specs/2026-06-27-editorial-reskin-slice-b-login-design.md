# Editorial Re-skin — Slice B (Login + Auth Brand Surfaces) Design

**Date:** 2026-06-27
**Branch (to create):** `feat/editorial-reskin-slice-b-login`
**Depends on:** Slice A (merged to `main`) — editorial palette/fonts/light-lock and the Opal `Text` `font="display"` (Fraunces) preset already shipped.

## Goal

Apply the editorial brand to the **login + auth surfaces only**, at **Medium depth**:
consume the Fraunces display preset on page headlines and square the auth card —
**no layout rebuild, no behavior change, no SSO change.** Same forms, same fields,
same flow. This converts the surfaces from "editorial palette in a default sans
layout" (where Slice A left them) into a recognizably editorial first impression.

## Scope decisions (locked in brainstorming 2026-06-27)

- **Depth: Medium** — type + contained detail, never layout recomposition (Heavy is a later slice).
- **Surfaces: Login + auth only.** Onboarding, `/app/skills`, and empty/error states are
  explicitly deferred to later slices.
- **Keep the soft-shadow card.** The 1px-ink-frame-replaces-shadow idea was rejected — retain
  `shadow-02`, just square the corner.
- **No eyebrow/kicker labels.** Rejected as noise on auth surfaces.
- **Terracotta is reserved for error/danger only** — no decorative accent ticks.

## The editorial vocabulary (the reusable kit this slice introduces)

1. **Fraunces display headline** — page-title headings switch from the sans `heading-h2`
   preset to the Opal `Text` `font="display"` preset (Fraunces, shipped in Slice A).
2. **Squared auth card** — `AuthFlowContainer`'s card corner `rounded-16` → `rounded-08`;
   `shadow-02` kept. (Global radius ladder was already flattened in Slice A; this squares the
   one surface that still hardcodes `rounded-16`.)
3. **Persian-blue links** — auth links already route through `action-link` (Persian blue from
   Slice A). Verify, and add a static underline (not hover-only) on the primary inline links so
   they read as editorial link-rules.

Nothing else. Inputs, buttons, dividers, and the "or" rule already inherit the Slice-A tokens.

## Files & changes

**Primary (confirmed headlines):**

- `web/src/app/auth/login/LoginText.tsx` — the "Welcome to {productName}" headline
  (`Text as="p" headingH2 text05`) → Opal `Text font="display"`. This is the flagship login
  moment. Tagline below stays `main-ui-muted`.
- `web/src/app/auth/error/AuthErrorContent.tsx` — the two page titles ("Authentication Error",
  "Access not granted", both `Text headingH2 text05`) → `font="display"`.
- `web/src/app/auth/signup/page.tsx` — the signup headline (uses `heading-h2`) → `font="display"`.

**Shell:**

- `web/src/components/auth/AuthFlowContainer.tsx` — card `rounded-16` → `rounded-08`. Keep
  `shadow-lg shadow-02`, padding, logo, footer. (This file frames every auth page, so the
  squared corner cascades to all of them in one edit.)

**Sweep (same mechanical move where a page title exists):**

- Remaining auth pages with a heading: `waiting-on-verification`, `forgot-password`,
  `reset-password`, `create-account`, `verify-email`, `RequestAccessPanel`. Apply `font="display"`
  to each page's top-level title **only**. If a page has no distinct title (renders only a
  `Content`/`IllustrationContent`/form), leave it — do not invent headings. Bound: titles only,
  no body/label/button changes.

**Text API note:** these files use the legacy boolean-flag `Text` from
`@/refresh-components/texts/Text`. The `display` preset lives on the **Opal** `Text`
(`@opal/components`). Per `web/CLAUDE.md`, Opal `Text` is preferred. For each headline being
changed, switch that single element to the Opal `Text` with `font="display" color="text-05"`.
Do **not** mass-migrate the rest of each file's legacy `Text` usages — out of scope; one element
per headline.

## Guardrails (every applicable task)

- **Protected chrome:** `AuthFlowContainer` and the login surface are brand-protected. Run
  `cd web && npm run brand:leakage:check` after touching them. Expect PASS (no forbidden tokens).
- **Light-only:** no new `dark:` modifiers (the codebase contract).
- **oxfmt churn:** `web/` uses oxfmt — touching a pre-Oxc file reformats it whole; commit the
  churn. Verify with `npm run format:check`, not prettier.
- **Types:** `npm run types:check` must pass (the Opal `Text` swap is well-typed; `display` is a
  valid `TextFont`).

## Testing

- **E2E:** extend `web/tests/e2e/skilllayer-brand.spec.ts` with the Fraunces-on-login assertion
  that Slice A explicitly deferred to Slice B. Assert the login headline's computed
  `font-family` contains `"Fraunces"`. Light-only; reuse the existing test's `/` navigation.
- **Visual:** the Slice-A `*brand-visual*` baselines are already being regenerated in CI; this
  slice's headline-font change is small and folds into that regeneration — do not hand-generate
  macOS baselines (CI-Linux only, per Slice A follow-up).
- **Manual:** load `/auth/login`, `/auth/error`, `/auth/signup` via the preview flow
  (`preview_start` for `web`). Expect: headlines in Fraunces serif; card corner visibly squarer;
  links Persian-blue and underlined; everything else unchanged.

## Out of scope (later slices)

- Onboarding, `/app/skills` hero, empty/error illustration states (other Slice-B candidates,
  deferred to keep this slice tight).
- Heavy editorial recomposition (asymmetric grids, large display moments).
- Any change to auth behavior, SSO/Google paths, form logic, or routing.
- Eyebrow labels, decorative terracotta, drawn 1px frames (Slice C territory if ever).

## Risks

- **Fraunces on a short headline** ("Welcome to skiLLLayer") wraps to two lines at the card's
  `max-w-md` — acceptable and intended (the mockup confirmed it reads well). Don't force-nowrap.
- **Legacy→Opal `Text` swap** on one element per file risks a stray prop mismatch; the
  `font`/`color` string-enum API differs from the boolean flags. Typecheck catches it.
- **AA contrast** for Fraunces ink-on-cream at display size is fine (same ink token as Slice A
  body, larger). No new color introduced.
