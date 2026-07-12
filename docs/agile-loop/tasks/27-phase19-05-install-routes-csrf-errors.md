---
status: done
title: Phase 19-05 — CSRF state (HMAC+jti burn) + FULL_ADMIN install/callback routes + 4 install error codes
phase: 19-enterprise-github-app-for-per-repo-skill-authoring
---

## Objective

CSRF state hardening and the install/callback routes. The GitHub setup
redirect carries NO Onyx auth context, so a signed `state` is the only
tenant+user binding; without `jti` burn even a short-lived state is
replayable inside its window. Four coordinated artifacts:

1. `backend/onyx/skills/trust_packet/github_install_state.py` —
   `mint_github_install_state(*, tenant_id, user_id) -> str` and
   `verify_github_install_state(state, *, redis_client) -> dict` mirroring
   `source_preview_token.py`: HMAC-SHA256 over `{tenant, user, jti, iat, exp}`,
   `hmac.compare_digest` sig-before-expiry, `is_valid_schema_name(tenant)`,
   and `jti` burn via `redis_client.setex(f"github_install_state_jti:{jti}", 300, "1")`.
2. Four `TrustPacketErrorSpec` entries in
   `backend/onyx/skills/trust_packet/errors.py`:
   `TP_GITHUB_INSTALL_WRONG_ORG`, `_NO_ADMIN_RIGHTS`, `_NO_REPOS_GRANTED`,
   `_OAUTH_STATE_MISMATCH` — the last MUST raise
   `OnyxErrorCode.CSRF_FAILURE` (no new global enum code invented;
   `CSRF_FAILURE` already exists at `error_codes.py:29`).
3. `backend/onyx/server/features/trust_packet/install_api.py` — two routes
   `GET /trust-packet/github/install` (mints state + returns App install
   redirect) and `GET /trust-packet/github/callback(code, state,
installation_id, setup_action?)` (verifies state, burns jti, maps the
   seven UI-SPEC callback outcomes to named non-500 states, upserts the
   install row on success). Both gated by
   `Depends(require_permission(Permission.FULL_ADMIN_PANEL_ACCESS))` per
   D-11 (deliberately stricter than the curator-gated review routes —
   document why inline). The new router is registered in
   `backend/onyx/main.py` next to the existing `trust_packet_router`
   include; `api.py` is NOT touched (plan-03 owns it this wave).
4. Route-level unit tests in
   `backend/tests/unit/onyx/server/features/trust_packet/test_install_api.py`
   covering: valid-state success (asserts `upsert_github_install`), each
   of the four callback error outcomes, FULL_ADMIN gating on both routes,
   and never-a-bare-500 (every modeled failure raises `OnyxError` with
   the canonical `{"error_code","detail"}` body).

## Inputs

- Plan: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-05-PLAN.md`
  (four `<task>` blocks, all `type="auto"`; follow each `<read_first>` /
  `<action>` / `<acceptance_criteria>` verbatim).
- Phase context: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-CONTEXT.md`
  (D-08 signed state + jti burn; D-09 routes + error codes; D-11
  FULL_ADMIN gating).
- Patterns: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-PATTERNS.md`
  (CSRF state signing section; Redis jti burn section; errors.py section
  — new TrustPacketErrorSpec entries; `_OAUTH_STATE_MISMATCH → CSRF_FAILURE`).
- UI spec: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-UI-SPEC.md`
  (the seven callback-outcome states the routes must produce: success,
  abandoned, wrong-session/state-mismatch, wrong-org, no-admin-rights,
  no-repos-granted, pending-org-approval).
- Code anchors (verify line refs on branch):
  - `backend/onyx/skills/trust_packet/source_preview_token.py` — the
    exact HMAC pattern to mirror (signing key
    `hashlib.sha256(f"<namespace>::{USER_AUTH_SECRET}".encode()).digest()`,
    `hmac.new + hexdigest`, `hmac.compare_digest`, field separator
    `\x1f`, sig-before-expiry).
  - `backend/onyx/db/engine/sql_engine.py` — `is_valid_schema_name`.
  - `backend/onyx/redis/tenant_redis_client.py` — `get_redis_client(tenant_id=...)`
    (jti-burn pattern; also see `tasks.py:270-303/:395`).
  - `backend/onyx/skills/trust_packet/errors.py` —
    `TrustPacketErrorSpec` dataclass (~`:21-38`), existing `TP_GITHUB_*`
    entries, `onyx_error_for` helper (~`:530`), `DOCS_URL` (~`:11`).
  - `backend/onyx/error_handling/error_codes.py` — `CSRF_FAILURE` at
    `:29` (reuse; do NOT add a new global enum code).
  - `backend/onyx/server/settings/api.py:49-52` — the
    `require_permission(Permission.FULL_ADMIN_PANEL_ACCESS)` gating
    pattern.
  - `backend/onyx/main.py:110`
    (`from onyx.server.features.trust_packet.api import router as
trust_packet_router`) and `:543`
    (`include_router_with_global_prefix_prepended(application, trust_packet_router)`)
    — the EXACT registration site to mirror for the new install router.
    Do NOT edit `backend/onyx/server/features/trust_packet/api.py` (plan
    03 owns it this wave).
  - `backend/onyx/db/github_install.py` (plan-02 output) —
    `get_github_install`, `upsert_github_install`.
