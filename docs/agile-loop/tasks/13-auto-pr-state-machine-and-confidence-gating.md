---
status: done
title: Auto-PR State Machine and Confidence Gating
phase: 13
---

## Objective

High-confidence candidates advance through
`DETECTED → PENDING_GENERATION → PENDING_PR → OPENED` and produce a draft
GitHub PR with a generated `SKILL.md` (Anthropic skill-creator pattern);
low-confidence candidates surface for review as `DETECTED` without opening a
PR. A reviewer opening their GitHub inbox finds a draft PR from SkiLLLayer for
any high-confidence candidate cluster that passed the previous detection cycle.

## Non-goals

- Do not build the in-product reviewer UX — that is Phases 14 and 15.
- Do not add drift detection — that is Phase 18.
- Do not open PRs for low-confidence candidates; surface them as `DETECTED` for review instead.
- Do not treat PR creation as import, activation, or runtime readiness.

## Inputs

- `.planning/ROADMAP.md` — "Phase 13: Auto-PR State Machine and Confidence Gating" section.
- Phase 12 scheduled detection pipeline and candidate store (queue task 12; must be merged first).
- Existing `backend/onyx/skills/trust_packet/github_publisher.py` (PR creation/update helpers).
- Anthropic skill-creator pattern: https://github.com/anthropics/skills/tree/main/skills/skill-creator
- Phase 5 (v2.0) generation run, artifact writer, and projection state.
- Requirements: PR-01, PR-02, PR-03 in `.planning/REQUIREMENTS.md`.

## Done

1. A candidate that passes the confidence threshold produces a draft GitHub PR
   containing a valid `SKILL.md` and advances to `OPENED` state.
2. A candidate below the confidence threshold stays at `DETECTED` state — no PR
   is opened, no GitHub API call is made.
3. The state machine raises `OnyxError` on any invalid transition attempt
   (e.g., `DETECTED → OPENED` skip).
4. Re-running generation for the same candidate with the same source snapshot
   is idempotent (updates existing draft PR, does not create a duplicate).
5. Generation LLM calls are all traced under named `LLMFlow` values — none fall
   back to `UNTAGGED_INVOKE`.
6. Draft PR creation uses the existing `github_publisher.py` create/update path
   with exact-head protection and wrong-repo blocking.
7. Projection updated so candidate state is visible to Phase 14's UI; unit
   tests cover each state transition and the confidence-gate boundary.
