# Editorial Re-skin — Slice C (cheap subset) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Take the two cheap, no-component-rewrite items from Slice C — delete dead `dark:` modifiers in `craft/`, and repoint the off-brand `--highlight-*` neon tokens to the editorial palette.

**Architecture:** Item 1 is pure deletion of dead Tailwind `dark:` variants (inert under `forcedTheme="light"`). Item 2 adds four `--highlight-*` overrides in the existing `skilllayer-theme.css` brand seam via `color-mix` on Slice-A editorial bases — same mechanism as Slice A, no `colors.css` edits.

**Tech Stack:** Next.js 15, Tailwind (custom token config), CSS `color-mix`, Playwright e2e.

## Global Constraints

- App is **light-only**: `forcedTheme="light"`; `.dark` blocks never render. Copied from parent spec §7.
- **No `dark:` modifiers** (web/CLAUDE.md rule 1) — the cleanup must reach 0 in `craft/`.
- **`colors.css` stays untouched** — overrides go only in `web/src/app/css/skilllayer-theme.css` (parent spec §2).
- **No new hexes / no `DesignSync`** — item 2 derives from existing bases `--skilllayer-amber #e2b23b`, `--skilllayer-cyan #1f3fb0`, `--skilllayer-plum #6b2e5b`.
- **Do NOT** convert pre-existing hardcoded-hex / standard-Tailwind / stale-token debt in craft (deferred to full Slice C). Delete `dark:` tokens **only**.
- **oxfmt** reformats any pre-Oxc file fully on touch — commit the churn for touched files; do not fix the inherited red baseline.
- Project formatter is Oxc (`npm run format:check` = `oxfmt --check src`), not prettier.

---

### Task 1: Delete dead `dark:` modifiers in `craft/`

Pure deletion. Each `dark:<token>` is removed (along with the single separating space); every remaining light class already resolves correct under `forcedTheme="light"`. **No renames** — in particular keep `text-text-light-05` (resolves to near-white `grey-00`, correct on the black buttons; `text-text-05` would be near-black → invisible).

**Files:**
- Modify: `web/src/app/craft/components/DiffView.tsx` (9 occurrences)
- Modify: `web/src/app/craft/onboarding/components/BuildOnboardingModal.tsx` (11)
- Modify: `web/src/app/craft/onboarding/components/NoLlmProvidersModal.tsx` (3)
- Modify: `web/src/app/craft/components/RawOutputBlock.tsx` (2)
- Modify: `web/src/app/craft/components/ToggleWarningModal.tsx` (2)

**Interfaces:**
- Consumes: nothing.
- Produces: nothing (no exports change). Pixel-neutral under light mode.

- [ ] **Step 1: Edit `RawOutputBlock.tsx`**

Lines 116 and 131 — both identical. Before → after (apply to both):
```
"bg-[#fafafa] border-[#fafafa] dark:bg-[#151617] dark:border-[#151617]",
→
"bg-[#fafafa] border-[#fafafa]",
```

- [ ] **Step 2: Edit `NoLlmProvidersModal.tsx`**

```
L89:  ? "bg-black dark:bg-white text-white dark:text-black hover:opacity-90"
   →  ? "bg-black text-white hover:opacity-90"

L96:  !isLoading ? "text-white dark:text-black" : "text-text-02"
   →  !isLoading ? "text-white" : "text-text-02"

L102: <SvgArrowRight className="w-4 h-4 text-white dark:text-black" />
   →  <SvgArrowRight className="w-4 h-4 text-white" />
```

- [ ] **Step 3: Edit `ToggleWarningModal.tsx`**

```
L70: className="px-4 py-2 rounded-12 bg-black dark:bg-white hover:opacity-90 transition-colors"
  →  className="px-4 py-2 rounded-12 bg-black hover:opacity-90 transition-colors"

L74: className="text-text-light-05 dark:text-text-dark-05"
  →  className="text-text-light-05"
```

- [ ] **Step 4: Edit `DiffView.tsx`**

