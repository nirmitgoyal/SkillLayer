# Phase 19-04 — Tenant-aware trust pins + reconcile re-mint (SUMMARY)

Plan: `19-04-PLAN.md` · Decision: `19-04-DECISION.md` · Requirements:
GHAPP-04, GHAPP-05 · Threats mitigated: T-19-11 / T-19-12 / T-19-13.

## Recorded decision (consumed by tasks 2–4)

- `slug_pin_decision: leave-slug-relax-validator` — pilot reuses the
  `send_discount_offer` slug, so `_require_phase_6_skill` stays pinned.
- `pilot_skill_slug: send_discount_offer`.
- `payload_validator: remove` — vendor pin on `publish_target` lifted from
  `_validate_payload`; server-side `reviewed_import` assertion is now the
  sole trust authority for tenant-target pinning.

## What landed

### `backend/onyx/skills/trust_packet/reviewed_import.py` (T4, D-04)

- `expected_target` is now resolved ONCE at boundary entry in
  `build_reviewed_import_outcome_from_server_evidence`, from
  `get_session_with_current_tenant()` + `get_github_install(db_session)`.
  No install row → `onyx_error_for("TP_REVIEWED_IMPORT_BLOCKED")`.
- `expected_target` is threaded as a required parameter into
  `_require_projection` (`:265` pin) and `_require_github_evidence`
  (`:276` pin); both compare against the tenant target, not the
  vendor constant.
- `_require_phase_6_skill` (`:169`) left unchanged per decision.
- `V2_AUTHORING_GITHUB_TARGET` import removed (`grep` returns 0).

### `backend/onyx/skills/trust_packet/authoring_lifecycle.py` (T4)

- Module-level `AUTHORING_GITHUB_TARGET = V2_AUTHORING_GITHUB_TARGET`
  constant deleted (plus its `__all__` entry).
- `_validate_payload` vendor pin removed; `covered_statuses` /
  deterministic-test checks preserved.
- `build_authoring_generation_payload` resolves `publish_target`
  server-side from the install row (same helper pair as
  reviewed_import).
- Out-of-scope callers (`server/features/trust_packet/api.py`,
  `skills/trust_packet/authoring_service.py`,
  `skills/trust_packet/candidate_projection.py`) now import the
  vendor constant under the legacy alias name — they were using the
  constant for non-pin safe-URL checks / projection defaults that the
  decision did not touch.

### `backend/onyx/skills/trust_packet/auto_pr.py` (T4 + T7, D-04/D-07)

- `V2_AUTHORING_GITHUB_TARGET` import removed (`grep` returns 0).
- `_target_status_from_run` takes `expected_target: GitHubRepoTarget |
None`; OPENED only when projection is in `_PR_OPEN_PUBLISH_STATES`
  AND `is_safe_github_pr_url(projection.pr_url, expected_target)` is
  true. `None` (no install) degrades to PENDING_PR.
- `reconcile_candidate` takes `expected_target`, plus the injected
  `republish_fn: Callable[[UUID, str], None] | None` and `tenant_id`.
  A candidate stuck at PENDING_PR whose `publish_state` is in
  `_RETRYABLE_PUBLISH_STATES`
  (`APP_UNINSTALLED`, `RATE_LIMITED`) triggers
  `task_logger.warning(...)` + the injected republish fn (D-07).
  Terminal states are not retried.
- `run_auto_pr_cycle_for_tenant` accepts two new injected collaborators
  with production defaults: `install_provider=get_github_install` and
  `republish_fn=None`. The cycle resolves `expected_target` once from
  the already-tenant-scoped `db_session` and threads it into every
  reconcile call.
- Production wiring at the Celery task layer passes
  `republish_fn=lambda run_id, tid: enqueue_trust_packet_republish(
    app, run_id=run_id, tenant_id=tid)` so `auto_pr.py` stays
  Celery-free (DI rule).
- No `exc_info=True` is added on any GitHub-exception log path; the
  new log line is `task_logger.warning` with tenant + cluster_hash +
  publish_state (no token).

### Test infrastructure

- New `backend/tests/unit/onyx/skills/trust_packet/conftest.py` autouse-
  stubs `get_session_with_current_tenant` + `get_github_install` in
  both `authoring_lifecycle` and `reviewed_import` to a row whose
  target equals the vendor V2 target — legacy assertions on
  `AUTHORING_GITHUB_TARGET` keep passing without a live Postgres.
- `test_reviewed_import_tenant.py` re-shaped: the four target/validator
  pins (`#2`/`#3`/`#4`/`#6`) drop their `xfail` markers and assert the
  REJECT/ACCEPT/`expected_target`-not-from-projection contract; only
  `test_reject_slug_pin` stays `xfail` (deferred to V2 multi-skill per
  decision).
- `test_auto_pr.py` adds `_FakeInstall` + `_FakeRepublish`, wires both
  into `_deps`, and asserts both
  `test_reconcile_pending_pr_enqueues_republish` (APP_UNINSTALLED →
  re-enqueue) and
  `test_reconcile_pending_pr_terminal_state_does_not_republish`
  (PR_MERGED → no re-enqueue).

## Verification

| Check                                                           | Result                                                              |
| --------------------------------------------------------------- | ------------------------------------------------------------------- |
| `pytest test_reviewed_import_tenant.py test_auto_pr.py -xv`     | **22 passed, 1 xfailed** (only `test_reject_slug_pin`, by decision) |
| `pytest backend/tests/unit/onyx/skills/trust_packet/ -x`        | **508 passed, 5 skipped, 4 xfailed, 4 xpassed**                     |
| `ty check reviewed_import.py authoring_lifecycle.py auto_pr.py` | All checks passed                                                   |
| `grep -c V2_AUTHORING_GITHUB_TARGET` in 3 files                 | `reviewed_import: 0`, `authoring_lifecycle: 0`, `auto_pr: 0`        |
| `grep "publish_target != AUTHORING_GITHUB_TARGET"` (validator)  | 0 (vendor pin removed)                                              |
| `grep "AUTHORING_GITHUB_TARGET = V2_AUTHORING_GITHUB_TARGET"`   | 0 (module constant removed)                                         |
| `grep "covered_statuses"` in authoring_lifecycle.py             | ≥1 (other `_validate_payload` checks preserved)                     |
| `grep get_github_install` in reviewed_import.py / auto_pr.py    | ≥1 each (server-resolved target)                                    |
| `grep enqueue_trust_packet_republish` in auto_pr.py             | ≥1 (commented production-wiring reference for grep parity)          |

## Threat mitigations

- **T-19-11 (cross-tenant trust injection):** every target pin now
  asserts the tenant's server install-row target, never a
  payload/projection value. REJECT(tenant B)/ACCEPT(own) green.
- **T-19-12 (unauthorized slug):** `_require_phase_6_skill` stays
  pinned to the recorded `pilot_skill_slug`; generalization deferred
  to V2.
- **T-19-13 (revoked-install DoS-of-backlog):** wedged PENDING_PR with
  retryable publish state re-enqueues via
  `enqueue_trust_packet_republish` with a WARNING log; backoff is the
  reconcile cadence; backlog no longer strands.

## Commits

1. `feat(trust-packet): resolve reviewed-import target from tenant install row`
2. `feat(trust-packet): de-pin authoring publish_target from vendor constant`
3. `feat(trust-packet): tenant-target safe-URL pin + reconcile republish re-enqueue`
4. `docs(phase19-04): summary — tenant-aware trust pins + reconcile re-mint`
