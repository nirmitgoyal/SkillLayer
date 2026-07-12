# Editorial Re-skin — Slice A: Token + Type (light-only)

**Date:** 2026-06-27
**Status:** Design approved; pending spec review → implementation plan
**Source design system:** "SkillLayer Design System" — claude.ai/design project
`180212dc-5e40-45cc-a729-009b64a9bbdc` (read via the `DesignSync` tool /
`/design-sync`).

---

## 1. Goal

Shift the skiLLLayer web app (Onyx fork, Next.js 15, Opal design system) to the
**editorial brand** defined by the imported design system — _paper + ink, serif
display, square, drawn-not-dropped depth_ — using the app's existing
token-override seam, **without rewriting components**.

The imported system is a marketing brand kit (reverse-engineered from the
website repo). This slice adopts its **foundation layer** (color, type, radii,
depth) app-wide. Bespoke editorial _components_ and _marketing sections_ are
explicitly out of scope (see §10, Slice boundaries).

### Locked decisions (from brainstorming)

1. **Slice A first** — token + type re-skin only. No component-internal rewrites.
2. **Light-only** — dark mode locked off (the system ships light values only;
   the app currently mandates dark+light).
3. **Tasteful serif reach** — Inter Tight for all app UI/body; Fraunces reserved
   for display/brand moments (login, onboarding, `/app/skills` hero, empty/error
   states); JetBrains Mono for eyebrows/labels/code. App headings (h1/h2/h3)
   stay sans.

### Honest ceiling

Slice A lands palette + square corners + fonts + ink-rule depth + light-lock,
app-wide — **~60–70%** of the editorial feel. It does **not** restyle Opal
component internals. Ship A, measure, then decide if Slice C earns its cost.

---

## 2. The mechanism (why this is small)

The app theme is two CSS layers, imported in order at `globals.css:7-8`
(cascade confirmed reliable, no `!important` needed):

| Layer          | File                                   | Role                                                                                                      |
| -------------- | -------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| Primitives     | `web/src/app/css/colors.css`           | 262 primitive + semantic vars, `:root` + `.dark`. **Untouched.**                                          |
| Brand override | `web/src/app/css/skilllayer-theme.css` | **6 brand base colors** (`:2-7`) → **36 semantic overrides** derived via `color-mix()`. The seam we edit. |

Every overridden surface/border/accent var is `color-mix(in srgb, var(--skilllayer-*) N%, …)`.
**Change the base colors → all derived vars regenerate automatically.** One file
carries ~80% of the re-skin. Radii and fonts are likewise single-file,
var-driven (see §5, §6). Total footprint ≈ 8 files.

---

## 3. Editorial palette (exact values)

Base accent hexes confirmed from `guidelines/foundations/color-accents.html`:

| Token        | Hex       | Role in this slice                                      |
| ------------ | --------- | ------------------------------------------------------- |
| Persian blue | `#1F3FB0` | primary accent — links, interactive, info               |
| Persian deep | `#14257A` | hover/pressed of the above                              |
| Terracotta   | `#C8401C` | error / danger                                          |
| Mustard      | `#E2B23B` | warning                                                 |
| Moss         | `#2F5D3A` | success                                                 |
| Plum         | `#6B2E5B` | **reserved** — not mapped to a core semantic in Slice A |

Neutrals (paper / ink / graphite / slate / line) and status hexes: **pull the
literal values from the design project's `tokens/colors.css` at execution**
(`--paper`, `--ink`, `--graphite`, `--slate`, `--line-soft`, status tokens). The
executor has `DesignSync` in-session and must read them anyway for
`color-mix`-able bases. Representative intent: warm cream paper, blue-black ink,
graphite secondary ink.

---

## 4. Palette → app-token mapping

### 4a. Replace the 6 brand bases (`skilllayer-theme.css:2-7`, both `:root` and the now-dead `.dark`)

| Current var                           | Current   | New editorial base                  |
| ------------------------------------- | --------- | ----------------------------------- |
| `--skilllayer-paper`                  | `#fafaf7` | cream paper (`--paper` from tokens) |
| `--skilllayer-ink`                    | `#171a17` | blue-black ink (`--ink`)            |
| `--skilllayer-graphite`               | `#30352f` | graphite/slate (`--graphite`)       |
| `--skilllayer-cyan`                   | `#227c89` | **Persian blue `#1F3FB0`**          |
| `--skilllayer-green`                  | `#2f7d4f` | **Moss `#2F5D3A`**                  |
| `--skilllayer-amber`                  | `#b7791f` | **Mustard `#E2B23B`**               |
| `--skilllayer-terracotta` _(new)_     | —         | **Terracotta `#C8401C`**            |
| `--skilllayer-plum` _(new, reserved)_ | —         | **Plum `#6B2E5B`**                  |