```
L194: "bg-[#fafafa] border-[#e5e5e5] dark:bg-[#151617] dark:border-[#2a2a2a]"
   →  "bg-[#fafafa] border-[#e5e5e5]"

L201: "bg-[#f5f5f5] border-[#e5e5e5] dark:bg-[#1a1a1a] dark:border-[#2a2a2a]"
   →  "bg-[#f5f5f5] border-[#e5e5e5]"

L210: <span className="text-green-600 dark:text-green-400">
   →  <span className="text-green-600">

L215: <span className="text-red-600 dark:text-red-400">
   →  <span className="text-red-600">

L236: "bg-green-100 dark:bg-green-950/40 text-green-800 dark:text-green-300",
   →  "bg-green-100 text-green-800",

L238: "bg-red-100 dark:bg-red-950/40 text-red-800 dark:text-red-300",
   →  "bg-red-100 text-red-800",

L241: "text-text-04 bg-[#f0f0f0] dark:bg-[#1d1d1d] text-center italic py-1"
   →  "text-text-04 bg-[#f0f0f0] text-center italic py-1"

L245: <span className="select-none text-green-600 dark:text-green-500 mr-2">
   →  <span className="select-none text-green-600 mr-2">

L250: <span className="select-none text-red-600 dark:text-red-500 mr-2">
   →  <span className="select-none text-red-600 mr-2">
```

- [ ] **Step 5: Edit `BuildOnboardingModal.tsx`**

```
L484: ? "bg-black dark:bg-white text-white dark:text-black hover:opacity-90"
   →  ? "bg-black text-white hover:opacity-90"

L492: ? "text-white dark:text-black"        →  ? "text-white"
L507: ? "text-white dark:text-black"        →  ? "text-white"

L519: "flex items-center gap-1.5 px-4 py-2 rounded-12 transition-colors bg-black dark:bg-white text-white dark:text-black hover:opacity-90"
   →  "flex items-center gap-1.5 px-4 py-2 rounded-12 transition-colors bg-black text-white hover:opacity-90"

L521: <Text mainUiAction className="text-white dark:text-black">
   →  <Text mainUiAction className="text-white">

L524: <SvgArrowRight className="w-4 h-4 text-white dark:text-black" />
   →  <SvgArrowRight className="w-4 h-4 text-white" />

L550: ? "bg-black dark:bg-white text-white dark:text-black hover:opacity-90"
   →  ? "bg-black text-white hover:opacity-90"

L558: ? "text-white dark:text-black"        →  ? "text-white"

L572: className="flex items-center gap-1.5 px-4 py-2 rounded-12 bg-black dark:bg-white text-white dark:text-black hover:opacity-90 transition-colors"
   →  className="flex items-center gap-1.5 px-4 py-2 rounded-12 bg-black text-white hover:opacity-90 transition-colors"

L574: <Text mainUiAction className="text-white dark:text-black">
   →  <Text mainUiAction className="text-white">

L578: <SvgArrowRight className="w-4 h-4 text-white dark:text-black" />
   →  <SvgArrowRight className="w-4 h-4 text-white" />
```

- [ ] **Step 6: Verify zero `dark:` remain in craft**

Run: `grep -rn "dark:" web/src/app/craft/`
Expected: no output (exit 1). If any line remains, repeat the deletion rule on it.

- [ ] **Step 7: Types + lint + format**

Run: `cd web && npm run types:check && npm run lint && npm run format:check`
Expected: PASS for the 5 touched files. Commit any oxfmt churn on these files; ignore the inherited red baseline (other files).

- [ ] **Step 8: Commit**

```bash
git add web/src/app/craft/components/DiffView.tsx \
  web/src/app/craft/components/RawOutputBlock.tsx \
  web/src/app/craft/components/ToggleWarningModal.tsx \
  web/src/app/craft/onboarding/components/BuildOnboardingModal.tsx \
  web/src/app/craft/onboarding/components/NoLlmProvidersModal.tsx
git commit -m "refactor(theme): delete dead dark: modifiers in craft (Slice C)"
# end commit body with the Co-Authored-By trailer
```

---

### Task 2: Repoint `--highlight-*` to the editorial palette

TDD: write the e2e assertion first (fails against the current neon-magenta), then add the overrides to make it pass. The assertion resolves both `var(--highlight-accent)` and a `#6b2e5b` 60% probe through the same browser engine, so the comparison is exact and not subject to `color-mix` serialization differences.

**Files:**
- Modify: `web/src/app/css/skilllayer-theme.css` (add 4 overrides in `:root`)
- Test: `web/tests/e2e/skilllayer-brand.spec.ts` (add one test)
- Modify: `CHANGELOG.md`

**Interfaces:**
- Consumes: Slice-A bases `--skilllayer-amber`, `--skilllayer-cyan`, `--skilllayer-plum` (already in `skilllayer-theme.css:5-9`).
- Produces: `--highlight-match`, `--highlight-selection`, `--highlight-active`, `--highlight-accent` resolved from editorial bases.

