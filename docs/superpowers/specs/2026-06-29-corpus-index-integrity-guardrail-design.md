# Corpus/Index Integrity Guardrail — Design

**Date:** 2026-06-29
**Status:** Approved (brainstorm) — pending implementation plan
**Scope:** Durable code guardrail only. Prod data recovery (re-index/re-seed) is handled separately by the operator and is explicitly **out of scope** here.

## Background — the incident this prevents

`refund_eligibility` would not generate in prod (tenant `tenant_18fa5d60`, user `cristian@skilllayer.tech`). Root cause traced to a **silently orphaned document corpus**:

- Prod is **OpenSearch-only** (`ONYX_DISABLE_VESPA=true`, `ENABLE_OPENSEARCH_INDEXING_FOR_ONYX=true`, backend = Bonsai). No Vespa instance exists.
- The Vespa→OpenSearch cutover was **destructive**: Vespa was torn down and retrieval flipped to OpenSearch **without the existing corpus ever landing in OpenSearch**.
- Result: 219 documents carry `chunk_count > 0` in Postgres but **0 chunks in OpenSearch** (chunk content/embeddings live only in the index, never Postgres — so the old chunks are gone).
- **Nothing detected the divergence.** Discovery, search, and chat all silently returned empty for the orphaned docs. The Trust-Packet detection sweep mined 0 candidates → the demo `refund_eligibility` skill never generated. The only signal was a buried `ChunkCountZeroError` storm in the `light` worker's `document_index_metadata_sync_task`, logged as `retryable_exception` (infinite silent retry).

This went unnoticed for ~15 days. The guardrail's job: make "active index is missing a corpus Postgres claims to have" **impossible to miss**.

With the no-Vespa fact established, the earlier "config contradiction" framing is superseded: `ONYX_DISABLE_VESPA=true` and the migration beat being gated off are **correct** for an OpenSearch-only deploy. The real root cause is the absence of any integrity check between the Postgres corpus and the active index.

## Goal

A proactive, per-tenant monitor that compares the Postgres corpus against the active search index and emits a loud, high-signal alarm when the index is missing the corpus. **Alert-only** — it surfaces the problem; it does not block retrieval or auto-remediate.

## Non-goals

- Recovering / re-indexing the current prod data (operator handles separately).
- Blocking retrieval, blocking the cutover, or auto-triggering re-index (deliberately out — keep blast radius zero).
- A Vespa implementation of the count (prod is OpenSearch-only; deferred behind a `# ponytail:` marker).
- An operator/admin UI surface (logs + telemetry only; deferred).
- Fixing the `ChunkCountZeroError` infinite-retry storm (separate; Approach B was considered and not chosen).

## Architecture

New per-tenant Celery beat task `monitor_corpus_index_integrity` in
`backend/onyx/background/celery/tasks/monitoring/tasks.py`, fanned out by the
`DynamicTenantScheduler` exactly like the existing `monitor_background_processes`
(tenant id injected via task context, not arg).

- **Worker / queue:** `monitoring` worker, `monitoring` queue.
- **Cadence:** hourly (slow-changing condition; one cheap Postgres count + one
  index count per tenant per cycle). New `BEAT_` entry in
  `beat_schedule.py` with an explicit `expires`.
- **Gating:** skipped when `DISABLE_VECTOR_DB` is true (no index to check).
- **Action level:** alert-only.

## The check

Compare **expected vs actual at chunk granularity** against the **active** index —
the primary index of `get_default_document_index(...)`, i.e. the one retrieval
actually reads. Counting the active/primary index means an in-progress reindex
(which fills a _secondary_ index before the swap) never produces a false alarm.

- `expected = SELECT COALESCE(SUM(chunk_count), 0) FROM document` — per-tenant
  (tenant schema via `get_session_with_current_tenant()`), cheap.
- `actual = ` OpenSearch chunk `_count` for the tenant, using the same tenant
  predicate retrieval uses (`_tenant_state`).

### Alarm condition (deliberately strict — high signal)

Alarm when **all** hold:

1. `expected >= FLOOR` (default **10**) — ignore tiny/empty tenants where normal
   indexing lag swings the ratio wildly.
2. the index count call **succeeded** (see false-alarm guards) —
3. `actual < expected * LOW_RATIO` (default **0.01**) — i.e. the index holds
   essentially none of the chunks the corpus claims.

