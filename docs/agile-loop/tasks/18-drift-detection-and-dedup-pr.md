---
status: done
title: Drift Detection and Dedup PR
phase: 18
---

## Objective

*(post-ship)* For each tenant's merged skills, a daily scoped re-detection run
identifies genuinely contradicting new evidence and opens a new draft PR via
the skill-creator pattern — suppressed when an open drift PR already covers
the same evidence (Jaccard >= 0.7). Reviewers see a new draft PR only when a
merged skill's underlying evidence has materially changed; they are not
spammed with duplicates.

The runtime precondition (at least one merged skill exists) gates *activation*,
not implementation — the task itself ships the mechanism plus tests.

## Non-goals

- Do not build a UI for the drift PR — it is a GitHub PR reviewed in GitHub, like the initial PR.
- Do not modify or close the original merged skill's PR — old PRs stay as-is; reviewer history preserved.
- Do not trigger drift detection more than once per 24 hours per skill (cost: ~$0.03/day/skill).

## Inputs

- `.planning/ROADMAP.md` — "Phase 18: Drift Detection and Dedup PR" section.
- Phase 12 Celery beat infrastructure and Phase 13 skill-creator SKILL.md generation + PR creation (queue tasks 12–13; must be merged first).
- `candidate_skills.cluster_hash` column (added in Phase 11).
- D4.4 specification: Jaccard dedup rule, `DRIFT_DETECTED → PENDING_GENERATION → PENDING_PR → OPENED` state machine entry.
- Requirements: DRIFT-01, DRIFT-02 in `.planning/REQUIREMENTS.md`.

## Done

1. For a merged skill whose evidence base has not changed, the daily
   drift-check run produces no new PR.
2. For a merged skill with materially contradicting new evidence (Jaccard < 0.7
   vs any open drift PR), a new draft GitHub PR is opened targeting the same
   skill folder.
3. For new evidence Jaccard >= 0.7 similar to an already-open drift PR, no new
   PR is opened — the suppression event is logged to the existing candidate's
   history.
4. A new state machine entry `DRIFT_DETECTED` feeds into the existing
   `PENDING_GENERATION → PENDING_PR → OPENED` transitions; DB migration adds
   `cluster_hash` to `candidate_skills` if not already present from Phase 11.
5. The drift-check task runs under the correct tenant context; it cannot read
   evidence or candidate state belonging to a different tenant.
6. Each drift-check Celery enqueue has `expires=` set; tasks exceeding their
   internal deadline abort cleanly; each run logs LLM cost + evidence size.
