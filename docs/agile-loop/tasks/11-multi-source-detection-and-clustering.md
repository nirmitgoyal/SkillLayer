---
status: done
title: Multi-Source Detection and Clustering
phase: 11
---

## Objective

Extend `slack_skill_discovery` so the system reliably extracts candidate policy
claims from a tenant's server-approved indexed evidence and clusters them into
stable, deduplicated candidate records — without touching any client-supplied
metadata path. A reviewer sees candidates mined entirely from server-approved
indexed evidence, never from a data path that accepts client-supplied Slack or
Notion metadata.

## Non-goals

- Do not wire scheduling — detection is called directly (scheduling is Phase 12).
- Do not generate SKILL.md or open PRs — that is Phase 13.
- Do not accept any evidence that is not present in server-approved indexed storage.
- Do not mine full Slack channel history, search terms, or unbounded time ranges.

## Inputs

- `.planning/ROADMAP.md` — "Phase 11: Multi-Source Detection and Clustering" section.
- `backend/onyx/skills/trust_packet/slack_skill_discovery.py` (existing 1319-line extraction foundation).
- `backend/onyx/db/trust_packet_source_snapshot.py` (existing DB helpers).
- Existing connector indexed-document storage.
- Requirements: DETECT-01, DETECT-02, DETECT-03 in `.planning/REQUIREMENTS.md`.

## Done

1. Given a set of server-approved indexed documents, the system produces a
   non-empty list of candidate clusters, each with a stable `cluster_hash`.
2. Any attempt to feed client-supplied evidence (not in indexed storage) is
   rejected with an `OnyxError` before extraction runs.
3. Re-running detection on the same corpus produces the same `cluster_hash`
   values for the same semantic clusters (stability test).
4. Every LLM extraction call is traced under a named `LLMFlow` value (new enum
   value in `backend/onyx/tracing/flows.py`) — no calls fall back to
   `UNTAGGED_INVOKE`.
5. All ORM access goes through `backend/onyx/db/` helpers; no inline
   `session.query(...)` in detection code.
6. Unit tests prove the evidence-boundary guard and cluster-hash stability.
