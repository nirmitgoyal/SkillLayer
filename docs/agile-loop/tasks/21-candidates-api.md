---
status: done
title: Candidates list + manual generate API (the missing suggestions read/act path)
phase: 21
---

## Objective

The reviewer surface can finally SEE and ACT on every mined candidate. Today
no list endpoint exists — `GET /trust-packet/skills` only shows
generation-run-stage skills, so below-threshold (`confidence < 0.7`)
candidates and failed ones are invisible. Add a candidates list endpoint and
a manual generate/retry endpoint so any detected candidate can be promoted
regardless of the auto-PR confidence threshold, and failed ones can be
retried.

## Inputs

- Design: `docs/superpowers/specs/2026-06-12-robust-skill-suggestions-design.md`
  (section C is this task).
- Depends on task 19 (RESET transition + db reset helper) — merged already
  when this task runs.
- `backend/onyx/server/features/trust_packet/api.py` — existing routes:
  single-candidate `GET /candidates/{candidate_id}` (~line 351), skills list
  (~line 213), detection run (~line 563). Follow their auth
  (`current_curator_or_admin_user`), session
  (`get_session_with_current_tenant`), and OnyxError conventions.
- `backend/onyx/skills/trust_packet/candidate_projection.py` — existing
  candidate→readiness-status mapping to reuse for list items.
- `backend/onyx/db/trust_packet_candidate.py` — add the list query helper
  here (all statuses, dismissed excluded by default, `detected_at DESC`).
- `backend/onyx/skills/trust_packet/auto_pr.py` —
  `bridge_candidate_to_generation` is the existing server-side re-resolve +
  generation-run + enqueue path; the manual generate endpoint reuses it
  (never trust client-supplied candidate metadata — server re-resolves).
- Dismissal: check for an existing dismiss endpoint/helpers (dismissal
  columns + reason taxonomy live on `CandidateSkill`;
  `backend/onyx/skills/trust_packet/dismissal_feedback.py` consumes them).
  Reuse if present; add a dismiss route only if missing.
- Existing route tests:
  `backend/tests/unit/onyx/server/features/trust_packet/` (e.g.
  `test_detection_run_api.py`) for patterns.

## Done

- `GET /api/trust-packet/candidates` returns all candidate rows (every
  status) as a new Pydantic list-item model (id, title, skill_slug,
  skill_summary, confidence, status, readiness status via the existing
  projection mapping, evidence count, channel_name, detected_at, pr_url,
  dismissed flag); dismissed rows excluded unless `include_dismissed=true`;
  ordered `detected_at DESC`; gated by `current_curator_or_admin_user`.
- `POST /api/trust-packet/candidates/{candidate_id}/generate`:
  - `DETECTED`/`DRIFT_DETECTED` (any confidence) → bridges via
    `bridge_candidate_to_generation`, advances to `PENDING_GENERATION`,
    returns the generation run id.
  - `FAILED` → RESET to `DETECTED` (task 19 transition), then bridges in the
    same request.
  - `PENDING_GENERATION`/`PENDING_PR`/`OPENED`/dismissed → OnyxError with an
    appropriate existing (or newly enum-added) error code; no ad-hoc codes,
    no `HTTPException`.
- A dismiss path exists (pre-existing route reused, or new route matching
  the existing reason taxonomy) and is exercised by a test.
- No ORM access outside `backend/onyx/db/`; request/response bodies are
  Pydantic models.
- TDD: failing route tests first (list shape + dismissed filtering + RBAC,
  generate per-status matrix including the FAILED retry path). All tests in
  `backend/tests/unit/onyx/server/features/trust_packet/` and
  `backend/tests/unit/onyx/skills/trust_packet/` pass via
  `uv run pytest <dir> -xv`; `uv run ty check` + `uv run ruff check` clean.
