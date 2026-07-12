# Editorial Re-skin — Slice B-rest (Onboarding · `/app/skills` Hero · Empty/Error) Design

**Date:** 2026-06-27
**Branch (to create):** `feat/editorial-reskin-slice-b-rest`
**Depends on:** Slice A (palette/fonts/light-lock + the Opal `Text` `font="display"` Fraunces preset) and Slice B (login + auth, merged to local `main`) — both shipped.

## Goal

Apply the established editorial brand to the **brand surfaces deferred from Slice B**:
onboarding (the real first-run steps), the `/app/skills` reviewer hero, and the
empty/error illustration states. Reuse the exact vocabulary login got — Fraunces
display headlines, squared cards, soft shadows kept, Persian-blue links, terracotta
for errors only — so these surfaces match the editorial first impression the auth
pages now carry.

This closes the user-visible brand surfaces of Slice B. No new design language is
invented here; Slice C (Opal component internals) and Slice D (marketing site) remain
out of scope.

## Scope decisions (locked in brainstorming 2026-06-27)

- **All three sub-scopes land in one PR:** onboarding + skills hero + empty/error.
- **Depth = type + contained detail.** One surface earns a real recomposition (the
  skills hero, see below); everything else is a headline-font swap + corner squaring.
- **The Opal layout title-slot lock is respected.** `ContentXl` / `ContentAction` /
  `IllustrationContent` / `SettingsLayouts.Header` all render their `title` with a
  **hardcoded** font (`heading-h2`/`-h3`/`main-content-emphasis`); `title` is
  `string | RichStr` (markdown), not a font override. We do **not** modify these Opal
  internals — that is explicitly Slice C. Where a flagship headline lives in a locked
  title slot, we render a standalone Opal `DisplayText` in app code instead.
- **The onboarding LLM-choice step is product-stale** — skiLLLayer embeds the LLM
  (Bedrock, server-side, env-only creds), so the user never picks a model. This slice
  does **not** style that step and does **not** remove it (removal is a behavior change,
  tracked separately under `fix/onboarding-remove-llm-step`). The slice styles only the
  steps that are genuinely skiLLLayer: Welcome/Name and the Final "all set" step.
- **`global-error.tsx` is out of scope** — it renders Next's bare `NextError` outside
  the app's CSS/provider context (the catastrophic fallback). Branding it needs inline
  styles for near-zero payoff. Left as-is.

## The editorial vocabulary (reused verbatim from Slice A/B)

1. **Fraunces display headline** — the Opal `Text` `font="display"` preset, imported
   aliased (`import { Text as DisplayText } from "@opal/components"`) and used for the
   single headline element only, never clobbering a file's legacy `Text` usages.
2. **Squared cards** — hand-rolled `rounded-16` containers → `rounded-08`; shadows kept.
3. **Persian-blue links** — already shipped via `action-link` in Slice A; verify, no change.
4. **Terracotta = error only** — no decorative accent. Error iconography uses `status-error`.

## Sub-scope 1 — `/app/skills` hero (the one recomposition)

**Decision (brainstorm, option B-sticky):** replace the page's `SettingsLayouts.Header`
title with a **big Fraunces "Skills"** display headline, while **preserving the sticky
pin** of the Suggest button + search (the functional value of the shared header) by
rendering a custom sticky header block on the page itself.

**File:** `web/src/sections/skilllayer/SkilllayerSkillsPage.tsx`

**Change:**

- Stop using `SettingsLayouts.Header`. Inside the existing `SettingsLayouts.Root width="full"`,
  render a custom header block as the first child of the scroll container:
  - `sticky top-0 z-settings-header bg-background-tint-01` wrapper (mirrors the shared
    header's sticky behavior so Suggest + search stay pinned while scrolling records).
  - A `DisplayText as="h1" font="display" color="text-05"` rendering **Skills** (this
    also serves as the page's accessible `<h1>`, so the existing `sr-only` `<h1>Skills</h1>`
    is removed — do not ship two h1s).
  - The existing description string in a legacy/Opal body `Text` (`secondary-body`,
    `text-03`) beneath the title — unchanged copy: "Review generated Skill Folder trust
    packets before GitHub approval."
  - The existing **Suggest Skills** `Button` (icon `SvgSparkle`, all its disabled/title/
    aria logic) on the right.
  - The existing `InputSearch` below.
  - A bottom `Divider` (matching the old `divider` prop).
- Keep `SettingsLayouts.Body` and everything inside it (polling banner, business-type
  picker, `bodyContent`, floor) exactly as is.
- **Forgone:** the shared header's automatic scroll-shadow (subtle; not worth replicating
  the scroll listener on the page). Mark the custom sticky wrapper with a `ponytail:`
  comment noting it intentionally duplicates the sticky shell to get a Fraunces title
  without touching the shared `SettingsLayouts.Header` (which would leak the serif title
  to every admin page).
