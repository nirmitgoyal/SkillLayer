---
status: done
title: Dismiss-Reason LLM Feedback Loop
phase: 17
---

## Objective

*(post-ship)* The per-tenant extraction prompt is automatically prepended with
the last 20 dismissals (structured enum + server-truncated 200-char claim
excerpt only, inside the `UNTRUSTED_EVIDENCE_OPEN/CLOSE` wrapper), reducing
repeat false positives without exposing reviewer notes or raw evidence to the
LLM.

Build the mechanism now; the roadmap notes activation should wait for real
production dismissal data (synthetic dogfood data risks overfitting), so ship
it behind the per-tenant cadence/activation knob rather than hard-enabled.

## Non-goals

- Free-text `dismissed_notes` are never included — enum + truncated claim excerpt only.
- `DUPLICATE` and `GOOD_BUT_DEFERRED` dismissal reasons are excluded from the feedback prompt (correct extractions, just not wanted now — per D4.5 spec).
- The clustering prompt is not modified — feedback applies to the extraction prompt only.

## Inputs

- `.planning/ROADMAP.md` — "Phase 17: Dismiss-Reason LLM Feedback Loop" section.
- Phase 15 `candidate_skills.dismissed_reason` and `dismissed_notes` columns (queue task 15; must be merged first).
- Existing `UNTRUSTED_EVIDENCE_OPEN/CLOSE` wrapper in `generation.py`.
- D4.5 injection point specification from the SPEC.
- Requirements: FEEDBACK-03 in `.planning/REQUIREMENTS.md`.

## Done

1. After 10 or more dismissals exist for a tenant, subsequent extraction runs
   prepend those dismissals (enum + truncated 200-char excerpt only) to the
   extraction system message inside the untrusted-content wrapper;
   `WRONG_POLICY` and `IRRELEVANT` appear as "avoid these patterns" examples.
2. `dismissed_notes` free text is never present in any LLM prompt — confirmed
   by a test that injects a distinctive string into `dismissed_notes` and
   asserts it does not appear in any assembled prompt.
3. `DUPLICATE` and `GOOD_BUT_DEFERRED` dismissals do not appear in the feedback
   prepend.
4. The per-call token overhead of the prepend does not exceed ~2K tokens for a
   tenant with 20 dismissals; a per-tenant configurable cadence knob defaults
   to hourly prepend and can be limited to the first detection call of each
   24-hour cycle.
5. Tenants with fewer than 10 dismissals receive no prepend — the feedback loop
   degrades gracefully rather than prepending noise.
6. The feedback-augmented LLM call is tagged with a new `LLMFlow` span value;
   dismissal rate before/after activation is logged per tenant for A/B
   measurability.
