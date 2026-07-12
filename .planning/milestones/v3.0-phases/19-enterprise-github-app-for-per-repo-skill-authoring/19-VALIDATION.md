---
phase: 19
slug: enterprise-github-app-for-per-repo-skill-authoring
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-06-14
---

# Phase 19 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution. Security-tests-FIRST (T5 before T1–T4). Full test design lives in `19-RESEARCH.md` → `## Validation Architecture`.

---

## Test Infrastructure

| Property                | Value                                                                                                                                                             |
| ----------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Framework (backend)** | pytest (uv workspace at repo root)                                                                                                                                |
| **Framework (web)**     | jest (`web/`)                                                                                                                                                     |
| **Config file**         | `pyproject.toml` (backend) / `web/jest.config.*` (web)                                                                                                            |
| **Quick run command**   | scoped: `uv run pytest backend/tests/unit/onyx/skills/trust_packet -xv` (and the unit dir matching whatever module a task changed — use the `scoped-tests` skill) |
| **Full suite command**  | backend: `uv run pytest backend/tests/unit -xv` · web: `cd web && npm test`                                                                                       |
| **Estimated runtime**   | scoped unit dir ~seconds–low minutes; do NOT run the full suite by default (CLAUDE.md scoped-tests rule)                                                          |

> ORM/DB tests must use `get_session_with_current_tenant()`; never assert on a `tenant_id` column (schema-per-tenant). Migration is tested in the DEFAULT alembic tree only.

---

## Sampling Rate

- **After every task commit:** scoped `uv run pytest <changed unit dir> -xv` (and `cd web && npm test` for web tasks).
- **After every plan wave:** run all scoped dirs touched in the wave + `uv run ty check` + `cd web && npm run types:check`.
- **Before `/gsd-verify-work`:** all scoped dirs green; `cd web && npm run brand:leakage:check` green; `uv run ruff check && uv run ruff format --check`.
- **Max feedback latency:** seconds for the scoped unit dir.

---

## Per-Task Verification Map

> Populated by the planner as `<task>` IDs are assigned. Binding rule: every `GHAPP-0x` security behavior maps to at least one automated unit test, written FIRST (T5/Wave 0). See `19-RESEARCH.md` → `## Validation Architecture` for the per-behavior test design.

| Task ID  | Plan    | Wave | Requirement | Threat Ref             | Secure Behavior                                                  | Test Type | Automated Command                                                                         | File Exists | Status     |
| -------- | ------- | ---- | ----------- | ---------------------- | ---------------------------------------------------------------- | --------- | ----------------------------------------------------------------------------------------- | ----------- | ---------- |
| 19-05-xx | 05 (T5) | 0/1  | GHAPP-04    | cross-tenant mint/use  | tenant A cannot mint or use tenant B's installation → raises     | unit      | `uv run pytest backend/tests/unit/onyx/skills/trust_packet -xv -k tenant_isolation`       | ❌ W0       | ⬜ pending |
| 19-05-xx | 05 (T5) | 0/1  | GHAPP-04    | reviewed_import target | REJECT(tenant B target) + ACCEPT(own, rewrite)                   | unit      | `uv run pytest backend/tests/unit/onyx/skills/trust_packet -xv -k reviewed_import_target` | ❌ W0       | ⬜ pending |
| 19-05-xx | 05 (T5) | 0/1  | GHAPP-02    | no-secret-in-logs      | no `-----BEGIN`/`ghs_`/`eyJ` in mint+publish-error logs (caplog) | unit      | `uv run pytest backend/tests/unit/onyx/skills/trust_packet -xv -k no_secret_logs`         | ❌ W0       | ⬜ pending |
| 19-05-xx | 05 (T5) | 0/1  | GHAPP-02    | scope minimization     | App scope == contents:write, pull_requests:write, metadata:read  | unit      | `uv run pytest backend/tests/unit/onyx/skills/trust_packet -xv -k scope`                  | ❌ W0       | ⬜ pending |
| 19-05-xx | 05 (T5) | 0/1  | GHAPP-06    | CSRF state             | forged / expired / replay(jti) all rejected → CSRF_FAILURE       | unit      | `uv run pytest backend/tests/unit/onyx/server -xv -k csrf_state`                          | ❌ W0       | ⬜ pending |

_Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky_

---

## Wave 0 Requirements (security-tests-FIRST — the T5 mandate)

- [ ] Cross-tenant mint/use isolation test stub — `backend/tests/unit/onyx/skills/trust_packet/` (GHAPP-04).
- [ ] `reviewed_import` tenant-target REJECT + ACCEPT test stub (GHAPP-04) — covers all SIX hard-pins found in research (4 target-pins + `reviewed_import.py:169` slug guard + `authoring_lifecycle.py:151` payload guard).
- [ ] No-secret-in-logs caplog test stub (`-----BEGIN`/`ghs_`/`eyJ`) (GHAPP-02).
- [ ] Scope-minimization assertion stub (GHAPP-02).
- [ ] CSRF forged/expired/replay test stub — `backend/tests/unit/onyx/server/` (GHAPP-06).
- [ ] `SvgGithub` added to Opal (`web/lib/opal/src/icons`) — Wave-0 prerequisite for T10 (GHAPP-06).
- [ ] Shared fixtures: a fake install row + a fake App-JWT/token mint (no real GitHub calls in unit tests).

_These stubs land FIRST (red), before T1–T4 implementation turns them green._

---

## Manual-Only Verifications

| Behavior                             | Requirement    | Why Manual                                              | Test Instructions                                                                                                                                                        |
| ------------------------------------ | -------------- | ------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| G1 customer scope sign-off           | (gate)         | Human/customer action, not code                         | Secure in writing: exact repo (owner/name), who has Install+approve rights, security team's reaction to `contents:write`+`pull_requests:write`. BLOCKS T2.               |
| G2 engineering first-proof           | (gate)         | One-off out-of-band script vs a dev App                 | Register dev App → App-JWT → installation token → open a draft PR on a throwaway private repo (~30 lines). BLOCKS T2.                                                    |
| Live install → PR → merge → activate | GHAPP-01/03/04 | Requires a real GitHub App + private repo + SSO session | Install App on test org, pick repo, trigger a candidate publish, confirm draft PR in that repo, merge, confirm reviewed-import ACCEPTS + skill activates.                |
| Revoke → reconnect                   | GHAPP-05       | Requires revoking a real install                        | Revoke App on GitHub; next publish attempt surfaces a clean reconnect state (not 500); wedged PENDING_PR re-enqueues with WARNING/metric.                                |
| Dual-process key provisioning        | GHAPP-07       | Heroku frontend/backend split                           | `heroku config:set GITHUB_APP_ID/GITHUB_APP_PRIVATE_KEY -a <frontend>` AND `-a <worker>`; confirm both processes mint. Resolve research open-Q2 (PEM newline vs base64). |
| Brand-leakage clean                  | GHAPP-06       | Static guard on protected chrome                        | `cd web && npm run brand:leakage:check` passes after T10.                                                                                                                |

---

## Validation Sign-Off

- [ ] All tasks have an automated verify or a Wave 0 dependency
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all security-tests-first behaviors (GHAPP-02/04/06)
- [ ] No watch-mode flags
- [ ] `nyquist_compliant: true` set in frontmatter (by planner once the per-task map is complete)

**Approval:** pending