- `SvgShield` (the old header icon) is dropped — the Fraunces title carries the surface;
  remove the now-unused import.

**Empty/error/no-match state headlines** (in the same file's `bodyContent`): the three
state headlines are already Opal `Text font="heading-h3"` — swap each to `font="display"`
(keep their `color`, `as`, and the surrounding `rounded-08` sections + action buttons
unchanged):

- "Skills could not load" (error state, keeps Retry button)
- "No matching skills" (no-match, keeps Clear-search button)
- "No generated skills yet" (empty)
  The "Loading skills..." line and the polling status line stay sans (not headlines).

**Guardrail:** `/app/skills` is brand-protected AND reviewer-only. Run
`npm run brand:leakage:check` after. Do not turn it into an approval/import/execution
surface — this is purely a header re-layout + headline-font swap.

## Sub-scope 2 — Onboarding (real steps only)

**Files:**

- `web/src/sections/onboarding/components/OnboardingHeader.tsx` — recompose the step
  title to Fraunces.
- `web/src/sections/onboarding/steps/NameStep.tsx` — square the tile.
- (Craft) `web/src/app/craft/onboarding/components/BuildOnboardingModal.tsx`,
  `NoLlmProvidersModal.tsx` — square the modal shells.

**OnboardingHeader recomposition:** the step/welcome title currently sits in
`ContentAction`'s locked `title` slot (rendered `main-ui`/`body`/`muted`). Render it
instead as a standalone `DisplayText font="display" color="text-05"`, **preserving** the
progress ring (`SvgProgressCircle value={iconPercentage}`), the "Step X of Y" counter,
and the primary action button. The `ContentAction` can be replaced with a hand-built
flex row (icon + DisplayText title on the left, the existing `rightChildren` on the
right) — this is the heavier compositional piece; **`frontend-design` drives it**. The
Card wrapper, padding, and all action logic stay. This covers both the Welcome/Name step
title and the Final-step "You're all set…" title (both flow through `STEP_CONFIG` →
`OnboardingHeader`).

**NameStep:** the tile container hardcodes `rounded-16` (line 37) → `rounded-08`. No other
change; the `ContentAction` inside (item row, not a headline) is left alone.

**Explicitly untouched:** `LLMStep.tsx` and `LLMProviderCard.tsx` (vestigial; removal
tracked separately), `FinalStep` item cards (`ContentAction` item rows in locked slots),
and any title living in an Opal layout slot.

**Craft modals:** square the two `rounded-16` modal shells (`BuildOnboardingModal.tsx:382`,
`NoLlmProvidersModal.tsx:48`) → `rounded-08`, shadows/borders kept. Fraunces on a craft
modal title only if that title is a **bare** `Text`/heading element (not a locked layout
slot) — verify during execution; if it's in a locked slot, square only. Keep craft bounded
to this mechanical consistency sweep.

## Sub-scope 3 — Empty / error illustration states

**Files:**

- `web/src/components/errorPages/ErrorPageLayout.tsx` — square the card.
- `web/src/components/errorPages/ErrorPage.tsx` — Fraunces headline.
- `web/src/components/errorPages/AccessRestrictedPage.tsx` — Fraunces headline.
- `web/src/components/ErrorCallout.tsx` — icon/color cleanup.

**Changes:**

- `ErrorPageLayout.tsx:16` — the framed card `rounded-16` → `rounded-08`; keep
  `shadow-02`, border, logo, padding. This cascades to every error page using the layout
  (mirrors the Slice-B auth-card squaring).
- `ErrorPage.tsx` — the "We encountered an issue" headline (legacy `Text as="p" headingH2`)
  → aliased `DisplayText as="p" font="display" color="text-05"`. The adjacent `SvgAlertCircle`
  and all body `Text` stay.
- `AccessRestrictedPage.tsx` — the "Access Restricted" headline (legacy `Text headingH2`)
  → `DisplayText as="p" font="display" color="text-05"`. The `SvgLock` (already
  `stroke-status-error-05`), links (already `action-link`/underlined), and body copy stay.
  Leave the legacy `Text` carrying `className="text-status-error-05"` (line ~155) alone —
  Opal `Text` forbids `className`.
- `ErrorCallout.tsx` — small correctness cleanup aligned with "terracotta = error":
  replace the `react-icons/fi` `FiAlertTriangle` + raw `text-red-500` with an `@opal/icons`
  alert icon stroked `status-error` (e.g. `<SvgAlertTriangle className="h-5 w-5
stroke-status-error-05" />`; verify the exact Opal export name during execution). This
  removes a `react-icons` import and a raw-Tailwind-color violation flagged by `web/CLAUDE.md`.
  No Fraunces (it is a callout body, not a display headline).

**IllustrationContent empty states elsewhere** (admin pages) are **not** touched — their
title font is locked in the Opal layout (Slice C).

## Guardrails (every applicable task)

- **Aliased Opal `Text` import** for every Fraunces swap; never pass `className`/`style`
  to Opal `Text` (`WithoutStyles`, `lib/opal/src/types.ts:169`). When the old element
  carried spacing classes, move them to a wrapping `<div>`.
- **Opal `Text` children are `string | RichStr`, not ReactNode** — a headline mixing text
  - `{var}` must be a single template literal.
- **Light-only:** no new `dark:` modifiers.
- **Colors only via the custom CSS-var classes** — never raw Tailwind palette.
- **oxfmt churn:** touching a pre-Oxc file reformats it whole; commit the churn. Verify
  with `npm run format:check`, never `npx prettier`.
- **Protected chrome:** onboarding, `/app/skills`, app-shell, and error chrome are
  leakage-guarded — run `cd web && npm run brand:leakage:check` after touching them.
- **`/app/skills` stays reviewer-only** — no approval/import/execution affordance added.
- **Commit trailer (every commit):** `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`.

## Testing

- **E2E (lockable):** extend `web/tests/e2e/skilllayer-brand.spec.ts` with a Fraunces
  assertion on the `/app/skills` **"Skills"** title. This route is authenticated, so it
  uses the file-level `storageState: "admin_auth.json"` (no anonymous context needed —
  the opposite of the login test). Assert the headline's computed `font-family` contains
  `"Fraunces"`.
- **Onboarding & error pages = manual + typecheck only.** First-run onboarding (gated on
  admin + `showOnboarding`) and the error/access-restricted states are state-dependent and
  not deterministically routable in E2E; do not fake an E2E pass. Validate via typecheck +
  leakage + manual eyeball.
- **Manual:** via the preview flow (`preview_start` for `web`):
  - `/app/skills` — big Fraunces "Skills"; Suggest + search stay pinned on scroll;
    empty/error headlines in Fraunces.
  - First-run onboarding — Welcome/Name + Final step titles in Fraunces; Name tile squared.
  - An error/access-restricted state — Fraunces headline; error card corner squarer.
- **Playwright caveat:** as in Slice A/B, Playwright may not run locally (no services);
  the new assertion is CI-gated. Write it correctly; don't hand-generate macOS visual
  baselines.

## Out of scope (later slices / separate tracks)

- Removing the vestigial onboarding LLM step (behavior change — `fix/onboarding-remove-llm-step`).
- Modifying any Opal layout internal to unlock title fonts (Slice C).
- IllustrationContent empty states on admin pages (Slice C).
- `global-error.tsx` (renders outside CSS context).
- Heavy editorial recomposition beyond the skills hero; marketing site (Slice D).
- Any onboarding/skills/error behavior, routing, or SSO change.

## Risks

- **Skills hero sticky duplication:** the custom sticky header re-implements the shared
  header's sticky wrapper. Bounded to one file, `ponytail:`-commented, and forgoes only the
  scroll-shadow. If the shared `SettingsLayouts.Header` later grows a `titleFont` prop
  (Slice C), this page should fold back onto it.
- **OnboardingHeader recomposition** is the only non-mechanical change — risk of breaking
  the progress-ring / step-counter / button alignment. `frontend-design` drives it; typecheck
  - manual eyeball gate it.
- **Fraunces at display size on a full-sentence step title** wraps; acceptable and intended
  (confirmed in the brainstorm mockup), same as the login two-line headline.
- **`ErrorCallout` icon swap** depends on the exact `@opal/icons` export name — verify during
  execution; fall back to `SvgAlertCircle` if `SvgAlertTriangle` is absent.
