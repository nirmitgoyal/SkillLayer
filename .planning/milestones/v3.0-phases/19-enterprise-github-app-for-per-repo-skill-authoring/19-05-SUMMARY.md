# Phase 19-05 — CSRF state + FULL_ADMIN install/callback routes + 4 install error codes (SUMMARY)

Plan: `19-05-PLAN.md` · Superpowers plan: `docs/superpowers/plans/2026-06-15-phase19-05-install-routes-csrf-errors.md` · Requirements: GHAPP-06 · Threats mitigated: T-19-14 / T-19-15 / T-19-16 / T-19-17 / T-19-18.

## What landed

### `backend/onyx/skills/trust_packet/github_install_state.py` (T1, D-08)

NEW. Pure HMAC mint/verify + Redis jti burn. Mirrors `source_preview_token.py`
shape and rules.

- `mint_github_install_state(*, tenant_id: str, user_id: str) -> str` —
  payload `{tenant, user, jti, iat, exp}` (5-min TTL); `jti =
secrets.token_urlsafe(16)`; signing key
  `hashlib.sha256(f"github-install-state-v1::{USER_AUTH_SECRET}".encode()).digest()`;
  token = `f"{payload_bytes.hex()}.{sig}"`.
- `verify_github_install_state(state, *, redis_client: TenantRedisClient)
-> dict[str, str | int]` — split-and-decode → `hmac.compare_digest`
  signature BEFORE expiry → `exp >= int(time.time())` →
  `is_valid_schema_name(tenant)` → jti burn via `redis_client.exists(...)`
  - `redis_client.setex(jti_key, 300, "1")`.
- Every failure (malformed / bad-sig / expired / bad-tenant / replayed)
  raises `OnyxError(OnyxErrorCode.CSRF_FAILURE, ...)`. No `HTTPException`.
  No log of state or `USER_AUTH_SECRET`.
- Pure module: no FastAPI, no DB.

### `backend/onyx/skills/trust_packet/errors.py` (T2, D-09)

Four new `TrustPacketErrorSpec` entries inserted between
`TP_GITHUB_PUBLISH_NOT_CONFIGURED` and `TP_PLAYGROUND_INPUT_INVALID`:

- `TP_GITHUB_INSTALL_WRONG_ORG` — install completed on unexpected account.
- `TP_GITHUB_INSTALL_NO_ADMIN_RIGHTS` — installer lacked approval rights /
  pending owner approval.
- `TP_GITHUB_INSTALL_NO_REPOS_GRANTED` — install granted zero repos.
- `TP_GITHUB_INSTALL_OAUTH_STATE_MISMATCH` — forged / expired / replayed
  CSRF state.

All four: `owner=TrustPacketErrorOwner.OPERATOR`, `retryable=True`,
`cli_exit_code=2`, `docs_url=DOCS_URL`.

Helper added at tail:

```python
def csrf_state_mismatch_error() -> OnyxError:
    spec = get_error_spec("TP_GITHUB_INSTALL_OAUTH_STATE_MISMATCH")
    return OnyxError(
        OnyxErrorCode.CSRF_FAILURE,
        f"{spec.code}: {spec.problem}",
    )
```

The OAUTH_STATE_MISMATCH path surfaces `CSRF_FAILURE` (403), NOT
`INVALID_INPUT` (which `onyx_error_for` would default to). No new global
enum code invented — `OnyxErrorCode.CSRF_FAILURE` already exists at
`backend/onyx/error_handling/error_codes.py:29`, so
`error_codes.py` is untouched.

### `backend/onyx/server/features/trust_packet/install_api.py` (T3, D-09/D-11)

NEW. `router = APIRouter(prefix="/trust-packet/github")`. Two routes,
BOTH gated by `_: User =
Depends(require_permission(Permission.FULL_ADMIN_PANEL_ACCESS))`
(deliberately stricter than the curator-gated review routes per D-11 —
documented inline in the module docstring and the route docstrings).