This precisely matches the incident (`expected=242, actual=0`) and will not trip
on routine indexing lag, per-doc chunk drift, or deletion lag.

### Decision is a pure function (the testable seam)

```
def is_corpus_index_divergent(
    expected_chunks: int,
    actual_chunks: int,
    count_succeeded: bool,
    floor: int,
    low_ratio: float,
) -> bool:
    if not count_succeeded:
        return False
    if expected_chunks < floor:
        return False
    return actual_chunks < expected_chunks * low_ratio
```

The task wires Postgres + index counts into this function; the function holds all
the logic and is unit-tested without mocks.

### False-alarm guards (baked in)

- **Index count errors** (OpenSearch transient / unreachable) → log WARN, return
  `count_succeeded=False`, **do not alarm**. Only a _successful_ near-zero count
  alarms. This removes any need for a persisted debounce counter.
- **`expected == 0`** (empty / brand-new tenant) → skip silently (falls out via
  the FLOOR check).
- **Active backend is Vespa** (not prod, but the codebase supports it) → skip
  with a debug log. `# ponytail:` add a Vespa count only if a Vespa deployment
  needs the guardrail.

## Surfacing

- **Every cycle:** `optional_telemetry(...)` gauge with `expected_chunks`,
  `actual_chunks`, `ratio`, `tenant_id`, `index_name` — gives a dashboard trend
  even when healthy (mirrors existing monitoring-task telemetry).
- **On alarm:** `task_logger.error(
  "corpus_index_integrity_divergence tenant=%s expected=%s actual=%s ratio=%.4f index=%s", ...)`
  — structured, greppable, lands in the same ERROR + telemetry stream the team
  already watches.
- No new operator UI. `# ponytail:` add a health-banner surface only if these
  alerts are missed in practice.

## Index-count helper

- Add a `count_chunks(...)` method on the OpenSearch index/client
  (`backend/onyx/document_index/opensearch/`) using opensearch-py's `_count`
  API with the tenant term filter (same predicate as retrieval). O(1)-ish.
- The monitor obtains the active index from `get_default_document_index(...)`
  and **capability-checks** it: `getattr(active_index, "count_chunks", None)`.
  Present (OpenSearch) → call it; absent (Vespa) → skip.
- `# ponytail:` no new `DocumentIndex` interface method and no Vespa
  implementation until a second backend actually needs the guardrail — avoids
  forcing a Vespa count nobody uses.

## Config knobs (`backend/onyx/configs/app_configs.py`)

- `CORPUS_INDEX_INTEGRITY_FLOOR` — int, default `10`.
- `CORPUS_INDEX_INTEGRITY_LOW_RATIO` — float, default `0.01`.
- Cadence + `expires` live in the `beat_schedule.py` entry.
- Enablement is implicit: beat present + `DISABLE_VECTOR_DB` false.

## Testing

- **Unit (required, the one runnable check):**
  `backend/tests/unit/onyx/background/` — assert-based test of
  `is_corpus_index_divergent` covering:
  - healthy `(242, 240, ok)` → `False`
  - catastrophic `(242, 0, ok)` → `True`
  - count-errored `(242, 0, not_ok)` → `False`
  - empty `(0, 0, ok)` → `False`
  - below-floor `(5, 0, ok)` → `False`
  - partial `(242, 120, ok)` → `False`
- **Integration (optional, noted only):** seed Postgres docs with `chunk_count`
  against an empty index, run the task, assert the ERROR log + telemetry fire.

## Files touched (estimate)

- `backend/onyx/background/celery/tasks/monitoring/tasks.py` — new task +
  pure decision function (or decision fn in a small sibling module).
- `backend/onyx/background/celery/tasks/beat_schedule.py` — new `BEAT_` entry.
- `backend/onyx/document_index/opensearch/` (index + client) — `count_chunks`.
- `backend/onyx/configs/app_configs.py` — two config knobs.
- `backend/tests/unit/onyx/background/` — unit test.

Scope: ~1 beat task + 1 count helper + 2 config knobs + 1 pure decision fn + 1
unit test. Alert-only, false-alarm-guarded, OpenSearch-scoped.

## Effect if it had existed

The orphaned corpus would have thrown a loud per-tenant
`corpus_index_integrity_divergence` ERROR + telemetry within the hour — instead
of silently starving discovery (and search, and chat) for 15 days.
