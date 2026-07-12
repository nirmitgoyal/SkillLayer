---
status: done
title: Phase 19-04 — Tenant-aware trust assertions across 6 hard-pins + reconcile re-mint
phase: 19-enterprise-github-app-for-per-repo-skill-authoring
---

## Objective

The single most security-sensitive work in the phase. Make every vendor-
target hard-pin tenant-aware so tenant A can never target tenant B's repo,
and wire reconcile to re-enqueue a wedged PENDING_PR instead of stranding
the backlog when an App is revoked. The expected target is resolved ONCE,
server-side, from the tenant's `github_install` row (via
`get_github_install` under `get_session_with_current_tenant()`) — NEVER from
projection-row columns or a Pydantic payload (those are attacker-
influenceable). Specifically: (T4) replace
`!= V2_AUTHORING_GITHUB_TARGET` at `reviewed_import.py:265` (`_require_projection`)
and `:276` (`_require_github_evidence`) with `!= expected_target`; remove
the `AUTHORING_GITHUB_TARGET` module constant and the
`_validate_payload` vendor-pin in `authoring_lifecycle.py` (the server-
side `reviewed_import` assertion is the trust authority); resolve the
target server-side at `auto_pr.py:152` (`_target_status_from_run` →
`is_safe_github_pr_url`). (T7) In `auto_pr.reconcile_candidate`, detect a
PENDING_PR with a retryable `publish_state` and call the existing
`enqueue_trust_packet_republish` with backoff + a WARNING/metric.

Resolve the two extra pins (slug pin at `reviewed_import.py:169` and
payload validator at `authoring_lifecycle.py:151`) via the blocking
checkpoint in plan-04 task 1: WRITE
`.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-04-DECISION.md`
BEFORE starting plan-04 tasks 2-4. The file MUST set
`slug_pin_decision: leave-slug-relax-validator` or `generalize-slug-relax-validator`,
`pilot_skill_slug: <exact slug from G1-G2-SIGNOFF.md>`, and
`payload_validator: remove`. Tasks 2-4 read this file and implement exactly
the recorded option — halt if the file is missing or unset.

## Inputs

- Plan: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-04-PLAN.md`
  (four `<task>` blocks; task 1 is `type="checkpoint:decision" gate="blocking"`
  and tasks 2-4 are `type="auto"`; each task's `<read_first>` lists
  `19-04-DECISION.md` first — halt if missing/unset rather than guess).
- Phase context: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-CONTEXT.md`
  (D-04 the security boundary; D-07 reconcile re-mint).
- Research open questions: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-RESEARCH.md`
  (Open Questions Q1 slug pin, Q2 payload validator; Pitfall 7;
  Reality-vs-Design conflicts at `reviewed_import.py:169` and
  `authoring_lifecycle.py:151`; Assumptions A1 / A2).
- Patterns: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-PATTERNS.md`
  (`reviewed_import.py` T4 section: resolve `expected_target` once from
  install row, assert at both pins, security note; `authoring_lifecycle.py`
  T4 section: remove module constant + remove/relax validator;
  `auto_pr.py` T4+T7 sections: resolve target from install row,
  reconcile re-enqueue pattern via existing `enqueue_trust_packet_republish`).
- G1 record: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/G1-G2-SIGNOFF.md`
  — needed to confirm the pilot's exact `skill_slug` for the decision
  file. NOTE: the current G1 record does not yet inline the pilot slug
  (customer reserves repo selection until install time); resolve the
  slug with the user before the decision task runs.
- Code anchors (verify on branch — line refs may have drifted):
  - `backend/onyx/skills/trust_packet/reviewed_import.py:21`
    `V2_AUTHORING_GITHUB_TARGET` import; `:169` `_require_phase_6_skill`
    slug pin (`!= _SEND_DISCOUNT_OFFER`); `:265` `_require_projection`
    target pin; `:276` `_require_github_evidence` target pin.
  - `backend/onyx/skills/trust_packet/authoring_lifecycle.py:46` import;
    `:50` `AUTHORING_GITHUB_TARGET = V2_AUTHORING_GITHUB_TARGET`;
    `:150-153` `_validate_payload` (`if self.publish_target !=