- [ ] **Step 1: Write the failing test**

Append to `web/tests/e2e/skilllayer-brand.spec.ts`:
```ts
test("highlight tokens resolve to the editorial palette, not Opal neon", async ({
  page,
}) => {
  await page.goto("/");
  await page.locator("body").waitFor({ state: "visible" });

  // Resolve both the token and a plum reference through the SAME engine so
  // color-mix serialization matches exactly (custom-prop getPropertyValue
  // returns the literal color-mix(...) text, so apply via a real property).
  const { accent, plumRef } = await page.evaluate(() => {
    const resolve = (value: string) => {
      const el = document.createElement("div");
      el.style.color = value;
      document.body.appendChild(el);
      const computed = getComputedStyle(el).color;
      el.remove();
      return computed;
    };
    return {
      accent: resolve("var(--highlight-accent)"),
      plumRef: resolve("color-mix(in srgb, #6b2e5b 60%, transparent)"),
    };
  });

  expect(accent).toBe(plumRef);
});
```

- [ ] **Step 2: Run the test, verify it FAILS**

Run: `cd web && npx playwright test skilllayer-brand.spec.ts -g "editorial palette"`
Expected: FAIL — `accent` resolves to the old `neon-magenta` mix, not plum.
(If Playwright can't run locally — no services — this step is CI-gated; confirm the test is written correctly and proceed. See parent spec §11.)

- [ ] **Step 3: Add the overrides**

In `web/src/app/css/skilllayer-theme.css`, inside the `:root` block (alongside the other semantic overrides — after the `--skilllayer-plum` base on line 9 is fine), add:
```css
  /* Editorial highlight tokens — repoint off-brand Opal neon (Slice C) */
  --highlight-match: color-mix(in srgb, var(--skilllayer-amber) 30%, transparent);
  --highlight-selection: color-mix(in srgb, var(--skilllayer-cyan) 30%, transparent);
  --highlight-active: color-mix(in srgb, var(--skilllayer-amber) 60%, transparent);
  --highlight-accent: color-mix(in srgb, var(--skilllayer-plum) 60%, transparent);
```

- [ ] **Step 4: Run the test, verify it PASSES**

Run: `cd web && npx playwright test skilllayer-brand.spec.ts -g "editorial palette"`
Expected: PASS (`accent` === plum 60% mix). (CI-gated if local Playwright unavailable.)

- [ ] **Step 5: Visual tuning knob (manual, light only)**

Confirm a text selection, a search match, and an active highlight render in editorial tones (mustard / persian / plum), no neon. If `--highlight-active` mustard-60% reads muddy on cream, drop it toward `50%`. (parent spec §3 / §11.)

- [ ] **Step 6: Update CHANGELOG**

Add under the current unreleased section of `CHANGELOG.md`:
```markdown
- Editorial re-skin Slice C (cheap subset): repointed `--highlight-*` tokens from Opal neon to the editorial palette (mustard / persian blue / plum); removed dead `dark:` modifiers in craft.
```

- [ ] **Step 7: Types + lint + format + leakage**

Run: `cd web && npm run types:check && npm run lint && npm run format:check && npm run brand:leakage:check`
Expected: all PASS. Commit oxfmt churn on touched files only.

- [ ] **Step 8: Commit**

```bash
git add web/src/app/css/skilllayer-theme.css web/tests/e2e/skilllayer-brand.spec.ts CHANGELOG.md
git commit -m "feat(theme): repoint --highlight-* tokens to editorial palette (Slice C)"
# end commit body with the Co-Authored-By trailer
```

---

## Self-Review

**Spec coverage:**
- Item 1 (dead `dark:` cleanup, spec §2) → Task 1 (all 5 files, 27 occurrences enumerated).
- Item 2 (`--highlight-*` repoint, spec §3) → Task 2 (4 overrides + test).
- e2e assertion (spec §4) → Task 2 Step 1.
- CHANGELOG (spec §5 item 8) → Task 2 Step 6.
- Dropped/skipped/deferred items (spec §1, §6) → correctly absent from tasks.

**Placeholder scan:** none — every edit shows exact before/after; test and CSS are complete code.

**Type consistency:** token names (`--highlight-match/selection/active/accent`) and base vars (`--skilllayer-amber/cyan/plum`) match the spec and the verified source. `text-text-light-05` retained exactly (Task 1 note).

**Non-goal guard:** Global Constraints forbid touching hex/std-color/stale-token debt — keeps Task 1 a pure `dark:` deletion.
