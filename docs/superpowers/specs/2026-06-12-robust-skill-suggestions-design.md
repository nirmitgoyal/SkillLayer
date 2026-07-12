# Robust Skill Suggestions — Design

**Date:** 2026-06-12
**Status:** Approved
**Driver:** "Suggest Skills" must surface every repeated workflow in approved
indexed evidence. A reviewer reported the "send ten percent discount" workflow
as missing.

## Investigation summary (why skills go missing)

Detection is not the problem — the pipeline buries what it finds. Evidence
from the local DB (20 candidate rows): detection found the discount workflow
twice ("Targeted 10% Discount Eligibility Rule" conf 0.9, "Qualified 10%
Discount Eligibility Rule" conf 0.86). Root causes, in impact order:

1. **No suggestions surface.** `GET /api/trust-packet/skills`
   (`backend/onyx/server/features/trust_packet/api.py:213`) merges projection
   cache + generation runs and never queries `candidate_skills`. There is no
   `GET /candidates` list route. Candidates below the 0.7 auto-PR threshold
   (`TRUST_PACKET_AUTO_PR_CONFIDENCE_THRESHOLD`, `app_configs.py:1490`) stay
   `DETECTED` forever and are invisible — 5 such rows exist locally.
2. **FAILED is a black hole.** `reconcile_candidate`
   (`backend/onyx/skills/trust_packet/auto_pr.py:162`) parks candidates at
   `FAILED` (terminal in `candidate_state.py` —
   `TERMINAL_CANDIDATE_STATUSES`). No retry route exists. Re-detection cannot
   resurrect them: `upsert_candidate_skill`
   (`backend/onyx/db/trust_packet_candidate.py:82`) upserts on `cluster_hash`
   but excludes `status` from the update set. The skill-delete route
   (`api.py:546`) deletes generation runs (FK `ON DELETE SET NULL`) without
   touching candidates — 10 local rows are stuck `failed` with a NULL run.
3. **Coverage caps.** Per channel, detection feeds the LLM only the 40
   most-recently-modified documents (`DEFAULT_DISCOVERY_MAX_DOCUMENTS`,
   `slack_skill_discovery.py:91`), excerpts truncated to 500 chars, with the
   prompt instructed "Candidate limit: 3". Older repeated workflows fall off
   the recency window. The hourly beat and the button run the identical
   shallow pass.

Secondary: the button is fire-and-forget (no SWR `mutate()`, 15s poll), and
near-duplicate candidates are not deduplicated at mining time.

## Design

### A. Deep detection sweep (backend)

- `run_trust_packet_detection` (Celery task, `detection.py:33`) gains a
  `mode` parameter: `"full"` | `"incremental"`. The beat schedule keeps
  enqueueing without a mode → defaults to `incremental`. The
  `POST /trust-packet/detection/run` route accepts an optional Pydantic body
  `{"mode": "full" | "incremental"}` defaulting to `full` — the "Suggest
  Skills" button explicitly requests thoroughness.
- **Full mode:** per channel, paginate ALL indexed documents (existing
  `get_accessible_documents_for_hierarchy_node_paginated` loop) in windows of
  40 docs; run one LLM extraction call per window. New env caps, loudly
  logged when truncation occurs (no silent caps):
  - `TRUST_PACKET_DETECTION_WINDOW_DOCS` (default 40)
  - `TRUST_PACKET_DETECTION_MAX_WINDOWS_PER_CHANNEL` (default 12 → 480 docs)
    The existing 30-minute internal deadline and per-channel error isolation
    stay. The existing 25-channel cap stays.
- **Incremental mode:** time-window filter `[watermark − 1h overlap, now]`
  using the existing `SlackDiscoveryTimeWindow` support. Watermark = UTC
  timestamp of the last successful detection run, stored per tenant in the
  KV store (key `trust_packet_detection_watermark`), written only after a
  run completes without error. No watermark yet → behave like today (single
  recent window), then set the watermark.
- **Prompt upgrades** (in `slack_skill_discovery.py`):
  - Excerpt limit 500 → 1200 chars (match `DEFAULT_SNAPSHOT_EXCERPT_CHAR_LIMIT`).
  - Candidate limit 3 → 5 per window.
  - Inject the titles + slugs of existing non-dismissed candidate rows as an
    "already tracked — do not re-propose" context block (server-derived,
    delimiter-wrapped as untrusted text like the dismissal-feedback prepend).
    This kills "Targeted" vs "Qualified 10% Discount" duplicates at source.
- **Cross-window merge:** before upsert, merge candidates produced by
  different windows of the same channel that share a `skill_slug`: union
  their evidence refs, keep max confidence. Existing
  `_cluster_detected_candidates` evidence-fingerprint dedup still runs.

### B. Lifecycle self-healing (backend)

- **Orphan sweep** in the auto-PR cycle (`run_auto_pr_cycle_for_tenant`):
  a candidate whose status is `PENDING_GENERATION`, `PENDING_PR`, or
  `FAILED` with `generation_run_id IS NULL` (or a run id that no longer
  resolves) is reset to `DETECTED` so it re-enters the funnel next cycle.
  `FAILED` with an intact failed run is NOT auto-reset (avoid infinite
  fail loops) — manual retry only. This heals the 10 currently stuck rows.
- **Skill deletion resurfaces suggestions:** `delete_trust_packet_skill`
  also resets linked candidates (matched by `skill_slug`, not dismissed) to
  `DETECTED`, clearing `generation_run_id`, `source_bundle_hash`, `pr_url`.
  Dismissed candidates stay untouched.
- **State machine:** add an explicit RESET operation in
  `candidate_state.py`: `{FAILED, PENDING_GENERATION, PENDING_PR, OPENED} →
DETECTED`. The linear `next_candidate_status` ladder is unchanged; reset
  is a separate, deliberate transition with its own validation.
- **Fix in passing:** `delete_trust_packet_skill_route` (`api.py:549`) uses
  `Depends(get_session)` — switch to `get_session_with_current_tenant`
  (tenant-isolation bug; every sibling route already uses the scoped helper).

### C. Candidates API (curator/admin gated, OnyxError, db/ helpers only)

- `GET /trust-packet/candidates` — list candidates for the reviewer surface.
  Default excludes dismissed; `include_dismissed=true` query param includes
  them. Every status included. Ordered `detected_at DESC`. Response items
  (new Pydantic model, e.g. `TrustPacketCandidateIndexItem`): id, title,
  skill_slug, skill_summary, confidence, status, readiness status (reuse the
  existing `candidate_projection.py` mapping), evidence count, channel_name,
  detected_at, pr_url, dismissed flag.
- `POST /trust-packet/candidates/{candidate_id}/generate` — manual promote:
  - `DETECTED` / `DRIFT_DETECTED` (any confidence): bridge via the existing
    `bridge_candidate_to_generation` and advance to `PENDING_GENERATION`.
  - `FAILED`: RESET to `DETECTED`, then bridge immediately (retry).
  - `PENDING_*` / `OPENED` / dismissed: reject with an appropriate
    `OnyxError` code (already in flight / done / dismissed).
- Dismiss route: reuse the existing dismissal endpoint if present; add one
  matching the existing dismissal-reason taxonomy if not.
- All listing/reset queries live in `backend/onyx/db/trust_packet_candidate.py`.

### D. Suggestions UI (`/app/skills` — reviewer surface ONLY)

- New "Suggestions" section on `SkilllayerSkillsPage` listing candidates
  from the new endpoint (SWR, same 15s `refreshInterval` config): title,
  summary, confidence, `StatusPill` (existing readiness mapping), evidence
  count, channel. Row actions: **Generate** (detected, any confidence),
  **Retry** (failed), **Dismiss** (existing taxonomy). Rows link to the
  existing `/app/skills/candidates/[id]` detail page.
- "Suggest Skills" button: send `{"mode": "full"}`, then `mutate()` the
  candidates + skills SWR keys and show a scanning toast (replaces
  fire-and-forget).
- No approval, import, runtime activation, sandbox push, or execution
  affordances — reviewer surface constraints are unchanged.
- Run `cd web && npm run brand:leakage:check` (protected surface).

**Analytics events (DX review T10 — define now, emit at the parent during the
T16 swap so the presentational scaffolds stay pure).** Without these the
"users saw nothing" failure mode is undetectable and the /devex-review TTHW
boomerang has nothing to measure:

- `suggest_skills.floor_rendered` — `{ business_types, total, by_state: {grounded, display_only, grounding, stale, failed, already_generated, skeleton} }` (emit once per compose; the state histogram is the early warning that a floor is all-skeleton/display-only).
- `suggest_skills.generate_click` — `{ slug, candidate_id, evidence_strength }`.
- `suggest_skills.retry_click` — `{ slug, candidate_id }` (failed → retry).
- `suggest_skills.reground_click` — `{ slug, candidate_id }`.
- `suggest_skills.hide` — `{ slug, reason: "manual" }`.
- `suggest_skills.business_type_saved` — `{ business_types }`.
- `suggest_skills.compose_error` — `{ recoverable }` (pairs with the new `SuggestionFloor.compose_error`).

### E. Tests

TDD throughout. Coverage expected for: windowing + cross-window merge,
watermark read/write + incremental time-window derivation, orphan sweep,
RESET transition validation, skill-delete candidate reset, both new routes
(RBAC + status handling), and UI component tests for the suggestions section.
Extend the existing test files
(`backend/tests/unit/onyx/skills/trust_packet/`, route tests under
`backend/tests/unit/onyx/server/features/trust_packet/`).

## Out of scope (YAGNI)

Embedding-based clustering, occurrence-count ranking, live progress
streaming for detection runs, LLM-based title dedup of historical rows.

## Execution

Four agile-loop tasks, one PR each, sequential:
19 lifecycle self-healing → 20 deep sweep → 21 candidates API → 22 UI.
