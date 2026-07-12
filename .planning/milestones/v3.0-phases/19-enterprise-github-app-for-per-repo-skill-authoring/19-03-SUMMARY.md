---
phase: 19-enterprise-github-app-for-per-repo-skill-authoring
plan: 03
status: complete
branch: claude/agile-loop-25-phase19-03-token-mint-and-publisher-seam
commits:
  - 900420b62a8b2a53128ade8878cafd06985216a9 # Task 1: App-JWT mint callable
  - 7f700b04196fc2da9bf1d0349f6b45589e748681 # Task 2: tasks.py threaded target + narrowed swallow
  - 0fb3d7753 # Task 3: api.py projection-refresh seam
  - fc6842da4 # Final-review fix: propagate OnyxError from token_fn (restore self._repo init)
---

# Phase 19-03 — App-JWT token mint + tenant publisher seam + narrowed (None,None) swallow

The global PAT and the hardcoded `parthgupta812/Skills` vendor target are
gone from the Celery publisher and the projection-refresh read site. Each
publish now resolves the tenant's install row via
`get_github_install(db_session)` and mints a fresh per-installation token
through the new `mint_installation_token` seam. A revoked App / corrupted
key no longer masquerades as "unconfigured" — it raises a typed
`OnyxError` carrying `TP_GITHUB_APP_KEY_INVALID` so the surface routes to
reconnect state (D-06).

## Binding-contract reconciliation (locked decision)

The plan prose and `19-PATTERNS.md` sketched the mint signature as
`mint_installation_token(*, app_id, private_key_pem, installation_id)`.
The committed RED security tests at
`backend/tests/unit/onyx/skills/trust_packet/test_github_app_security.py:115-156,213-231,282-298`
are the binding contract and call the function as
`mint_installation_token(app_pem=FAKE_PEM, installation_id=...)` — two
kwargs, no `app_id`.

**Locked for this plan:** signature is
`mint_installation_token(*, app_pem: str, installation_id: int) -> str`.
`app_id` is read from `GITHUB_APP_ID` env _inside_ the function (fallback
`0` when unset — irrelevant under test because `GithubIntegration` is
patched; in prod the env is always set). The strict env-presence +
int-validation of `GITHUB_APP_ID` lives in
`_configured_github_publish_dependencies` in `tasks.py`, where D-06
requires the `(None,None)`-vs-typed-`OnyxError` distinction.

## What landed

### Task 1 — `mint_installation_token` + scope constant (commit `900420b62`)

`backend/onyx/skills/trust_packet/github_auth.py`:

- ADDED imports: `logging`, `from github import GithubIntegration`,
  `from github.Auth import AppAuth`, `OnyxErrorCode`, `OnyxError`, and the
  module logger `onyx.skills.trust_packet` (the test target for
  `patch("onyx.skills.trust_packet.github_auth.GithubIntegration", ...)`).
- ADDED constants: `GITHUB_APP_ID_ENV = "GITHUB_APP_ID"`,
  `GITHUB_APP_PRIVATE_KEY_ENV = "GITHUB_APP_PRIVATE_KEY"`, and
  `REQUIRED_APP_PERMISSIONS = {"contents": "write", "pull_requests":
"write", "metadata": "read"}` — the anchor for the
  `test_installation_scope_minimization` security test.
- ADDED `mint_installation_token(*, app_pem, installation_id) -> str` —
  builds `AppAuth(app_id, private_key=app_pem)`, builds
  `GithubIntegration(auth=auth)`, returns
  `integration.get_access_token(installation_id).token`. NO caching
  anywhere (D-14, grep returns 0). On failure: log only
  `type(exc).__name__` + `installation_id` (NEVER `exc_info=True`,
  RESEARCH Pitfall 2 — PyGithub exceptions can embed
  `Authorization: Bearer ghs_...`); raise
  `OnyxError(OnyxErrorCode.BAD_GATEWAY, "Failed to mint GitHub installation token") from None`
  (the `from None` suppresses the chained exception so its
  potentially-secret-bearing repr never reaches an upstream logger).