AUTHORING_GITHUB_TARGET: raise`).
  - `backend/onyx/skills/trust_packet/auto_pr.py:46` import;
    `_target_status_from_run` (~`:138-155`, `:152`
    `is_safe_github_pr_url(projection.pr_url, V2_AUTHORING_GITHUB_TARGET)`);
    `reconcile_candidate` (~`:165-217`, reads projection only — never
    re-mints today); `run_auto_pr_cycle_for_tenant` (~`:235-424`).
  - `backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py`
    — `enqueue_trust_packet_republish` (~`:432-440`) is the existing
    enqueue to wire; PRIMARY/`expires=`/headers pattern.
  - `backend/onyx/db/github_install.py` (plan-02 output) —
    `get_github_install`.
- Security suite: `backend/tests/unit/onyx/skills/trust_packet/test_reviewed_import_tenant.py`
  (plan-01 output — `test_reject_tenant_b_target`,
  `test_accept_own_target`, and six-pin xfail stubs to turn green) and
  `test_auto_pr.py` (`test_reconcile_pending_pr_enqueues_republish`).
- Constraint: `backend/CLAUDE.md` — no `exc_info=True` on a GitHub
  exception (PyGithub may serialize `Authorization: Bearer ghs_…`);
  log `type(exc).__name__` + tenant only. `OnyxError` not `HTTPException`.

## Done

- `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-04-DECISION.md`
  exists with explicit lines: `slug_pin_decision:` (one of
  `leave-slug-relax-validator` or `generalize-slug-relax-validator`),
  `pilot_skill_slug: <exact slug>`, `payload_validator: remove`, and a
  one-line rationale cross-referenced to the G1 customer record.
  `test -f` + the three `grep -q` acceptance checks all pass. The same
  decision is mirrored into `19-04-SUMMARY.md` at end of plan.
- `backend/onyx/skills/trust_packet/reviewed_import.py` — `expected_target`
  resolved once from the tenant install row at function entry; replaces
  the vendor-constant comparison at `:265` and `:276`; if install is
  None raises `onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")`. The
  `V2_AUTHORING_GITHUB_TARGET` reference is gone (`grep -c` returns 0).
  `_require_phase_6_skill` (`:169`) implements EXACTLY the recorded
  decision (left as `pilot_skill_slug` OR generalized to the tenant's
  configured slug; no silent change). `expected_target` is NOT sourced
  from projection columns (the audit grep
  `grep -nE "expected_target\s*=\s*GitHubRepoTarget\(owner=getattr\(projection"`
  returns nothing).
- `backend/onyx/skills/trust_packet/authoring_lifecycle.py` — the
  `AUTHORING_GITHUB_TARGET = V2_AUTHORING_GITHUB_TARGET` module constant
  is removed; the `_validate_payload` vendor pin (`if self.publish_target
!= AUTHORING_GITHUB_TARGET: raise`) is removed (or relaxed to accept any
  valid `GitHubRepoTarget`) per the recorded `payload_validator: remove`
  decision; the other `_validate_payload` checks (`covered_statuses`,
  deterministic-test guards) are PRESERVED; the now-unused
  `V2_AUTHORING_GITHUB_TARGET` import is removed.
- `backend/onyx/skills/trust_packet/auto_pr.py` — `_target_status_from_run`
  resolves the expected target server-side from `get_github_install` and
  calls `is_safe_github_pr_url(projection.pr_url, expected_target)` (no
  `V2_AUTHORING_GITHUB_TARGET` reference remains in the file).
  `reconcile_candidate` detects PENDING_PR with a retryable
  `publish_state` and calls the EXISTING
  `enqueue_trust_packet_republish(app, run_id=..., tenant_id=...)` with
  the standard PRIMARY/`expires=`/headers pattern and a
  `task_logger.warning(...)` (and a metric if a helper exists). No new
  enqueue helper is built. Backoff is consistent with existing reconcile
  cadence. No `exc_info=True` on any GitHub-exception log call.
- `uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_reviewed_import_tenant.py backend/tests/unit/onyx/skills/trust_packet/test_auto_pr.py -xv`
  exits 0 (REJECT/ACCEPT + six-pin coverage + reconcile-re-enqueue all
  green; no remaining xfail for the target pins).
- `uv run ty check backend/onyx/skills/trust_packet/reviewed_import.py backend/onyx/skills/trust_packet/authoring_lifecycle.py backend/onyx/skills/trust_packet/auto_pr.py`
  exits 0.
- A summary at
  `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-04-SUMMARY.md`
  records what landed and re-states the recorded slug-pin /
  payload-validator decision.
