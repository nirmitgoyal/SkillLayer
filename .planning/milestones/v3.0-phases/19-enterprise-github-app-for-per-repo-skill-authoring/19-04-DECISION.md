# Phase 19-04 — Recorded Decision (slug pin + payload validator)

Resolves the two extra hard-pins flagged in 19-RESEARCH.md Open
Questions Q1 + Q2. Plan-04 tasks 2-4 read this file and implement
exactly the recorded option.

slug_pin_decision: leave-slug-relax-validator
pilot_skill_slug: send_discount_offer
payload_validator: remove

## Rationale

- **slug_pin_decision = leave-slug-relax-validator** — V1 is one-
  customer-one-skill (scope-fence in 19-CONTEXT.md). Pilot reuses the
  phase-6 demo skill `send_discount_offer`, so the existing hard-pin at
  `backend/onyx/skills/trust_packet/reviewed_import.py:169`
  (`_require_phase_6_skill`) already matches. Generalizing the slug pin
  expands T4 scope and needs a new server-side source of the allowed
  slug — deferred to V2.
- **pilot_skill_slug = send_discount_offer** — matches the constant
  `_SEND_DISCOUNT_OFFER` already pinned at `reviewed_import.py:169`. No
  change to that pin in plan-04; the slug-pin assertion remains as-is.
- **payload_validator = remove** — once the publisher target is per-
  tenant (plan-03 T3), the `_validate_payload` check at
  `backend/onyx/skills/trust_packet/authoring_lifecycle.py:151`
  (`if self.publish_target != AUTHORING_GITHUB_TARGET: raise`) would
  reject every tenant's own non-vendor target. The server-side
  `reviewed_import` REJECT/ACCEPT assertion (plan-04 T4) is the trust
  authority — the Pydantic payload validator must NOT also gate on the
  vendor constant. Other `_validate_payload` checks
  (`covered_statuses`, deterministic-test guards) are preserved.

## Cross-reference

- G1 record: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/G1-G2-SIGNOFF.md`
  — customer security sign-off (2026-06-12) covers the App scope used
  by the pilot. The exact pilot `skill_slug` was not inlined in the G1
  record at sign-off time; recorded here as the project default
  (`send_discount_offer`) per the slug-pin option chosen.
- Plan: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-04-PLAN.md`
  task 1 `<resume-signal>`: "Select: leave-slug-relax-validator …"
- Recorded by: Nirmit Goyal (selected via `/agile-loop` prep on
  2026-06-14).

## Halt rule for tasks 2-4

If this file is missing or any of the three key lines above is unset,
plan-04 tasks 2-4 MUST halt rather than guess.
