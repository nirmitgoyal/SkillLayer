# Editorial Re-skin — Slice C (cheap subset): highlight tokens + craft `dark:` cleanup

**Date:** 2026-06-27
**Status:** Design — pending user review → implementation plan
**Parent spec:** `2026-06-27-editorial-reskin-design.md` (§4b, §7, §10)

---

## 1. Goal & scope

Slice C in the parent spec (§10) is a large basket of Opal component-internal
rewrites — drawn 1px rules, eyebrow labels, serif numerals, Bauhaus motifs,
editorial tiles/panels, square size-variants, IllustrationContent empty states.
The parent spec gates it explicitly (§1): _"Ship A, measure, then decide if
Slice C earns its cost."_

**This slice takes only the cheap, high-ROI items from that basket** — the ones
reachable through the existing token seam or by pure deletion, **without** any
Opal component rewrite. The expensive component-internal track is deferred (see
§6).

Two items:

1. **Dead `dark:` cleanup in craft** — hygiene (parent §7, §10).
2. **`--highlight-*` editorial repoint** — the deferred token tuning (parent §4b).

Honest payoff: item 1 is pure dead-code hygiene (zero visual change under
`forcedTheme="light"`); item 2 is the only _visible_ gain (kills off-brand Opal
neon in search-match / text-selection / active / accent highlights). This is
**one small PR**, not a large slice.

### Decisions locked (from brainstorming)

- **Drop the `titleFont` fold-back** (folding the B-rest skills-hero dup back
  into `SettingsLayouts.Header`). It requires threading a `titleFont` override
  through Opal `Content` → `ContentXl` (title font is computed from an internal
  `config`; no override prop exists) — an Opal component-internal change, out of
  scope here. The B-rest dup works and only forgoes a scroll-shadow on one
  screen. Revisit in full Slice C.
- **Skip `--code-*` syntax tuning.** keyword/string/number/definition colors are
  conventional and legible on cream paper; retuning risks legibility for little
  brand gain. (Parent §4b marks it optional.)

---

## 2. Item 1 — dead `dark:` cleanup in craft

`web/src/app/craft/` carries 27 `dark:` modifiers across 5 files. Under
`forcedTheme="light"` (Slice A) the `.dark` class never mounts, so every `dark:`
variant is **dead** — it never renders. They also violate the `web/CLAUDE.md`
no-`dark:` rule (the one allowed exception, `createLogoIcon`, is not present in
these files — all 27 are plain color overrides).

| File                                                               | `dark:` count |
| ------------------------------------------------------------------ | ------------- |
| `web/src/app/craft/components/DiffView.tsx`                        | 9             |
| `web/src/app/craft/onboarding/components/BuildOnboardingModal.tsx` | 11            |
| `web/src/app/craft/onboarding/components/NoLlmProvidersModal.tsx`  | 3             |
| `web/src/app/craft/components/RawOutputBlock.tsx`                  | 2             |
| `web/src/app/craft/components/ToggleWarningModal.tsx`              | 2             |

**Mechanism: delete the `dark:` tokens only. No renames, no other edits.**
Every remaining (light) class resolves correct under light mode — verified:

- `bg-black dark:bg-white text-white dark:text-black` → `bg-black text-white`
  (black button, white label — correct).
- `text-text-light-05 dark:text-text-dark-05` → `text-text-light-05`.
  **Keep `text-text-light-05`** — it resolves to `--text-light-05` = `grey-00`
  (near-white), correct on the black button. **Do NOT** "modernize" it to
  `text-text-05` — that resolves to near-black under light mode and would be
  invisible on the black button.
- `bg-[#fafafa] dark:bg-[#151617]` → `bg-[#fafafa]` (light surface — correct).
- `text-green-600 dark:text-green-400` → `text-green-600` (correct).

### Explicit non-goals (item 1)

These files also break two _other_ `web/CLAUDE.md` color rules — hardcoded hex
(`bg-[#fafafa]`, `border-[#e5e5e5]`) and standard Tailwind colors
(`text-green-600`, `bg-red-100`, raw `bg-black`/`text-white`). **Do not fix
them here.** They are pre-existing debt, not introduced by the re-skin, and
converting them changes _rendered_ colors (cream-paper token vs `#fafafa`, moss
vs `green-600`) — a visual change that belongs to the full Slice C
component-restyle track. Flag, don't touch.

---

## 3. Item 2 — `--highlight-*` editorial repoint

The four `--highlight-*` semantic tokens are defined in `colors.css` (the
untouched primitives layer) and fall back to **Opal neon** — off-brand on the
editorial palette (parent §4b flags exactly this):

