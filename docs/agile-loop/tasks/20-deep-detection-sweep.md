---
status: done
title: Deep detection sweep (full/incremental modes, windowed mining, prompt upgrades)
phase: 20
---

## Objective

"Suggest Skills" mines the ENTIRE corpus, not the 40 most-recent documents
per channel. The detection task gains `full` and `incremental` modes: the
button triggers a full windowed sweep over all indexed channel documents;
the hourly beat runs a cheap incremental pass over only documents newer than
a per-tenant watermark. Prompt quality rises (longer excerpts, higher
candidate limit, known-candidates dedup context) and candidates found in
different windows of the same channel are merged before upsert.

## Inputs

- Design: `docs/superpowers/specs/2026-06-12-robust-skill-suggestions-design.md`
  (section A is this task).
- `backend/onyx/skills/trust_packet/slack_skill_discovery.py` — constants
  `DEFAULT_DISCOVERY_MAX_DOCUMENTS = 40`, `DEFAULT_DISCOVERY_CANDIDATE_LIMIT
= 3`, `DEFAULT_DISCOVERY_EXCERPT_CHAR_LIMIT = 500` (~line 91); document
  loading `_load_channel_documents`; prompt assembly
  `_discover_candidates_from_evidence` (~line 694); cluster dedup
  `_cluster_detected_candidates`. `SlackDiscoveryTimeWindow` already supports
  start/end bounds.
- `backend/onyx/skills/trust_packet/scheduled_detection.py` —
  `run_scheduled_detection_for_tenant`; 30-min internal deadline and
  25-channel cap stay.
- `backend/onyx/background/celery/tasks/skills/detection.py` (task
  `run_trust_packet_detection`, ~line 33) and the enqueue helper in
  `backend/onyx/background/celery/tasks/skills/tasks.py`
  (`enqueue_trust_packet_detection`, ~line 416) — plumb `mode` through.
- `backend/onyx/server/features/trust_packet/api.py:563` —
  `POST /detection/run` route: accept optional Pydantic body
  `{"mode": "full"|"incremental"}`, default `full`.
- Beat schedule entry `check-for-trust-packet-detection` in
  `backend/onyx/background/celery/tasks/beat_schedule.py` (~line 210) — no
  mode arg → task defaults to `incremental`.
- KV store pattern for the watermark: see existing
  `onyx.key_value_store.factory.get_kv_store()` usages (tenant-aware).
- Config pattern for new env vars: `TRUST_PACKET_DETECTION_MAX_CHANNELS` in
  `backend/onyx/configs/app_configs.py` (~line 1483).
- Existing tests:
  `backend/tests/unit/onyx/skills/trust_packet/test_multi_source_detection.py`,
  `test_scheduled_detection.py`,
  `backend/tests/unit/onyx/server/features/trust_packet/test_detection_run_api.py`.

## Done

- Detection task signature accepts `mode` (`"full"`|`"incremental"`),
  default `incremental`; the route passes `full` by default and validates
  the body with a Pydantic model; the beat path stays incremental.
- Full mode: per channel, ALL accessible indexed documents are paginated
  into windows of `TRUST_PACKET_DETECTION_WINDOW_DOCS` (env, default 40),
  one LLM extraction per window, capped at
  `TRUST_PACKET_DETECTION_MAX_WINDOWS_PER_CHANNEL` (env, default 12) with a
  WARNING log naming the channel and how many documents were skipped when
  the cap truncates. Per-channel error isolation and the 30-min deadline
  still hold across windows.
- Incremental mode: documents filtered to `[watermark − 1h, now]`; the
  watermark (per-tenant, KV key `trust_packet_detection_watermark`) is
  written only after a successful run; first run without a watermark behaves
  like the current single-window pass.
- Prompt: excerpts bounded at 1200 chars; candidate limit 5 per window;
  existing non-dismissed candidate titles+slugs injected as an
  "already tracked — do not re-propose" block wrapped in the same
  untrusted-evidence delimiters used by the dismissal-feedback prepend.
- Cross-window merge: same-channel candidates sharing `skill_slug` merge
  (evidence refs unioned, max confidence) before
  `_cluster_detected_candidates` + upsert.
- TDD: failing tests first for windowing, window cap + warning, watermark
  derivation/persistence, mode plumbing (task + route + beat default),
  prompt content (excerpt bound, limit 5, known-candidates block), and
  cross-window merge. All tests in the three existing test files' dirs pass
  via `uv run pytest <dir> -xv`.
- Every LLM call stays inside the existing traced flow (no new untagged
  invokes); `uv run ty check` and `uv run ruff check` clean on touched files.
