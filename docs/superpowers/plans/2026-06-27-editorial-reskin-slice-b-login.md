# Editorial Re-skin — Slice B (Login + Auth) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Apply the editorial brand to the login + auth surfaces at Medium depth — Fraunces display headlines and a squared auth card — with no layout, behavior, or SSO change.

**Architecture:** Slice A already shipped the editorial palette/fonts/light-lock and the Opal `Text` `font="display"` (Fraunces) preset. This slice consumes that preset on the auth page headlines (swapping the single headline element to Opal `Text`, aliased to avoid clobbering each file's existing legacy `Text` usages) and squares the one card corner that still hardcodes `rounded-16` (`AuthFlowContainer`, which frames every auth page).

**Tech Stack:** Next.js 15, Tailwind (custom CSS-var theme), Opal design system (`@opal/components`), Playwright (E2E), oxfmt/oxlint.

## Global Constraints

- **Branch:** `feat/editorial-reskin-slice-b-login` (already checked out; spec committed at the branch tip — `docs/superpowers/specs/2026-06-27-editorial-reskin-slice-b-login-design.md`).
- **Opal `Text` strips `className` and `style`** (`WithoutStyles<T> = Omit<T, "className"|"style">`, `lib/opal/src/types.ts:169`). Never pass `className` to the Opal `Text`. When the old element carried spacing classes, move them to a wrapping element.
- **Import collision:** every target file already imports the legacy `Text` from `@/refresh-components/texts/Text`. Import the Opal one **aliased**: `import { Text as DisplayText } from "@opal/components";` and use `DisplayText` for the headline only. Leave the file's other legacy `Text` usages alone (they rely on `className`, which Opal forbids).
- **Display headline call shape:** `<DisplayText as="p" font="display" color="text-05">…</DisplayText>`.
- **Light-only:** no new `dark:` modifiers anywhere.
- **Colors only via the custom CSS-var classes** — never raw Tailwind palette colors.
- **oxfmt churn:** `web/` uses oxfmt (not prettier). Touching a pre-Oxc file reformats it whole — commit the churn. Verify with `npm run format:check`, never `npx prettier`.
- **Protected chrome:** `AuthFlowContainer` and the login surface are brand-protected — run `cd web && npm run brand:leakage:check` after touching them.
- **Commit trailer (every commit):** append
  ```
  Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
  ```
- **This is a visual change.** TDD is adapted: implementation tasks are gated by typecheck + leakage + a manual eyeball; Task 5 adds the locking E2E assertion and runs the full gate.

---

### Task 1: Square the auth card

The `AuthFlowContainer` card is the only auth surface still hardcoding `rounded-16`. Squaring it here cascades to every auth page (login, signup, error, forgot/reset, etc.) in one edit. Shadow is kept — only the corner changes.

**Files:**

- Modify: `web/src/components/auth/AuthFlowContainer.tsx:23`

**Interfaces:**

- Consumes: nothing.
- Produces: nothing (visual only).

- [ ] **Step 1: Square the card corner**

In `web/src/components/auth/AuthFlowContainer.tsx`, line 23, change the card wrapper class `rounded-16` to `rounded-08`. Leave everything else (`shadow-lg shadow-02`, padding, logo, footer) unchanged. The line goes from:

```tsx
<div className="w-full max-w-md flex items-start flex-col bg-background-tint-00 rounded-16 shadow-lg shadow-02 p-6">
```

to:

```tsx
<div className="w-full max-w-md flex items-start flex-col bg-background-tint-00 rounded-08 shadow-lg shadow-02 p-6">
```

- [ ] **Step 2: Typecheck**

Run: `cd web && npm run types:check`
Expected: PASS.

- [ ] **Step 3: Leakage guard (protected chrome)**

Run: `cd web && npm run brand:leakage:check`
Expected: PASS.

- [ ] **Step 4: Commit**

```bash
git add web/src/components/auth/AuthFlowContainer.tsx
git commit -m "feat(theme): square the auth card corner (Slice B)"
# (+ trailer)
```

---

### Task 2: Login headline → Fraunces display (flagship)

`LoginText` renders the "Welcome to {productName}" headline — the flagship login moment. Swap that one headline to the Opal `Text` display preset; the tagline below stays on the legacy muted preset.

**Files:**

- Modify: `web/src/app/auth/login/LoginText.tsx`

**Interfaces:**

- Consumes: the Opal `Text` `font="display"` preset (shipped in Slice A).
- Produces: a login headline rendered in Fraunces (asserted by Task 5).

- [ ] **Step 1: Add the aliased Opal Text import**

In `web/src/app/auth/login/LoginText.tsx`, add below the existing legacy `Text` import (line 6):

```tsx
import { Text as DisplayText } from "@opal/components";
```

- [ ] **Step 2: Swap the headline element**

In the same file, replace the headline (currently lines 14-16):

```tsx
<Text as="p" headingH2 text05>
  Welcome to {productName}
</Text>
```

with:

```tsx
<DisplayText as="p" font="display" color="text-05">
  Welcome to {productName}
</DisplayText>
```

Leave the tagline `<Text as="p" text03 mainUiMuted>` exactly as is.

- [ ] **Step 3: Typecheck**

Run: `cd web && npm run types:check`
Expected: PASS (`display` is a valid `TextFont`, `text-05` a valid `TextColor`).

- [ ] **Step 4: Leakage guard (login is protected chrome)**

Run: `cd web && npm run brand:leakage:check`
Expected: PASS.

- [ ] **Step 5: Manual eyeball**

Start the web app via the preview flow (`preview_start` for `web` — not raw `npm run dev`). Load `/auth/login?disableAutoRedirect=true`. Expected: the "Welcome to skiLLLayer" headline renders in Fraunces serif (two lines at the card width is fine and intended); tagline unchanged; card corner visibly squarer than before. Also verify the footer link reads Persian-blue and underlined — it already does (Slice A made `action-link` Persian blue; `AuthFlowContainer`'s footer link is already `underline`), so **no change is expected**; if it somehow renders ink/no-underline, note it but do not fix here (out of this task's scope).

- [ ] **Step 6: Commit**

```bash
git add web/src/app/auth/login/LoginText.tsx
git commit -m "feat(type): Fraunces display headline on login (Slice B)"
# (+ trailer)
```

---

### Task 3: Sweep — error, signup, forgot/reset headlines → display

The same mechanical swap on the remaining auth pages that carry a real page title. Four files. Pages with no distinct title (`waiting-on-verification`, `create-account`, `verify-email`, `RequestAccessPanel`) are intentionally left untouched — do not invent headings.

**Files:**

- Modify: `web/src/app/auth/error/AuthErrorContent.tsx` (two titles)
- Modify: `web/src/app/auth/signup/page.tsx` (one title)
- Modify: `web/src/app/auth/forgot-password/page.tsx` (one title, currently a legacy `Title`)
- Modify: `web/src/app/auth/reset-password/page.tsx` (one title, currently a legacy `Title`)

**Interfaces:**

- Consumes: the Opal `Text` `font="display"` preset.
- Produces: Fraunces headlines on the error/signup/forgot/reset auth pages.

- [ ] **Step 1: AuthErrorContent — alias import + swap both titles**

In `web/src/app/auth/error/AuthErrorContent.tsx`, add below the legacy `Text` import (line 4):

```tsx
import { Text as DisplayText } from "@opal/components";
```

Swap the "Access not granted" title (line 46-48):

```tsx
<Text headingH2 text05>
  Access not granted
</Text>
```

→

```tsx
<DisplayText as="p" font="display" color="text-05">
  Access not granted
</DisplayText>
```

Swap the "Authentication Error" title (line 60-62):

```tsx
<Text headingH2 text05>
  Authentication Error
</Text>
```

→

```tsx
<DisplayText as="p" font="display" color="text-05">
  Authentication Error
</DisplayText>
```

Leave all other `Text` usages (the error-list items with `className="text-status-error-05"`) exactly as is — they need `className`, which Opal forbids.

- [ ] **Step 2: signup — alias import + swap title**

In `web/src/app/auth/signup/page.tsx`, add the aliased import alongside the existing legacy `Text` import:

```tsx
import { Text as DisplayText } from "@opal/components";
```

Swap the headline (lines 77-79):

```tsx
<Text as="p" headingH2 text05>
  {cloud ? "Complete your sign up" : "Create account"}
</Text>
```

→

```tsx
<DisplayText as="p" font="display" color="text-05">
  {cloud ? "Complete your sign up" : "Create account"}
</DisplayText>
```

- [ ] **Step 3: forgot-password — replace legacy Title with display (spacing moves to a wrapper)**

In `web/src/app/auth/forgot-password/page.tsx`, the title (line 30) is a legacy `Title` carrying spacing classes:

```tsx
<Title className="mb-2 mx-auto font-bold">Forgot Password</Title>
```

Opal `Text` can't take `className`, so move the spacing to a wrapper. Add the import:

```tsx
import { Text as DisplayText } from "@opal/components";
```

Replace the line with:

```tsx
<div className="mb-2 text-center">
  <DisplayText as="p" font="display" color="text-05">
    Forgot Password
  </DisplayText>
</div>
```

Then remove the now-unused `import Title from "@/components/ui/title";` (line 5) **only if** `Title` has no other usage in the file (grep the file for `<Title` / `Title>`; if none remain, delete the import; if any remain, keep it).

- [ ] **Step 4: reset-password — same Title→display replacement**

In `web/src/app/auth/reset-password/page.tsx`, the title (line 47):

```tsx
<Title className="mb-2 mx-auto font-bold">Reset Password</Title>
```

Add:

```tsx
import { Text as DisplayText } from "@opal/components";
```

Replace with:

```tsx
<div className="mb-2 text-center">
  <DisplayText as="p" font="display" color="text-05">
    Reset Password
  </DisplayText>
</div>
```

Remove the unused `import Title from "@/components/ui/title";` (line 5) only if no `<Title` usage remains in the file (same grep check as Step 3).

- [ ] **Step 5: Typecheck + lint**

Run: `cd web && npm run types:check && npm run lint`
Expected: PASS (no unused-import lint error — that's what the conditional Title-import removal guards against).

- [ ] **Step 6: Leakage guard**

Run: `cd web && npm run brand:leakage:check`
Expected: PASS.

- [ ] **Step 7: Manual eyeball**

With the preview app running, load `/auth/error`, `/auth/signup`, `/auth/forgot-password`, `/auth/reset-password`. Expected: each page title renders in Fraunces serif; forgot/reset titles stay centered with the same vertical gap; bodies/forms unchanged.

- [ ] **Step 8: Commit**

```bash
git add web/src/app/auth/error/AuthErrorContent.tsx web/src/app/auth/signup/page.tsx web/src/app/auth/forgot-password/page.tsx web/src/app/auth/reset-password/page.tsx
git commit -m "feat(type): Fraunces display headlines across auth pages (Slice B)"
# (+ trailer)
```

---

### Task 4: Lock the Fraunces-on-login contract in E2E + full gate + docs

Slice A explicitly deferred the Fraunces login assertion to Slice B. Add it now, run the full verification gate, and note the change in the changelog.

**Files:**

- Modify: `web/tests/e2e/skilllayer-brand.spec.ts`
- Modify: `CHANGELOG.md`

**Interfaces:**

- Consumes: the Fraunces login headline from Task 2.
- Produces: a green regression test asserting the login headline is Fraunces.

- [ ] **Step 1: Add the Fraunces-on-login assertion**

In `web/tests/e2e/skilllayer-brand.spec.ts`, add a new test (place it next to the existing light-only contract test):

```ts
test("login headline renders in the Fraunces display face", async ({
  page,
}) => {
  await page.goto("/auth/login?disableAutoRedirect=true");
  const headline = page.getByText(/Welcome to/);
  await headline.waitFor({ state: "visible" });
  const fontFamily = await headline.evaluate(
    (el) => getComputedStyle(el).fontFamily,
  );
  expect(fontFamily).toContain("Fraunces");
});
```

- [ ] **Step 2: Run the brand spec**

Run: `cd web && npx playwright test skilllayer-brand.spec.ts`
Expected: PASS. If `getByText(/Welcome to/)` finds nothing, the instance redirected away from `/auth/login` (no-users → signup); in that case target `/auth/signup` and match `/Create account|Complete your sign up/` instead — both are now display headlines from Task 3.

- [ ] **Step 3: Changelog**

In `CHANGELOG.md`, add an entry under the current unreleased section:

```
- Slice B editorial re-skin: Fraunces display headlines and a squared card across the login and auth surfaces.
```

- [ ] **Step 4: Full verification gate**

Run:

```bash
cd web && npm run types:check && npm run lint && npm run format:check && npm run brand:leakage:check
cd web && npx playwright test skilllayer-brand.spec.ts
```

Expected: all PASS. Commit any oxfmt churn `format:check` reports.

- [ ] **Step 5: Commit**

```bash
git add web/tests/e2e/skilllayer-brand.spec.ts CHANGELOG.md
git commit -m "test(theme): assert Fraunces login headline; changelog (Slice B)"
# (+ trailer)
```

---

## Out of scope (later slices)

- Onboarding, `/app/skills` hero, empty/error illustration states.
- Heavy editorial recomposition (asymmetric grids, large display moments).
- Any auth/SSO/form/routing behavior change.
- Eyebrow labels, decorative terracotta, drawn 1px frames.

## Risks

- **Playwright visual baselines:** the headline-font change shifts the auth-page screenshots. Do not hand-regenerate macOS baselines — they fold into the Slice-A CI-Linux regeneration already in flight (per Slice A follow-up).
- **`getByText(/Welcome to/)` selector** is text-coupled; if the login copy changes later, the test selector must follow. Acceptable for a brand-lock test.
- **Fraunces glyph load in headless CI:** the assertion checks the computed `font-family` string (which resolves to the Fraunces stack regardless of whether glyphs paint), so it passes even if the web font is slow to load.