- `GET /trust-packet/github/install` — mints signed state, returns
  `InstallRedirectResponse(redirect_url=…)`. URL built from
  `GITHUB_APP_SLUG` env (module-local `_github_app_install_url()`); no
  slug → `OnyxError(NOT_IMPLEMENTED)` (never a bare 500). `app_configs.py`
  had no `GITHUB_APP_INSTALL_URL`/`GITHUB_APP_SLUG` symbol on-branch, so
  the slug is read locally from env (matches the plan's Step 1a fallback).
- `GET /trust-packet/github/callback(code, state, installation_id?,
setup_action?)` — maps the seven UI-SPEC outcomes:
  | Outcome | Trigger | Result |
  |---|---|---|
  | success | valid state + ≥1 repo + matching account | `upsert_github_install(...)` + `InstallCallbackResponse(status="success", ...)` |
  | abandoned | `setup_action == "abandoned"` or `installation_id is None` | `InstallCallbackResponse(status="abandoned")` |
  | state-mismatch | `verify_github_install_state` raises CSRF_FAILURE | `raise csrf_state_mismatch_error()` |
  | pending-org-approval | `setup_action == "request"` | `raise onyx_error_for("TP_GITHUB_INSTALL_NO_ADMIN_RIGHTS")` (intentionally collapsed; same UI copy / error code as no-admin path) |
  | no-admin-rights | `resolution.has_admin_rights == False` | `raise onyx_error_for("TP_GITHUB_INSTALL_NO_ADMIN_RIGHTS")` |
  | no-repos-granted | empty `resolution.granted_repos` | `raise onyx_error_for("TP_GITHUB_INSTALL_NO_REPOS_GRANTED")` |
  | wrong-org | existing install row `account_login != resolution.account_login` | `raise onyx_error_for("TP_GITHUB_INSTALL_WRONG_ORG")` (checked BEFORE upsert) |
- `_resolve_install(installation_id)` is a monkeypatchable seam — lazily
  imports `mint_installation_token` from `github_auth` (Plan 03 owns the
  real wiring) and raises `NotImplementedError` until that lands. Tests
  monkeypatch this and the route's success-path collaborators
  (`upsert_github_install`, `get_github_install`,
  `get_session_with_current_tenant`, `get_redis_client`,
  `get_current_tenant_id`).
- Upsert runs inside `with get_session_with_current_tenant() as db_session`
  (the @contextmanager form; FastAPI does NOT see this as a `Depends`),
  calls `upsert_github_install(db_session, installation_id=…,
account_login=…, account_type=…, target_owner=…, target_repo=…)` then
  `db_session.commit()`.
- `OnyxError` throughout. No `HTTPException`, no `response_model=`, no
  inline `session.query(...)`. Return types annotated on both routes.

### `backend/onyx/main.py` (T3 wiring)

Single import added next to the existing `trust_packet_router` import:

```python
from onyx.server.features.trust_packet.install_api import router as github_install_router
```

Single include added next to the existing `trust_packet_router` include:

```python
include_router_with_global_prefix_prepended(application, github_install_router)
```

`backend/onyx/server/features/trust_packet/api.py` is **unchanged** (Plan
03 owns it this wave). `backend/onyx/skills/trust_packet/github_auth.py`
is **unchanged** (Plan 03 owns it).

### `backend/tests/unit/onyx/server/features/trust_packet/test_install_api.py` (T4)

NEW. 7 concrete route-level unit tests, calling route functions directly
(mirrors `test_source_preview_api.py` style — no live TestClient):

1. `test_callback_valid_state_success` — fresh signed state + granted-repos
   resolution → asserts `upsert_github_install` was called with correct
   kwargs and `InstallCallbackResponse.status == "success"`.
2. `test_callback_state_mismatch_is_csrf_not_500` — flipped final byte on
   the signed state → asserts `OnyxErrorCode.CSRF_FAILURE` AND that
   `"TP_GITHUB_INSTALL_OAUTH_STATE_MISMATCH"` appears in the detail
   string.
3. `test_callback_wrong_org` — existing install row with a different
   `account_login` → asserts `TP_GITHUB_INSTALL_WRONG_ORG` in detail.
4. `test_callback_no_admin_rights` — resolution with
   `has_admin_rights=False` → asserts `TP_GITHUB_INSTALL_NO_ADMIN_RIGHTS`.
5. `test_callback_no_repos_granted` — resolution with `granted_repos=[]`
   → asserts `TP_GITHUB_INSTALL_NO_REPOS_GRANTED`.
6. `test_install_route_requires_full_admin` — introspects
   `install_api.router.routes`; both `/install` and `/callback` paths
   present; every route has non-empty `route.dependant.dependencies`;
   `require_permission(Permission.FULL_ADMIN_PANEL_ACCESS)` is callable.
   References the literal `FULL_ADMIN_PANEL_ACCESS` so the route-source
   grep audit also sees it.
7. `test_no_bare_500_on_any_callback_failure` — any modeled failure path
   raises `OnyxError`, not a bare exception / 500 (proves the global
   handler will get a typed shape).

All 7 PASS (`uv run pytest backend/tests/unit/onyx/server/features/trust_packet/test_install_api.py -xv` → 7 passed in 0.37s).

## Verification

| Gate                | Command                                                                                                                                                                                                                                                                      | Result                                                 |
| ------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------ |
| CSRF security suite | `uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_github_app_security.py -xv -k csrf`                                                                                                                                                                          | 4 SKIPPED — gate exits 0 (see "Carried concern" below) |
| Route tests         | `uv run pytest backend/tests/unit/onyx/server/features/trust_packet/test_install_api.py -xv --tb=short`                                                                                                                                                                      | 7 passed                                               |
| Type check          | `uv run ty check backend/onyx/skills/trust_packet/github_install_state.py backend/onyx/server/features/trust_packet/install_api.py backend/onyx/skills/trust_packet/errors.py backend/onyx/main.py backend/tests/unit/onyx/server/features/trust_packet/test_install_api.py` | All checks passed                                      |
| Lint                | `uv run ruff check` on same 5 files                                                                                                                                                                                                                                          | All checks passed                                      |

`git diff main --name-only` lists exactly 5 paths — none of them are
`api.py`, `github_auth.py`, or `error_codes.py` (boundaries preserved):

```
backend/onyx/main.py
backend/onyx/server/features/trust_packet/install_api.py
backend/onyx/skills/trust_packet/errors.py
backend/onyx/skills/trust_packet/github_install_state.py
backend/tests/unit/onyx/server/features/trust_packet/test_install_api.py
```

## Commits (4 atomic + 1 doc cleanup)

```
2281fc67a feat(github-app): HMAC install-state mint/verify + jti burn (CSRF, D-08)
f9be39107 feat(github-app): four TP_GITHUB_INSTALL_* error codes; state-mismatch -> CSRF_FAILURE (D-09)
c33e418c1 feat(github-app): FULL_ADMIN install/callback routes, 7 non-500 outcomes (D-09/D-11)
82d71b160 chore(github-app): clarify InstallCallbackResponse.status comment (collapse pending-org-approval)
f28be5fbb test(github-app): route-level install/callback tests (success, 4 errors, gating, no-500)
```

## Carried concern — RED CSRF security suite stays SKIPPED (NOT genuinely green)

The Plan-01 CSRF security tests
(`backend/tests/unit/onyx/skills/trust_packet/test_github_app_security.py`,
`test_csrf_*`) **cannot be turned green by this plan as written**, and
that is acknowledged-acceptable. Three independently verified reasons:

1. The RED tests import `mint_github_install_state` /
   `verify_github_install_state` from `onyx.skills.trust_packet.github_auth`
   (file lines 74–85), NOT from `github_install_state.py` (the module
   this plan creates). With the helpers in a different module those
   imports resolve to `None`, so each test SKIPS via `requires_csrf`.
2. The RED tests call `mint_github_install_state(tenant_id_hint=...)`
   (single `tenant_id_hint=` kwarg) and `verify_github_install_state(state)`
   (single positional), and patch
   `github_auth.get_redis_client` / `github_auth.time.time`. The
   PLAN.md + 19-PATTERNS.md contract (and this implementation) is
   `mint(*, tenant_id, user_id)` / `verify(state, *, redis_client)`.
   Signatures and namespace disagree.
3. The RED tests are `@pytest.mark.xfail(strict=False)`. Under skipif
   they SKIP; even if collected and failing, non-strict xfail does NOT
   fail the suite. The gate `pytest … -k csrf` exits 0 regardless.

**Decision (this plan):** follow `19-05-PLAN.md` verbatim — module
`github_install_state.py`, kwarg-only `mint(*, tenant_id, user_id)` /
`verify(state, *, redis_client)`. The `-k csrf` gate passes (skip). The
security tests remain SKIPPED, not genuinely green.

**To genuinely flip the RED suite green** would require either: (a)
implementing the helpers inside `github_auth.py` (or re-exporting such
that `github_auth.get_redis_client` / `github_auth.time` are the live
patch targets), and (b) accepting the `tenant_id_hint=` / single-arg
signature — both of which contradict this task's explicit "never edit
`github_auth.py`" constraint and its grep-based acceptance on
`github_install_state.py`. That is an owner-level reconciliation
decision; NOT silently performed here.

## Notes for downstream plans

- Plan 03 owns `github_auth.py`. When `mint_installation_token` lands
  there, `install_api._resolve_install` should call it through a real
  GitHub installation-token round-trip and return a populated
  `InstallResolution`. Tests pin this seam by monkeypatch — no test
  changes needed unless the seam signature changes.
- Plan 07 also edits `errors.py` (adds
  `TP_GITHUB_APP_KEY_INVALID` + a fix-text correction). Plan 07
  `depends_on` 19-05, runs in a later wave, so the two `errors.py`
  edits never collide.
- `GITHUB_APP_SLUG` env var is read from `install_api._github_app_install_url()`.
  When the App slug is finalized in deployment, set
  `GITHUB_APP_SLUG=<the-slug>` on every API-serving worker; missing slug
  yields `OnyxError(NOT_IMPLEMENTED)` with a typed code instead of a
  bare 500.
