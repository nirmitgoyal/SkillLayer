# Editorial Re-skin — Slice B-rest Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Apply the editorial brand (Fraunces display headlines, squared cards) to the surfaces deferred from Slice B — onboarding (real steps), the `/app/skills` hero, and empty/error states — with no behavior change.

**Architecture:** Slice A shipped the palette/fonts/light-lock and the Opal `Text` `font="display"` (Fraunces) preset; Slice B applied it to login/auth. This slice consumes that preset on three more surfaces. The Opal layout components (`ContentXl`/`ContentAction`/`SettingsLayouts.Header`/`IllustrationContent`) hardcode their title font, so where a flagship headline lives in a locked title slot we render a standalone Opal `Text font="display"` in app code instead of touching the shared layout (which is Slice C).

**Tech Stack:** Next.js 15, Tailwind (custom CSS-var theme), Opal design system (`@opal/components`, `@opal/layouts`, `@opal/icons`), Playwright (E2E), oxfmt/oxlint.

## Global Constraints

- **Branch:** `feat/editorial-reskin-slice-b-rest` (already checked out; spec committed at `ff32740d5`).
- **Opal `Text` strips `className`/`style`** (`WithoutStyles`, `lib/opal/src/types.ts:169`). Never pass `className` to it. When the old element carried spacing classes, move them to a wrapper. Files that already import the **legacy** `Text` (`@/refresh-components/texts/Text`) must import the Opal one **aliased**: `import { Text as DisplayText } from "@opal/components";`. Files that already use the **Opal** `Text` need no alias — just change the `font`.
- **Opal `Text` children are `string | RichStr`, not ReactNode** — a headline mixing text + `{var}` must be a single template literal.
- **Display headline call shape:** `<… font="display" color="text-05">…</…>` (`as="h1"` where it is the page's heading; `as="p"` otherwise). `display` is a valid `TextFont` (`lib/opal/src/components/text/components.tsx:30`); `text-05` a valid `TextColor`.
- **Light-only:** no new `dark:` modifiers anywhere.
- **Colors only via the custom CSS-var classes** — never raw Tailwind palette.
- **oxfmt churn:** `web/` uses oxfmt (not prettier). Touching a pre-Oxc file reformats it whole — commit the churn. Verify with `npm run format:check`, never `npx prettier`.
- **Protected chrome:** onboarding, `/app/skills`, and error chrome are leakage-guarded — run `cd web && npm run brand:leakage:check` after touching them. `/app/skills` stays reviewer-only (no approval/import/execution affordance added).
- **Commit trailer (every commit):** append
  ```
  Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
  ```
- **This is a visual change.** TDD is adapted: implementation tasks are gated by typecheck + leakage + a manual eyeball; Task 5 adds the locking E2E assertion and runs the full gate.
- **Inherited red baseline (do NOT try to fix):** ~9 pre-existing oxfmt-red files, `AppSidebar.tsx:469` typecheck error, project-wide legacy-`Text` deprecation warnings. Confirm only that **your touched files** are clean.

---

### Task 1: Empty/error surfaces — square the card, Fraunces headlines, ErrorCallout cleanup

The lightest, most mechanical sub-scope. `ErrorPageLayout` frames every error page, so squaring it cascades. `ErrorPage`/`AccessRestrictedPage` carry bare legacy-`Text` headlines (easy Fraunces swap). `ErrorCallout` has two `web/CLAUDE.md` violations to clean up (react-icons import + raw Tailwind color).

**Files:**

- Modify: `web/src/components/errorPages/ErrorPageLayout.tsx:16`
- Modify: `web/src/components/errorPages/ErrorPage.tsx`
- Modify: `web/src/components/errorPages/AccessRestrictedPage.tsx`
- Modify: `web/src/components/ErrorCallout.tsx`

**Interfaces:**

- Consumes: the Opal `Text` `font="display"` preset (Slice A).
- Produces: nothing consumed by later tasks (visual only).

- [ ] **Step 1: Square the error card**

In `web/src/components/errorPages/ErrorPageLayout.tsx`, line 16, change `rounded-16` → `rounded-08`. Keep `shadow-02`, `border`, padding, logo. The line goes from:

```tsx
<div className="max-w-160 w-full border bg-background-neutral-00 shadow-02 rounded-16 p-6 flex flex-col gap-4">
```

to:

```tsx
<div className="max-w-160 w-full border bg-background-neutral-00 shadow-02 rounded-08 p-6 flex flex-col gap-4">
```

- [ ] **Step 2: Fraunces the ErrorPage headline**

In `web/src/components/errorPages/ErrorPage.tsx`, add the aliased Opal import below the legacy `Text` import (line 2):

```tsx
import { Text as DisplayText } from "@opal/components";
```

Replace the headline (lines 9-11):

```tsx
<Text as="p" headingH2>
  We encountered an issue
</Text>
```

with:

```tsx
<DisplayText as="p" font="display" color="text-05">
  We encountered an issue
</DisplayText>
```

Leave the `SvgAlertCircle` and all body `Text` usages unchanged.

- [ ] **Step 3: Fraunces the AccessRestricted headline**

In `web/src/components/errorPages/AccessRestrictedPage.tsx`, add below the legacy `Text` import (line 14):

```tsx
import { Text as DisplayText } from "@opal/components";
```

Replace the headline (line 96):

```tsx
<Text headingH2>Access Restricted</Text>
```

with:

```tsx
<DisplayText as="p" font="display" color="text-05">
  Access Restricted
</DisplayText>
```

Leave everything else — the `SvgLock` (`stroke-status-error-05`), the `linkClassName` links, all body `Text`, and the legacy `<Text className="text-status-error-05">` (line ~155) — unchanged (that one needs `className`, which Opal forbids).

- [ ] **Step 4: Typecheck + leakage**

Run: `cd web && npm run types:check && npm run brand:leakage:check`
Expected: PASS (ignore the inherited `AppSidebar.tsx:469` error if it appears — confirm your files aren't the cause).

- [ ] **Step 5: Commit the error-page squaring + Fraunces**

```bash
git add web/src/components/errorPages/ErrorPageLayout.tsx web/src/components/errorPages/ErrorPage.tsx web/src/components/errorPages/AccessRestrictedPage.tsx
git commit -m "feat(theme): square error card + Fraunces error headlines (Slice B-rest)"
# (+ trailer)
```

- [ ] **Step 6: Clean up ErrorCallout (Opal icon + status-error color)**

In `web/src/components/ErrorCallout.tsx`, replace the `react-icons` import (line 2):

```tsx
import { FiAlertTriangle } from "react-icons/fi";
```

with:

```tsx
import { SvgAlertTriangle } from "@opal/icons";
```

and replace the icon prop usage:

```tsx
icon={<FiAlertTriangle className="text-red-500 h-5 w-5" />}
```

with:

```tsx
icon={<SvgAlertTriangle className="h-5 w-5 stroke-status-error-05" />}
```

Leave the `Callout` usage, `type="danger"`, and props otherwise unchanged.

- [ ] **Step 7: Typecheck + lint**

Run: `cd web && npm run types:check && npm run lint`
Expected: PASS (no unused-import warning for the removed react-icons import).

- [ ] **Step 8: Commit the ErrorCallout cleanup**

```bash
git add web/src/components/ErrorCallout.tsx
git commit -m "refactor(theme): ErrorCallout uses Opal alert icon + status-error color (Slice B-rest)"
# (+ trailer)
```

---

### Task 2: Square onboarding + craft modal shells

The mechanical squaring of the onboarding/craft `rounded-16` containers. Bounded, no headline changes. Done before the OnboardingHeader recomposition so that change reviews in isolation. **Do NOT touch `LLMStep.tsx`** — that step is vestigial (removal tracked under `fix/onboarding-remove-llm-step`); leave its `rounded-16` alone.

**Files:**

- Modify: `web/src/sections/onboarding/steps/NameStep.tsx:37`
- Modify: `web/src/app/craft/onboarding/components/BuildOnboardingModal.tsx:382`
- Modify: `web/src/app/craft/onboarding/components/NoLlmProvidersModal.tsx:48`

**Interfaces:**

- Consumes: nothing.
- Produces: nothing (visual only).

- [ ] **Step 1: Square the NameStep tile**

In `web/src/sections/onboarding/steps/NameStep.tsx`, line 37, inside `containerClasses`, change `rounded-16` → `rounded-08`:

```tsx
"flex items-center justify-between w-full p-3 bg-background-tint-00 rounded-08 border border-border-01";
```

- [ ] **Step 2: Square the craft modal shells**

In `web/src/app/craft/onboarding/components/BuildOnboardingModal.tsx`, line 382, change `rounded-16` → `rounded-08`:

```tsx
<div className="relative z-10 w-full max-w-xl mx-4 bg-background-tint-01 rounded-08 shadow-lg border border-border-01">
```

In `web/src/app/craft/onboarding/components/NoLlmProvidersModal.tsx`, line 48, change `rounded-16` → `rounded-08`:

```tsx
<div className="relative z-10 w-full max-w-xl mx-4 bg-background-tint-01 rounded-08 shadow-lg border border-border-01">
```

- [ ] **Step 3: Typecheck + leakage**

Run: `cd web && npm run types:check && npm run brand:leakage:check`
Expected: PASS.

- [ ] **Step 4: Commit**

```bash
git add web/src/sections/onboarding/steps/NameStep.tsx web/src/app/craft/onboarding/components/BuildOnboardingModal.tsx web/src/app/craft/onboarding/components/NoLlmProvidersModal.tsx
git commit -m "feat(theme): square onboarding + craft modal corners (Slice B-rest)"
# (+ trailer)
```

---

### Task 3: OnboardingHeader — Fraunces step title (recomposition)

**REQUIRED SUB-SKILL for this task: `frontend-design`** — this is the one non-mechanical onboarding change. The step/welcome title currently sits in `ContentAction`'s locked `title` slot. Render it as a standalone Opal `Text font="display"` instead, preserving the progress ring, the "Step X of Y" counter, and the action button.

**Files:**

- Modify: `web/src/sections/onboarding/components/OnboardingHeader.tsx`

**Interfaces:**

- Consumes: `STEP_CONFIG` (`title`, `iconPercentage`, `buttonText`), `SvgProgressCircle` (takes `value` + svg props), the Opal `Text` `font="display"` preset.
- Produces: nothing consumed by later tasks.

- [ ] **Step 1: Add the Opal Text import**

`OnboardingHeader.tsx` imports the legacy `Text` (`@/refresh-components/texts/Text`, line 8). Add the aliased Opal import below it:

```tsx
import { Text as DisplayText } from "@opal/components";
```

- [ ] **Step 2: Replace the ContentAction with a Fraunces header row**

Replace the entire `<ContentAction …/>` block (lines 43-77) — keeping the `<Card padding={0.5} data-label="onboarding-header">` wrapper — with a hand-built flex row that renders the progress ring + a Fraunces title on the left and the existing `rightChildren` logic on the right:

```tsx
<Card padding={0.5} data-label="onboarding-header">
  <div className="flex items-center justify-between gap-2 p-2">
    <div className="flex items-center gap-2 min-w-0">
      <SvgProgressCircle
        value={iconPercentage}
        className="w-5 h-5 shrink-0 stroke-text-04"
      />
      <DisplayText as="p" font="display" color="text-05">
        {STEP_CONFIG[onboardingState.currentStep].title}
      </DisplayText>
    </div>
    {stepButtonText ? (
      <Section flexDirection="row">
        {!isWelcomeStep && (
          <Text as="p" text03 mainUiBody>
            Step {onboardingState.stepIndex} of {onboardingState.totalSteps}
          </Text>
        )}
        <Button
          disabled={!onboardingState.isButtonActive}
          onClick={handleButtonClick}
        >
          {stepButtonText}
        </Button>
      </Section>
    ) : (
      <Button
        prominence="tertiary"
        size="sm"
        icon={SvgX}
        onClick={handleHideOnboarding}
      />
    )}
  </div>
</Card>
```

Notes for `frontend-design`: the legacy `Text` (counter) stays as-is — it needs its boolean flags. Only the title moves to `DisplayText`. Keep the existing `iconPercentage`, `stepButtonText`, `isWelcomeStep`, `isCompleteStep`, `handleButtonClick` locals. Tune the row spacing/alignment so the serif title sits on the progress baseline and wraps gracefully at small widths (a two-line wrap is acceptable, matching the login headline).

- [ ] **Step 3: Typecheck + lint**

Run: `cd web && npm run types:check && npm run lint`
Expected: PASS.

- [ ] **Step 4: Leakage**

Run: `cd web && npm run brand:leakage:check`
Expected: PASS.

- [ ] **Step 5: Manual eyeball**

Start the web app via `preview_start` (`web`). Trigger first-run onboarding (admin, `showOnboarding`). Expected: the Welcome/Name and Final step titles render in Fraunces; the progress ring, step counter, and Next/Finish button keep their positions and behavior.

- [ ] **Step 6: Commit**

```bash
git add web/src/sections/onboarding/components/OnboardingHeader.tsx
git commit -m "feat(type): Fraunces onboarding step headline (Slice B-rest)"
# (+ trailer)
```

---

### Task 4: `/app/skills` hero — Fraunces "Skills" with a custom sticky header

**REQUIRED SUB-SKILL for this task: `frontend-design`.** Replace the shared `SettingsLayouts.Header` with a page-local sticky header so the title can be a big Fraunces display headline while Suggest + search stay pinned. This file already imports the **Opal** `Text` (not legacy), so no alias is needed — just add `Divider` to the existing Opal import and change/add `font` values.

**Files:**

- Modify: `web/src/sections/skilllayer/SkilllayerSkillsPage.tsx`

**Interfaces:**

- Consumes: existing `Button`, `InputSearch`, the page's existing Suggest-button JSX, `SvgSparkle`, the Opal `Text` `font="display"` preset, `Divider` from `@opal/components`.
- Produces: a `<h1>Skills</h1>` rendered in Fraunces (asserted by Task 5).

- [ ] **Step 1: Adjust imports**

In `web/src/sections/skilllayer/SkilllayerSkillsPage.tsx`:

- Line 5 currently: `import { Button, Text } from "@opal/components";` → add `Divider`:
  ```tsx
  import { Button, Divider, Text } from "@opal/components";
  ```
- Line 6 currently imports the icons `SvgLoader, SvgShield, SvgSparkle, SvgTrash`. `SvgShield` is no longer used after this task — remove it:

  ```tsx
  import { SvgLoader, SvgSparkle, SvgTrash } from "@opal/icons";
  ```

- [ ] **Step 2: Fraunces the three empty-state headlines**

In the `bodyContent` branches, change each state headline's `font="heading-h3"` → `font="display"` (keep `as`, `color`, and the surrounding `rounded-08` section + buttons unchanged):

- The error state title `Skills could not load` (≈ line 277)
- The no-match title `No matching skills` (≈ line 320)
- The empty title `No generated skills yet` (≈ line 334)

Each goes from e.g.:

```tsx
<Text as="h2" font="heading-h3" color="text-04">
  No generated skills yet
</Text>
```

to:

```tsx
<Text as="h2" font="display" color="text-04">
  No generated skills yet
</Text>
```

Leave the "Loading skills..." line (`main-ui-body`) and the polling status line (`secondary-body`) as sans.

- [ ] **Step 3: Replace SettingsLayouts.Header with a page-local sticky header**

Remove the `<h1 className="sr-only">Skills</h1>` line (≈ 385) and replace the whole `<SettingsLayouts.Header …> … </SettingsLayouts.Header>` block (≈ lines 386-417) with a custom sticky header. Keep `<SettingsLayouts.Root width="full">` and `<SettingsLayouts.Body>` and everything inside Body unchanged:

```tsx
{
  /* ponytail: duplicates SettingsLayouts.Header's sticky shell so the page
    title can be Fraunces display without adding a titleFont prop to the shared
    SettingsLayouts.Header (which would leak the serif title to every admin
    page — that's Slice C). Forgoes only the auto scroll-shadow. */
}
<div className="sticky top-0 z-settings-header bg-background-tint-01 pt-10 px-4">
  <div className="flex w-full items-start justify-between gap-4">
    <div className="flex flex-col gap-1 min-w-0">
      <Text as="h1" font="display" color="text-05">
        Skills
      </Text>
      <Text font="secondary-body" color="text-03">
        Review generated Skill Folder trust packets before GitHub approval.
      </Text>
    </div>
    <Button
      prominence="primary"
      icon={SvgSparkle}
      onClick={() => {
        void handleSuggestSkills(selectedBusinessTypes);
      }}
      disabled={isSuggesting || selectedBusinessTypes.length === 0}
      aria-label={isSuggesting ? "Suggesting skills" : "Suggest skills"}
      title={
        isSuggesting
          ? "Skill detection is already running."
          : selectedBusinessTypes.length === 0
            ? "Pick a business type below to suggest skills."
            : "Scan approved evidence for new skill suggestions."
      }
    >
      {isSuggesting ? "Suggesting..." : "Suggest Skills"}
    </Button>
  </div>
  <div className="pt-4">
    <InputSearch
      placeholder="Search skills..."
      value={searchQuery}
      onChange={(event) => setSearchQuery(event.target.value)}
    />
  </div>
  <div className="pt-4">
    <Divider paddingParallel="md" paddingPerpendicular="fit" />
  </div>
</div>;
```

`frontend-design` notes: match the old header's vertical rhythm (it used ~2.5rem top + a divider). The Fraunces "Skills" is now the accessible `<h1>` (hence removing the `sr-only` one). Do not alter `SettingsLayouts.Body` or any logic.

- [ ] **Step 4: Confirm SettingsLayouts import still needed**

`SettingsLayouts.Root`/`.Body` are still used — keep the `import * as SettingsLayouts from "@/layouts/settings-layouts";` line. Only the `.Header` usage is gone.

- [ ] **Step 5: Typecheck + lint + leakage**

Run: `cd web && npm run types:check && npm run lint && npm run brand:leakage:check`
Expected: PASS. Leakage MUST pass (this is brand-protected reviewer chrome).

- [ ] **Step 6: Manual eyeball**

With the preview app running, load `/app/skills` (authed admin). Expected: big Fraunces "Skills" headline; the Suggest button + search bar stay pinned to the top while scrolling the skill records; empty/error states (force one by filtering to a non-matching search) show Fraunces headlines. Confirm no approval/import/execute affordance was added — header is title + Suggest + search only.

- [ ] **Step 7: Commit**

```bash
git add web/src/sections/skilllayer/SkilllayerSkillsPage.tsx
git commit -m "feat(type): Fraunces /app/skills hero with sticky header (Slice B-rest)"
# (+ trailer)
```

---

### Task 5: Lock the skills-hero Fraunces contract in E2E + changelog + full gate

Add the one deterministically-testable assertion (the `/app/skills` title is an authenticated route, so it uses the file's existing authed `storageState` — no anonymous context, unlike the Slice-B login test). Then run the full gate and note the change.

**Files:**

- Modify: `web/tests/e2e/skilllayer-brand.spec.ts`
- Modify: `CHANGELOG.md`

**Interfaces:**

- Consumes: the Fraunces `<h1>Skills</h1>` from Task 4.
- Produces: a green regression test asserting the skills hero is Fraunces.

- [ ] **Step 1: Add the Fraunces-on-skills assertion**

In `web/tests/e2e/skilllayer-brand.spec.ts`, add a new test next to the existing brand tests:

```ts
test("skills hero title renders in the Fraunces display face", async ({
  page,
}) => {
  await page.goto("/app/skills");
  const headline = page.getByRole("heading", { level: 1, name: "Skills" });
  await headline.waitFor({ state: "visible" });
  const fontFamily = await headline.evaluate(
    (el) => getComputedStyle(el).fontFamily,
  );
  expect(fontFamily).toContain("Fraunces");
});
```

- [ ] **Step 2: Run the brand spec**

Run: `cd web && npx playwright test skilllayer-brand.spec.ts`
Expected: PASS. If services aren't running locally and Playwright can't execute, do **not** fake a pass — the assertion is correct and CI-gated (same precedent as Slice A/B). Note it in the commit and move on.

- [ ] **Step 3: Changelog**

In `CHANGELOG.md`, add under the current unreleased section:

```
- Slice B-rest editorial re-skin: Fraunces display headlines and squared cards on onboarding, the /app/skills hero, and the empty/error states.
```

- [ ] **Step 4: Full verification gate**

Run:

```bash
cd web && npm run types:check && npm run lint && npm run format:check && npm run brand:leakage:check
```

Expected: all PASS. Commit any oxfmt churn `format:check` reports for files this slice touched. Confirm only your touched files are clean (the inherited red baseline — ~9 oxfmt files, `AppSidebar.tsx:469`, legacy-`Text` warnings — is not yours to fix).

- [ ] **Step 5: Commit**

```bash
git add web/tests/e2e/skilllayer-brand.spec.ts CHANGELOG.md
git commit -m "test(theme): assert Fraunces /app/skills hero; changelog (Slice B-rest)"
# (+ trailer)
```

---

## Self-review (completed)

- **Spec coverage:** skills hero → Task 4 (+ Task 5 lock); onboarding Fraunces → Task 3; onboarding/craft squares → Task 2; error pages square+Fraunces → Task 1 (steps 1-5); ErrorCallout cleanup → Task 1 (steps 6-8); LLM step untouched → enforced in Task 2 note; `global-error` skipped → not in any task (intentional). All spec sections mapped.
- **Placeholder scan:** no TBD/TODO; every code step shows real code; the only "verify during execution" (ErrorCallout icon) is resolved — `SvgAlertTriangle` confirmed to exist in `@opal/icons`.
- **Type consistency:** `font="display"`, `color="text-05"`/`"text-04"`, `Divider`, `SvgAlertTriangle`, `SvgProgressCircle value=` all verified against source.

## Out of scope (later slices / separate tracks)

- Removing the vestigial onboarding LLM step (`fix/onboarding-remove-llm-step`).
- Unlocking title fonts in Opal layout internals; IllustrationContent empty states on admin pages (Slice C).
- `global-error.tsx`; marketing site (Slice D).
- Any onboarding/skills/error behavior, routing, or SSO change.

## Risks

- **Skills hero sticky duplication** — bounded to one file, `ponytail:`-commented; forgoes only the scroll-shadow. Fold back onto `SettingsLayouts.Header` if it gains a `titleFont` prop in Slice C.
- **OnboardingHeader recomposition** is the only non-mechanical change — `frontend-design` drives it; typecheck + manual eyeball gate the ring/counter/button alignment.
- **Playwright local execution** may be unavailable (no services); the new assertion is CI-gated — write it correctly, don't hand-generate macOS visual baselines.
- **`display` font on the skills empty-state h2s** renders large serif — intended; empty states earn a display moment.