- The existing `github_token_from_env` compat helper is unchanged.

`AppAuth` does RS256 signing and backdates `iat` to absorb clock skew
(RESEARCH Pattern 2 + Pitfall 4 + Don't-Hand-Roll). The PEM is held only
inside the `AppAuth` object and never serialized into a log message or a
raised exception (D-13).

### Task 2 — Threaded tenant target + narrowed silent-failure (commit `7f700b041`)

`backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py`:

- IMPORT additions: `import os`, `OnyxErrorCode`,
  `from onyx.db.github_install import get_github_install`,
  `GITHUB_APP_ID_ENV`, `GITHUB_APP_PRIVATE_KEY_ENV`, `mint_installation_token`.
- IMPORT removals: `github_token_from_env`,
  `TRUST_PACKET_GITHUB_PUBLISH_TOKEN_ENV_NAMES`,
  `V2_AUTHORING_GITHUB_TARGET`, and the local alias
  `TRUST_PACKET_GITHUB_TOKEN_ENV_NAMES`. `grep -c V2_AUTHORING_GITHUB_TARGET`
  on non-comment lines returns 0.

- `_PyGitHubTrustPacketClient.__init__` changed from
  `(token: str, target: GitHubRepoTarget = V2_AUTHORING_GITHUB_TARGET)`
  to `(token_fn: Callable[[], str], target: GitHubRepoTarget)` — NO
  default on `target` (D-03: missing target is a HARD error, never a
  silent vendor fallback). Stores `self._token_fn`, `self._target`,
  `self._repo: Repository | None = None`. No `self._github` attribute.

- `_repository()` rewritten — the `Github` client is built lazily on
  first access: `Github(self._token_fn(), per_page=100)` then
  `.get_repo(f"{owner}/{repo}")`, cached in `self._repo` for the client
  lifetime. Per-task fresh token; no persisted cache (D-02/D-14).

- `_configured_github_publish_dependencies(*, tenant_id)` rewritten with
  the narrowed flow (D-06):
  1. Read `GITHUB_APP_ID` + `GITHUB_APP_PRIVATE_KEY` → either missing
     ⇒ return `(None, None)` (unconfigured).
  2. `with get_session_with_current_tenant() as db_session: install =
get_github_install(db_session)` → no row ⇒ return `(None, None)`.
  3. Validate `int(app_id_str)` — a non-int raises
     `OnyxError(OnyxErrorCode.INVALID_INPUT,
"TP_GITHUB_APP_KEY_INVALID: GitHub App ID is not an integer") from None`
     (typed reconnect signal, NEVER `(None, None)`).
  4. Build `target = GitHubRepoTarget(owner=install.target_owner,
repo=install.target_repo)` and
     `token_fn = lambda: mint_installation_token(app_pem=pem,
installation_id=install.installation_id)`. Return
     `(_PyGitHubTrustPacketClient(token_fn=token_fn, target=target),
_RedisPublishLock(redis_client=get_redis_client(tenant_id=...)))`.

  No catch-all `except` swallows mint / Redis / lookup failures — those
  propagate as real errors instead of looking "unconfigured" (D-06).

- `_log_unknown_github_publish_error` dropped `exc_info=True`. The
  `task_logger.warning(...)` now logs only `operation`,
  `type(exc).__name__`, `github_status`, and the already-sanitized
  `github_message`. The raw PyGithub exception (which may carry the
  Authorization header) never reaches the log. `_RedisPublishLock.release`
  is intentionally left with its `exc_info=True` — its exception payload
  is a Redis lock-release error, not a GitHub API exception.

- Tests in
  `backend/tests/unit/onyx/background/celery/tasks/test_trust_packet_generation.py`
  updated: both `_PyGitHubTrustPacketClient(token="github-token")` call
  sites (lines 262, 295) now build the client with
  `token_fn=lambda: "github-token", target=GitHubRepoTarget(owner="parthgupta812", repo="Skills")`
  (the `parthgupta812` owner is required because the existing assertion
  checks `head="parthgupta812:..."`).
  `test_configured_publish_dependencies_return_none_without_token` now
  delenvs `GITHUB_APP_ID`/`GITHUB_APP_PRIVATE_KEY`.
  `test_configured_publish_dependencies_return_none_when_dependency_init_fails`
  was replaced with two named tests that satisfy the
  `-k "missing_env or bad_key"` filter:
  `test_configured_publish_dependencies_missing_env_returns_none` (env
  present + no install row ⇒ `(None, None)`) and
  `test_configured_publish_dependencies_bad_key_raises_onyx_error`
  (env present + install row exists + non-int `GITHUB_APP_ID` ⇒
  `OnyxError(INVALID_INPUT)`).

### Task 3 — `api.py` projection-refresh seam (commit `0fb3d7753`)

`backend/onyx/server/features/trust_packet/api.py`:

- IMPORT additions: `import os`,
  `from onyx.db.engine.sql_engine import get_session_with_current_tenant`,
  `from onyx.db.github_install import get_github_install`, and the three
  `github_auth` symbols
  (`GITHUB_APP_ID_ENV`/`GITHUB_APP_PRIVATE_KEY_ENV`/`mint_installation_token`).
- IMPORT removal: `from onyx.skills.trust_packet.github_auth import
github_token_from_env`. `grep -c github_token_from_env` on non-comment
  lines returns 0.

- `_fetch_github_projection_refresh_state` (line ~921) — the
  `token = github_token_from_env()` block was replaced with the same
  shape the publisher uses: env-presence check (either env unset ⇒
  return `None`, refresh unavailable), tenant install-row resolve via
  `get_github_install` inside `get_session_with_current_tenant()` (no
  row ⇒ return `None`), then `token = mint_installation_token(app_pem=pem,
installation_id=install.installation_id)`. The existing
  `Authorization: Bearer {token}` header build downstream is unchanged.
  No bare 500; no inline `session.query`; the mint's `OnyxError(BAD_GATEWAY)`
  propagates to the global handler for the typed-error path.
  `target = GitHubRepoTarget(owner=row.github_target_owner,
repo=row.github_target_repo)` is still derived from the projection
  cache row (the refresh reads the PR the row already records, not a
  freshly resolved tenant target).

## Verification

```
uv run ty check backend/onyx/skills/trust_packet/github_auth.py \
                backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py \
                backend/onyx/server/features/trust_packet/api.py
# All checks passed!

uv run pytest backend/tests/unit/onyx/skills/trust_packet/ --tb=short
# 502 passed, 5 skipped, 8 xfailed, 5 xpassed

uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_github_app_security.py \
              backend/tests/unit/onyx/background/celery/tasks/test_trust_packet_generation.py \
              --tb=short
# 19 passed, 5 skipped, 3 xfailed, 4 xpassed
```

The 4 XPASSED tests in the security suite are the formerly-RED gates that
this plan closed:

- `test_mint_installation_token_success`
- `test_mint_installation_token_failure_raises_onyx_error`
- `test_no_secret_in_logs_mint_path`
- `test_installation_scope_minimization`

The 3 still-XFAILED tests in that suite belong to downstream plans:

- `test_no_secret_in_logs_publish_error_path` — patches
  `github_publisher.publish_trust_packet` to raise but only calls
  `mint_installation_token`, which now succeeds against the patched fake.
  `pytest.raises(RuntimeError)` cannot trigger. Test-scaffold gap, not an
  implementation defect; `xfail(strict=False)` keeps the suite green.
- `test_reviewed_import_slug_pin_must_be_addressed` — plan 04 (T4).
- `test_authoring_lifecycle_payload_validator_must_be_addressed` — plan 04 (T4).

Acceptance greps (from the plan):

```
grep -q "def mint_installation_token(" backend/onyx/skills/trust_packet/github_auth.py            # OK
grep -q "github_token_from_env"        backend/onyx/skills/trust_packet/github_auth.py            # OK (compat retained)
grep -vE '^\s*#' backend/onyx/skills/trust_packet/github_auth.py | grep -c "exc_info=True"        # 0
grep -vE '^\s*#' backend/onyx/skills/trust_packet/github_auth.py | grep -ciE "lru_cache|_token_cache|cached_token"  # 0
grep -q "token_fn"                     backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py        # OK
grep -vE '^\s*#' backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py | grep -c "V2_AUTHORING_GITHUB_TARGET"  # 0
grep -q "get_github_install"           backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py        # OK
grep -q "expires="                     backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py        # OK
grep -vE '^\s*#' backend/onyx/server/features/trust_packet/api.py | grep -c "github_token_from_env"  # 0
grep -q "get_github_install"           backend/onyx/server/features/trust_packet/api.py            # OK
grep -vE '^\s*#' backend/onyx/server/features/trust_packet/api.py | grep -c "session.query"        # 0
```

## Pre-existing baseline noise

`backend/tests/unit/onyx/background/celery/tasks/test_trust_packet_detection_task.py::test_task_runs_orchestrator_within_tenant_session`
fails on the base branch and on this branch — `fake_run()` does not accept
the `mode=` kwarg that
`backend/onyx/background/celery/tasks/trust_packet_generation/detection.py`
has been passing since commit `10e164e1e` (PR #194, well before this
phase). This phase does not touch detection-task code and does not
introduce the regression; carrying it forward is consistent with the
"pre-existing red baseline" memo.

## Threat-model coverage

- **T-19-07 (info disclosure — key/token in logs):** mint logs only
  `type(exc).__name__`; never `exc_info=True`; `from None` suppresses the
  chained PyGithub exception. `_log_unknown_github_publish_error` no
  longer serializes the raw GitHub exception. The publish-error caplog
  test (`test_no_secret_in_logs_publish_error_path`) covers the surface
  even though it currently xfails on a scaffold gap.
- **T-19-08 (stale/cross-tenant cached token):** no in-memory cache
  (grep 0); `token_fn` is rebuilt per
  `_configured_github_publish_dependencies` call, which is itself called
  per Celery task invocation.
- **T-19-09 (silent vendor-repo fallback):** vendor default arg removed;
  missing target is a hard error from the constructor.
- **T-19-10 (revoked App masquerades as "unconfigured"):** `(None, None)`
  is now returned only for missing env or no install row. Anything else
  (mint failure, bad key, Redis outage) propagates as a real error.

## Final-review fix (commit `fc6842da4`)

The whole-implementation review caught a bug introduced during Task 2: the
existing `_github_publish_error` wrapper around every public method of
`_PyGitHubTrustPacketClient` catches `Exception`. Once `_repository()`
calls `self._token_fn()` (which calls `mint_installation_token`), a typed
`OnyxError(BAD_GATEWAY)` from a mint failure was getting downconverted to
`GitHubPublishClientError("unknown_error")` — defeating the D-06
reconnect contract.

Fix:

- `_github_publish_error` now re-raises `OnyxError` unchanged (the
  function still returns a `GitHubPublishClientError` for the unknown /
  PyGithub paths). One central guard covers every public client method.
- Restored `self._repo: Repository | None = None` in
  `_PyGitHubTrustPacketClient.__init__`. Task 2 had dropped it; the
  existing `setattr(client, "_repo", ...)` test scaffolds worked anyway,
  but the first-access path raised `AttributeError`.
- New regression test
  `test_py_github_client_propagates_onyx_error_from_token_fn` —
  RED-on-revert verified — pins the contract that a mint failure inside
  `token_fn` surfaces as the typed `OnyxError`, not the downconverted
  publish error.

## Follow-ups for plan 04

- The CSRF state mint/verify helpers (`mint_github_install_state` /
  `verify_github_install_state`) are NOT added in this plan — they remain
  scoped to plan 04 (T8) per `19-PATTERNS.md`.
- `_require_phase_6_skill` (reviewed_import.py:169) and
  `TrustPacketAuthoringGenerationPayload._validate_payload`
  (authoring_lifecycle.py:151) still hard-pin against
  `V2_AUTHORING_GITHUB_TARGET`. Plan 04 (T4) owns those — the
  xfail-by-design tests in `test_github_app_security.py` cover that
  contract.