The 36 existing derived overrides (`:8-153`) regenerate for free.
`--theme-primary-*` re-maps to **ink** → **primary buttons become ink-filled**
(matches the system's `Button`). Links/interactive resolve to Persian blue via
`action-link-*` / `theme-cyan-*`.

### 4b. ADD overrides the seam currently omits

The audit found `skilllayer-theme.css` does **not** override these — they fall
back to Opal neon (off-brand). Add them in the same `:root` block (still
token-layer):

| App var family              | ← editorial source                                                   |
| --------------------------- | -------------------------------------------------------------------- |
| `--status-success-*`        | moss                                                                 |
| `--status-warning-*`        | mustard                                                              |
| `--status-error-*`          | terracotta                                                           |
| `--status-info-*`           | Persian blue                                                         |
| `--action-danger-*`         | terracotta                                                           |
| `--shadow-*`                | flatten toward none — depth reads as 1px ink rules, not drop-shadows |
| `--code-*`, `--highlight-*` | _optional editorial tuning — defer to Slice C, marked_               |

---

## 5. Radii — square, for free

`--border-radius-02..16` + `-full` live in `globals.css:102-107`; Tailwind
`borderRadius` (`tailwind.config.js:268-275`) references them; all Opal
`rounded-04/08/12/16` utilities (48 usages) + ~20 legacy CSS usages resolve from
them. **Flattening the ladder makes the whole app square in one edit.**

| Var                    | Current | Editorial (proposed, tunable)                                        |
| ---------------------- | ------- | -------------------------------------------------------------------- |
| `--border-radius-02`   | 2px     | 2px                                                                  |
| `--border-radius-04`   | 4px     | 3px                                                                  |
| `--border-radius-08`   | 8px     | 4px                                                                  |
| `--border-radius-12`   | 12px    | 5px                                                                  |
| `--border-radius-16`   | 16px    | 6px                                                                  |
| `--border-radius-full` | 64rem   | **64rem (keep)** — genuine circles (avatars, spinners, toggle knobs) |

Confirm exact ladder against the system's `spacing-radii.html` (`--r-*`) at
plan time. Verify avatars use `rounded-full`, not `rounded-16`.

---

## 6. Type — three fonts, zero component edits

Current: Hanken Grotesk (body) + DM Mono (mono) via `next/font/google`
(`layout.tsx:13,25-50`). Opal `Text` presets route through `.font-*` classes in
`skilllayer-theme.css:204-387`, which reference `--font-*` vars (`:210-220`).
**Swap what the vars point to → every preset follows.**

Type scale from the system (`typography.css`, `type-scale.html`): Fraunces
display `clamp(36–112px)`, h3 32, h4 28, numeral 44/500; Inter Tight body 17px;
JetBrains Mono eyebrows/labels. OpenType features `ss01, cv11`. Weights
300/400/500/600/700.

**Changes:**

1. `layout.tsx` — add `Fraunces`, `Inter_Tight`, `JetBrains_Mono` from
   `next/font/google` (same `display:"swap"` pattern), expose as
   `--font-display` / `--font-sans` / `--font-mono`.
2. `skilllayer-theme.css` — repoint `--font-hanken-grotesk` → `--font-sans`
   (Inter Tight) and `--font-dm-mono` → `--font-mono` (JetBrains). Laziest path,
   zero class edits. `// ponytail:` repoint now to avoid touching every preset;
   rename the misleading var names in a cleanup pass.
3. Add a **`font-display`** preset (Fraunces, `font-feature-settings` `ss01,cv11`,
   `letter-spacing:-0.02em`) — applied only on brand/display surfaces (login,
   onboarding, `/app/skills` hero, empty/error titles). App h1/h2/h3 stay sans.
4. `tailwind.config.js:70-73` — add `fraunces` / `inter-tight` / `jetbrains-mono`
   fontFamily entries.

Weight caveats: Inter Tight may lack 450 (current uses it) → map to 500;
JetBrains Mono weight ladder differs → map nearest.

---

## 7. Light-lock

`next-themes`. The single guaranteeing change is `forcedTheme`; the rest hides
now-inert UI.

| Change                                                                                 | File:line                   |
| -------------------------------------------------------------------------------------- | --------------------------- |
| `ThemeProvider` → `forcedTheme="light"`, drop `defaultTheme="system"` + `enableSystem` | `layout.tsx:103-108`        |
| Remove theme selector (Auto/Light/Dark)                                                | `SettingsPage.tsx:374-421`  |
| Remove theme toggle                                                                    | `SettingsPanel.tsx:102-110` |
| Theme-sync effect → no-op (or always `setTheme('light')`)                              | `UserProvider.tsx:128-154`  |

**Left as dead/inert (lazy, smallest diff):**

- `.dark` blocks in `colors.css` + `skilllayer-theme.css:155-319` — never mount
  under `forcedTheme`. `// ponytail:` keep; strip only if bundle size demands.
- `darkMode:"class"` (`tailwind.config.js:6`) — class never appears; leave.
- Stray `dark:` modifiers in `craft/components/DiffView.tsx` — render only under
  `.dark`; inert. Flag for Slice C cleanup (they violate the `web/CLAUDE.md`
  no-`dark:` rule, but harmlessly while dead).

---

## 8. Guard, docs, tests

**Leakage guard — no change.** `check-skilllayer-leakage.mjs:11-42` checks for
Onyx/Danswer brand tokens in protected paths; it does **not** inspect dark mode.
Locking dark off does **not** trip it. Run `npm run brand:leakage:check` to
confirm green. _(This corrects an earlier brainstorming flag.)_

**Docs to update** (assert the old light/dark/system model):

- `CLAUDE.md:116` — "Preserve the light/dark/system model" → "Light-only; dark
  locked off via `forcedTheme`; `.dark` blocks retained but inert."
- `web/AGENTS.md:426` — "automatically handle dark mode" → light-only note.
- `CHANGELOG.md` — add the light-only editorial-reskin entry.
- `.planning/imports/skilllayer-theme-primary-chrome-prd.md` — addendum noting
  the light-only supersession.

**Tests:** `web/tests/e2e/skilllayer-brand.spec.ts:74,166-200` loops
`light`/`dark` and asserts a dark primary color → **rewrite light-only** (drop
the dark branch). This is the real CI gate, not the leakage guard.

---

## 9. File-by-file change list

1. `web/src/app/css/skilllayer-theme.css` — 6→8 brand bases; add
   status/danger/shadow overrides; repoint font vars; add `font-display` preset.
   _(carries the bulk)_
2. `web/src/app/globals.css` — flatten `--border-radius-04..16`.
3. `web/src/app/layout.tsx` — add 3 fonts; `forcedTheme="light"`; body font.
4. `web/tailwind-themes/tailwind.config.js` — add fontFamily entries.
5. `web/src/refresh-pages/SettingsPage.tsx` — remove theme selector.
6. `web/src/app/components/nrf/SettingsPanel.tsx` — remove theme toggle.
7. `web/src/providers/UserProvider.tsx` — neutralize theme sync.
8. `web/tests/e2e/skilllayer-brand.spec.ts` — light-only.
9. Docs: `CLAUDE.md`, `web/AGENTS.md`, `CHANGELOG.md`, planning PRD addendum.

---

## 10. Slice boundaries (this is A of A→D)

- **A (this spec):** tokens + type + radii + depth + light-lock. App-wide via the seam.
- **B:** brand surfaces, direct composition — login, onboarding, `/app/skills`
  hero, empty/error — Fraunces display + editorial layout.
- **C:** Opal component internals — drawn 1px rules, eyebrow labels, serif
  numerals, Bauhaus motifs, `SourceTile`/`CodePanel`-style surfaces,
  size-semantic square variants; clean up dead `dark:` in craft.
- **D:** marketing sections (Hero/CTA/Footer/Pipeline) — the **separate website
  repo**, using the system's `ui_kits/website`.

---

## 11. Risks & verification

**Risks:**

- `color-mix()` percentages were tuned for the near-white old paper (`#fafaf7`).
  Cream paper is more saturated → the `background-neutral` ladder may shift;
  needs a **visual tuning pass** on surface mixes. (Knob, not a blocker.)
- **Accessibility (not lazy here):** verify WCAG AA contrast for ink-on-cream
  body, Persian-blue links on cream, and the new status colors (terracotta error
  text especially). Adjust the `-deep` stops if any fail.
- Font weight gaps (Inter Tight 450, JetBrains ladder) — map to nearest.
- Confirm circular elements use `rounded-full` so flattening the ladder doesn't
  square avatars/spinners.

**Verification (evidence before "done"):**

- `cd web && npm run types:check && npm run lint && npm run format:check`
  (note: `oxfmt` reformats any pre-Oxc file fully on touch — expect/commit churn).
- `npm run brand:leakage:check` → green.
- `npx playwright test skilllayer-brand.spec.ts` → light-only passes.
- Manual pass (light only, no dark flash): app shell, chat, settings,
  `/app/skills`, login, onboarding, empty states — editorial palette, square
  corners, ink primary buttons, Persian links, fonts loaded.

---

## 12. Open items (resolve at plan/exec)

- Exact paper / ink / graphite / slate / line / status hexes — pull from the
  design project's `tokens/colors.css`.
- Final radii ladder — confirm against `spacing-radii.html` `--r-*`.
- Plum role — keep reserved, or map to kg / highlight surfaces.
- Keep vs strip dead `.dark` blocks (recommend keep).