| Token                   | Current (`colors.css`) | Editorial target                                          |
| ----------------------- | ---------------------- | --------------------------------------------------------- |
| `--highlight-match`     | `neon-yellow-a30`      | mustard, ~30% alpha                                       |
| `--highlight-selection` | `neon-sky-a30`         | persian blue, ~30% alpha                                  |
| `--highlight-active`    | `neon-amber-a60`       | mustard, ~60% alpha                                       |
| `--highlight-accent`    | `neon-magenta-a60`     | **plum**, ~60% alpha — homes the Slice-A "reserved" color |

**Mechanism:** add four overrides in the `:root` block of
`web/src/app/css/skilllayer-theme.css` (the brand-override seam — **not**
`colors.css`, which stays untouched per parent §2), derived via `color-mix`
from the editorial bases that Slice A already defined
(`--skilllayer-amber #e2b23b`, `--skilllayer-cyan #1f3fb0`,
`--skilllayer-plum #6b2e5b`). No new hexes, no `DesignSync` dependency.

```css
/* Editorial highlight tokens — repoint off-brand Opal neon (Slice C) */
--highlight-match: color-mix(in srgb, var(--skilllayer-amber) 30%, transparent);
--highlight-selection: color-mix(
  in srgb,
  var(--skilllayer-cyan) 30%,
  transparent
);
--highlight-active: color-mix(
  in srgb,
  var(--skilllayer-amber) 60%,
  transparent
);
--highlight-accent: color-mix(in srgb, var(--skilllayer-plum) 60%, transparent);
```

Alphas mirror the originals (30/30/60/60). **Tunable knob:** confirm on cream
paper at exec — mustard at 60% can read muddy; drop `--highlight-active` toward
50% if the visual check shows it. (parent §11 surface-mix tuning note.)

These four blocks are the only override; `--code-*` is intentionally left on its
`colors.css` defaults (see §1 decision).

---

## 4. Verification

- `cd web && npm run types:check && npm run lint && npm run format:check`
  (`oxfmt` reformats any pre-Oxc file fully on touch — commit the churn for
  files this slice touches; do not fix the inherited red baseline).
- `npm run brand:leakage:check` → green (no protected-chrome paths touched, but
  confirm).
- **New e2e assertion:** in `web/tests/e2e/skilllayer-brand.spec.ts`, mirror the
  existing `--theme-primary-05` computed-color assertion — read
  `getComputedStyle(:root)` `--highlight-accent` and assert it resolves to a
  plum rgb, not the old neon-magenta. (CI-gated; do not hand-generate macOS
  visual baselines.)
- **Manual (light only):** confirm a search match, a text selection, and an
  active-highlight render in editorial tones (no neon); confirm craft DiffView /
  modals look unchanged (item 1 is dead-code removal — pixels must not move).

This slice's logic is a color path; the e2e `--highlight-accent` assertion is
the runnable check.

---

## 5. File-by-file change list

1. `web/src/app/craft/components/DiffView.tsx` — delete 9 `dark:` tokens.
2. `web/src/app/craft/onboarding/components/BuildOnboardingModal.tsx` — delete 11.
3. `web/src/app/craft/onboarding/components/NoLlmProvidersModal.tsx` — delete 3.
4. `web/src/app/craft/components/RawOutputBlock.tsx` — delete 2.
5. `web/src/app/craft/components/ToggleWarningModal.tsx` — delete 2.
6. `web/src/app/css/skilllayer-theme.css` — add 4 `--highlight-*` overrides.
7. `web/tests/e2e/skilllayer-brand.spec.ts` — add `--highlight-accent` assertion.
8. `CHANGELOG.md` — Slice C (cheap subset) entry.

---

## 6. Out of scope — deferred to full Slice C

- `titleFont` override on `Content`/`ContentXl` + folding back the B-rest
  skills-hero dup (`SkilllayerSkillsPage.tsx`).
- Converting the craft hardcoded-hex / standard-Tailwind color debt to editorial
  tokens.
- `--code-*` syntax-color editorial tuning.
- All parent §10 component internals: 1px ink rules, eyebrow labels, serif
  numerals, Bauhaus motifs, SourceTile/CodePanel editorial surfaces,
  size-semantic square variants, IllustrationContent empty states.
- Marketing site (parent §10 Slice D).

---

## 7. Risks

- **`--highlight-*` may be barely consumed.** If the app renders few search
  matches / code highlights, item 2's visible payoff is small. Confirm the
  tokens are actually consumed by a visible surface at plan/exec; if not, item 2
  is closer to hygiene than visible win (still cheap, still correct).
- **color-mix serialization in the e2e assertion.** Computed `color-mix` values
  serialize per-browser; mirror the existing `--theme-primary-05` matcher rather
  than asserting an exact string.
- **Item 1 is pixel-neutral by design.** If any craft pixel moves after deleting
  a `dark:` token, a remaining class was wrong — investigate, don't paper over.
