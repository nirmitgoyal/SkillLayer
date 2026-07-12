# Evidence-strength auto-PR gate + same-slug retention prune (T7 / T8)

Date: 2026-06-21
Authoritative source: `~/.gstack/projects/skilllayer-onyx/nirmit-main-design-20260620-200044.md`
(T7 ~line 537, T8 ~line 541; decision 4 / step 6; code-quality finding 5).

## Problem

1. **T7.** The auto-PR gate fires on `CandidateSkill.confidence` — an **LLM
   self-reported** float (`raw_candidate.confidence`, `slack_skill_discovery.py`).
   The `0.7` `TRUST_PACKET_AUTO_PR_CONFIDENCE_THRESHOLD` predates catalog-fill.
   Decision 4 wants a **deterministic** `evidence_strength()` (distinct evidence
   docs / recurrence / recency) gating auto-PR only, with the threshold
   recalibrated to that scale. No `evidence_strength()` exists today (grep: zero).

2. **T8.** Catalog-fill re-mines the **same slug every sweep** (anti-re-propose
   suppressed for catalog slugs, decision 5). Drifting evidence → a new
   `cluster_hash` → a **new row per slug per sweep** → unbounded per-slug growth.
   Read-time reduce (T3, merged in #248) hides it from the UI but does not bound
   storage. No prune of superseded same-slug rows exists.

## T7 — deterministic evidence-strength gate

### `evidence_strength()` (pure, in `candidate_state.py`)

Lives beside `is_high_confidence`. No DB, no LLM, no clock — deterministic.

```python
def evidence_strength(*, distinct_evidence_docs: int, recurrence: int) -> float:
    docs = max(distinct_evidence_docs, 1)      # schema guarantees >= 1
    recur = max(recurrence, 1)                  # >= 1 member
    denom = 1.0 + 0.5 * (docs - 1) + 0.25 * (recur - 1)
    return 1.0 - 1.0 / denom                    # 0.0 .. < 1.0, monotonic
```

- `distinct_evidence_docs` = count of distinct `document_id` in `evidence_refs`.
- `recurrence` = `len(member_candidate_ids)` (raw candidates merged across
  windows/channels).
- Weights `W_DOCS = 0.5`, `W_RECUR = 0.25` as module constants.

Sample scale:

| docs | recur | strength | gate @ 0.4 |
| ---- | ----- | -------- | ---------- |
| 1    | 1     | 0.00     | skip       |
| 2    | 1     | 0.33     | skip       |
| 2    | 2     | 0.43     | open PR    |
| 3    | 1     | 0.50     | open PR    |

**Recency** (decision 4 lists it) is **deliberately excluded from the gate**: a
clock term makes the gate time-dependent and could starve an old-but-strong
candidate from ever auto-opening. Documented as a conscious deviation in the
docstring. Breadth + recurrence are both monotonic and already stored.

### Wiring (`auto_pr.py`)

A small pure helper `candidate_evidence_strength(candidate) -> float` derives the
two signals from a `CandidateSkill` row and calls `evidence_strength()`. The
DETECTED gate switches from `is_high_confidence(candidate.confidence, ...)` to
`evidence_strength >= threshold`. LLM `confidence` stays on the row for
display/projection — it just no longer gates. `auto_pr.py` stays Celery-free.

### Config (`app_configs.py`)

Rename → `TRUST_PACKET_AUTO_PR_EVIDENCE_STRENGTH_THRESHOLD`, default **`0.4`**,
inclusive `>=`. Read the **new env var** with the **old name as fallback** so an
existing deployment override does not silently flip semantics. The detection
celery task (`tasks/trust_packet_generation/detection.py`) passes the renamed
constant.

### Verify

Boundary test: a candidate whose signals produce exactly `0.4` passes; just-below
fails. Plus a unit table over the formula and a config-shape test (still a
unit-interval float).

## T8 — same-slug retention prune

### DB helper (`db/trust_packet_candidate.py`)

```python
def prune_superseded_candidate_skills(
    db_session: Session, *, keep_per_slug: int
) -> int
```

- **Prunable only**: `status == DETECTED` AND `dismissed_at IS NULL` AND
  `generation_run_id IS NULL`. **Excludes** DRIFT_DETECTED (may be a live drift
  candidate), PENDING_GENERATION / PENDING_PR / OPENED (in-flight or published),
  FAILED, and any dismissed row — per the `upsert_candidate_skill` warning that
  writers must NOT auto-delete legacy/drift rows.
- Group prunable rows by `skill_slug`; rank by
  `(evidence_strength desc, detected_at desc)`; keep top `keep_per_slug`; delete
  the rest by id. Returns the deleted count. Does not commit (caller commits).
- Strength is computed in Python via the T7 helper (loads candidate rows, ranks,
  deletes) — keeps the ranking identical to the gate and avoids SQL duplication.

### Celery task + schedule

New `tasks/trust_packet_generation/retention.py`: a `@shared_task`
(`prune_trust_packet_candidates`) that opens
`get_session_with_current_tenant()`, calls the helper with
`TRUST_PACKET_CANDIDATE_RETENTION_PER_SLUG` (default **3**), commits, logs the
deleted count. Beat entry in `beat_schedule.py` (daily cadence, explicit
`expires`), default queue. Tenant id arrives via context (DynamicTenantScheduler
fanout), not as an arg.

### Verify

Insert `N` drifting same-slug DETECTED rows → prune `keep_per_slug=3` → exactly 3
remain (the 3 strongest). In-flight / dismissed / drift / opened same-slug rows
are untouched.

## Out of scope / notes

- No `evidence_strength()` change to the miner (`slack_skill_discovery.py`): the
  signals are derived at gate/prune time from the already-stored row.
- No schema migration: `evidence_refs`, `member_candidate_ids`,
  `generation_run_id`, `dismissed_at`, `status` all already exist.
- EE overlay: none for `auto_pr` / `trust_packet_candidate` / these tasks
  (confirmed: no `backend/ee/onyx/skills/trust_packet/`, no EE refs).

## Tests

`uv run pytest backend/tests/unit/onyx/skills/trust_packet -xv`
(`test_auto_pr.py`, `test_auto_pr_config.py`, new candidate-state + prune tests),
`uv run ty check`, `uv run ruff check --fix && uv run ruff format`.
