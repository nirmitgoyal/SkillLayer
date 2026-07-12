---
status: done
title: Candidate Read-Path and Review Screen
phase: 14
---

## Objective

A reviewer can navigate to `/app/skills/candidates/[id]` and see the full
candidate detail — summary, cited claims, generated tests, runtime overlap, and
status — rendered inside the existing `/app/skills` app shell, with the
"View draft PR" link enabled only when the candidate is `OPENED`. The screen
performs no approval, import, or activation — it is a read-only reviewer
surface.

## Non-goals

- Do not build the source-cite popover (signed-token preview) — that is Phase 15.
- Do not build the dismiss dialog or dismiss-reason taxonomy — that is Phase 15.
- Do not build the playground route — that is Phase 16 (post-ship).
- Do not allow any in-app approval, import, runtime activation, credential dispatch, or sandbox push.
- Do not add an index-level candidates list page in this phase.

## Inputs

- `.planning/ROADMAP.md` — "Phase 14: Candidate Read-Path and Review Screen" section.
- Phase 13 candidate store and projection data (queue task 13; must be merged first).
- Existing `/app/skills` Next.js shell (`AppSidebar`, `SettingsLayouts`, `StatusPill`, `status.ts`).
- `HANDOFF-candidate-review.md` component map (§2–§11, §17, §19).
- `variant-C-in-app-shell.png` and `variant-C-edge-states.png` approved mockups.
- Phase 9 (v2.0) `skilllayer-theme.css` tokens.
- Requirements: REVIEW-01, REVIEW-03, REVIEW-05 in `.planning/REQUIREMENTS.md`.

## Done

1. A reviewer can navigate to `/app/skills/candidates/[id]` and see the
   candidate summary, behavior block with inline source-cite chips (chips are
   placeholders for the Phase 15 popover), test results, runtime overlap link,
   and cost — backed by a `CandidateProjection` GET API returning
   `name, status, blockers[], source_snapshot_hash, run_id, last_refreshed,
   behavior_md, sources[], tests, runtime, cost, conflicts[]` (source preview
   body NOT embedded).
2. "View draft PR" opens the GitHub draft PR in a new tab when the candidate is
   `OPENED` (external-link icon, secondary prominence); the button is absent
   for any other status — no dead links.
3. All five required statuses (READY, BLOCKED, STALE, DRAFT, VALIDATION_FAILED)
   are visually distinguishable in the first 5 seconds; STALE shows a neutral
   informational `CandidateBanner` with a "Re-run detection" recovery action —
   no stale-confirm dialog (per §19 eng-review reconciliation). All 10
   candidate statuses render correctly per the `status.ts` map.
4. The screen never renders any client-supplied Slack or Notion metadata.
5. RuntimeComparison shows an informational `View existing skill` GitHub link
   only — no in-product adopt or side-by-side flow. First-run trust scaffolding
   (DR3): dismissible one-liner explainers per signal cluster on first visit;
   hover definitions thereafter (per §15 of handoff).
6. `cd web && npm run brand:leakage:check` passes.