- Security suite: `backend/tests/unit/onyx/skills/trust_packet/test_github_app_security.py`
  (plan-01 output — `test_csrf_valid_state_accepted`,
  `_forged`, `_expired`, `_replay_rejected_burned_jti` — turn green here).
- Test precedents in dir:
  `backend/tests/unit/onyx/server/features/trust_packet/test_trust_packet_api.py`
  and `test_source_preview_api.py` — TestClient / dependency-override /
  FULL_ADMIN-vs-curator gating + `OnyxError`-body assertion patterns.
- Constraint: `backend/onyx/server/CLAUDE.md` — `OnyxError` not
  `HTTPException`; no `response_model=`; annotate return types on the
  function; DB via `db/` helpers (no inline `session.query`).

## Done

- `backend/onyx/skills/trust_packet/github_install_state.py` exports
  `mint_github_install_state` and `verify_github_install_state` with the
  HMAC pattern from `source_preview_token.py`. `verify` checks the
  signature with `hmac.compare_digest` BEFORE expiry, validates
  `is_valid_schema_name(tenant)`, and burns `jti` via
  `redis_client.setex(f"github_install_state_jti:{jti}", 300, "1")`
  (replay → `OnyxError(OnyxErrorCode.CSRF_FAILURE)`). No `HTTPException`
  anywhere in the file. `USER_AUTH_SECRET` is never logged. `exp` is
  5 minutes from `iat`.
- `uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_github_app_security.py -xv -k csrf`
  exits 0 (valid / forged / expired / replay all green).
- `backend/onyx/skills/trust_packet/errors.py` adds four
  `TrustPacketErrorSpec` entries (`TP_GITHUB_INSTALL_WRONG_ORG`,
  `_NO_ADMIN_RIGHTS`, `_NO_REPOS_GRANTED`, `_OAUTH_STATE_MISMATCH`); the
  state-mismatch path resolves to `OnyxErrorCode.CSRF_FAILURE` (no new
  enum code). No collision with plan-07's `errors.py` additions (plan
  07 depends on this plan and runs later).
- `backend/onyx/server/features/trust_packet/install_api.py` defines
  `router = APIRouter(...)` with both routes gated
  `Depends(require_permission(Permission.FULL_ADMIN_PANEL_ACCESS))`;
  inline comment documents the deliberate stricter-than-curator gating.
  `/github/install` returns the App install redirect URL with the signed
  state; `/github/callback` verifies+burns state, resolves granted
  repos+account, maps the seven UI-SPEC outcomes to named `OnyxError`s
  or a success body, and `upsert_github_install(db_session, ...)`
  through `get_session_with_current_tenant()` on success. No
  `HTTPException`; no `response_model=`; no inline `session.query`;
  return types annotated.
- `backend/onyx/main.py` imports the new router and adds a single
  `include_router_with_global_prefix_prepended(application, github_install_router)`
  next to the existing `trust_packet_router` include (this is the ONLY
  edit to `main.py`). `api.py` is unchanged.
- `backend/tests/unit/onyx/server/features/trust_packet/test_install_api.py`
  exists with concrete tests (non-zero count): valid-state success
  (asserts `upsert_github_install`), `_state_mismatch_is_csrf_not_500`,
  `_wrong_org`, `_no_admin_rights`, `_no_repos_granted`,
  `_install_route_requires_full_admin` (BOTH routes), and
  `_no_bare_500_on_any_callback_failure`. Stubs the GitHub
  repo/account resolution + fake redis (no real network); asserts the
  canonical `{"error_code","detail"}` body.
- `uv run pytest backend/tests/unit/onyx/server/features/trust_packet/test_install_api.py -xv --tb=short`
  exits 0.
- `uv run ty check backend/onyx/skills/trust_packet/github_install_state.py backend/onyx/server/features/trust_packet/install_api.py backend/onyx/skills/trust_packet/errors.py backend/onyx/main.py`
  exits 0.
- A summary at
  `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-05-SUMMARY.md`
  records what landed.
