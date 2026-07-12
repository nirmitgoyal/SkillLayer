---
status: done
title: Candidate lifecycle self-healing (orphan sweep, RESET, delete-route fixes)
phase: 19
---

## Objective

Candidates can never get permanently stuck. Today 10 of 20 local
`candidate_skills` rows sit at terminal `failed` with a NULL
`generation_run_id` (their generation runs were deleted via the skill-delete
route; FK is `ON DELETE SET NULL`) and nothing can ever bring them back —
re-detection upserts on `cluster_hash` but excludes `status` from the update
set. After this task: orphaned candidates self-heal back to `DETECTED`, an
explicit RESET state-machine transition exists, deleting a skill resurfaces
its suggestion, and the skill-delete route is tenant-scoped.

## Inputs

- Design: `docs/superpowers/specs/2026-06-12-robust-skill-suggestions-design.md`
  (section B is this task; read the investigation summary for context).
- `backend/onyx/skills/trust_packet/candidate_state.py` — state machine;
  `TERMINAL_CANDIDATE_STATUSES` currently makes FAILED unrecoverable.
- `backend/onyx/skills/trust_packet/auto_pr.py` — `reconcile_candidate`
  (returns early when `generation_run_id is None`) and
  `run_auto_pr_cycle_for_tenant` (where the orphan sweep belongs).
- `backend/onyx/db/trust_packet_candidate.py` — add reset/list helpers here;
  no ORM access outside `db/`.
- `backend/onyx/db/trust_packet_skill.py` — `delete_trust_packet_skill`
  deletes projection cache + pilot outcomes + generation runs; must also
  reset linked candidates.
- `backend/onyx/server/features/trust_packet/api.py:546` —
  `delete_trust_packet_skill_route` uses `Depends(get_session)`; switch to
  `get_session_with_current_tenant`.
- Existing tests: `backend/tests/unit/onyx/skills/trust_packet/test_candidate_state.py`,
  `backend/tests/unit/onyx/skills/trust_packet/test_scheduled_detection.py`,
  `backend/tests/unit/onyx/background/celery/tasks/test_trust_packet_detection_task.py`.

## Done

- `candidate_state.py` exposes an explicit RESET operation allowing
  `{FAILED, PENDING_GENERATION, PENDING_PR, OPENED} → DETECTED`; the linear
  `next_candidate_status` ladder is unchanged; invalid resets raise the
  existing invalid-transition OnyxError.
- Auto-PR cycle orphan sweep: candidates in `PENDING_GENERATION`,
  `PENDING_PR`, or `FAILED` whose `generation_run_id` is NULL or resolves to
  no run are reset to `DETECTED` (clearing `generation_run_id`,
  `source_bundle_hash`, `pr_url`). `FAILED` with an intact (failed) run is
  NOT auto-reset. Dismissed candidates are never touched.
- `delete_trust_packet_skill` resets non-dismissed candidates matching the
  deleted `skill_slug` to `DETECTED` in the same transaction.
- `delete_trust_packet_skill_route` uses `get_session_with_current_tenant`.
- TDD: failing tests written first for each behavior above; all unit tests
  in `backend/tests/unit/onyx/skills/trust_packet/`,
  `backend/tests/unit/onyx/server/features/trust_packet/`, and
  `backend/tests/unit/onyx/background/celery/tasks/` pass via
  `uv run pytest <dir> -xv`.
- `uv run ty check` and `uv run ruff check` clean on touched files.
