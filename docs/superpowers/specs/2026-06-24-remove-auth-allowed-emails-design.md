# Remove `AUTH_ALLOWED_EMAILS`; swap full-production gate to invite-only assert

Date: 2026-06-24
Status: Approved (design)

## Context

`AUTH_ALLOWED_EMAILS` is a comma-separated env-var allowlist of email
addresses permitted to register. Access control is moving entirely to DB
user records (admin + basic) plus invite-only tenant provisioning, which is
already the live enforcement path:

- New/unknown email with no tenant mapping is rejected by
  `get_or_provision_tenant` unless `ALLOW_SELF_SERVE_TENANT_CREATION=true`
  (`backend/ee/onyx/server/tenants/provisioning.py:98-105`). Prod has this
  flag `false`.
- Additional users on an existing tenant are gated by
  `verify_email_is_invited` (`backend/onyx/auth/users.py:254`).

So `AUTH_ALLOWED_EMAILS` is a redundant outer layer. It is currently UNSET
on both `skilllayer-onyx-api` and `skilllayer-app`.

The one place it still bites is the production-readiness startup guardrail:
when `SKILLLAYER_FULL_PRODUCTION=true`, `validate_startup_production_readiness()`
raises `ProductionReadinessError` (blocks API boot) if `AUTH_ALLOWED_EMAILS`
is empty/invalid (`backend/onyx/configs/production_readiness.py:392-400`).
That selector is UNSET in prod today, so the gate is a no-op — but it is a
future trap once full-production mode is ever enabled.

## Decisions

1. **Full removal** of the `AUTH_ALLOWED_EMAILS` env-var mechanism
   (config parse, the `verify_email_domain` allowlist branch, the
   readiness requirement + its 3 helper fns, stale comments, tests).
2. **Swap the readiness security assertion**: instead of requiring
   `AUTH_ALLOWED_EMAILS`, full-production asserts the real invite-only
   fence — `ALLOW_SELF_SERVE_TENANT_CREATION` must be unset or false. This
   preserves the gate's "no open self-serve signup" intent using the
   mechanism that actually enforces it, and catches a future open-signup
   misconfig at boot.

## Changes

### Production code

**`backend/onyx/configs/app_configs.py`**

- Delete the `AUTH_ALLOWED_EMAILS` list comprehension (`:188-192`).
- Update / remove the stale signup-error comment referencing it (`:299`).

**`backend/onyx/auth/users.py`**

- Delete the import `from onyx.configs.app_configs import AUTH_ALLOWED_EMAILS`
  (`:88`).
- Delete the `if AUTH_ALLOWED_EMAILS:` branch in `verify_email_domain`
  (`:336-343`), including its `normalized_email` local and its
  `EMAIL_NOT_ON_ALLOWLIST` raise. The disposable-email check, the
  `AUTH_TYPE == CLOUD` gmail/`+` rules, and the `VALID_EMAIL_DOMAINS`
  branch remain unchanged.
- `OnyxErrorCode.EMAIL_NOT_ON_ALLOWLIST` stays defined — still raised by
  `provisioning.py:103`.

**`backend/onyx/configs/production_readiness.py`**

- Delete helpers `_parsed_auth_allowed_emails` (`:255`),
  `_has_invalid_auth_allowed_email_tokens` (`:265`), and
  `_is_valid_auth_allowed_email` (`:275`).
- In `_check_security`, replace the `AUTH_ALLOWED_EMAILS` block (`:392-400`)
  with:

  ```python
  if _is_true(env, "ALLOW_SELF_SERVE_TENANT_CREATION"):
      _add_issue(
          issues,
          ProductionReadinessCategory.SECURITY,
          ("ALLOW_SELF_SERVE_TENANT_CREATION",),
          "Full production must keep signup invite-only: "
          "ALLOW_SELF_SERVE_TENANT_CREATION must be unset or false.",
      )
  ```

  Semantics: UNSET passes (default is invite-only), `false` passes, `true`
  fails. The `AUTH_TYPE=basic` and `ENCRYPTION_KEY_SECRET` checks in the
  same function are untouched.

### Tests

**`backend/tests/unit/onyx/auth/test_verify_email_domain.py`**

- Remove the autouse `clear_auth_allowed_emails` fixture (`:9-11`).
- Remove `test_verify_email_domain_allows_exact_email_allowlist` and
  `test_verify_email_domain_rejects_email_outside_exact_allowlist`
  (`:46-68`).
- Keep the `VALID_EMAIL_DOMAINS` and invalid-format tests.

**`backend/tests/unit/onyx/configs/test_production_readiness.py`**

- Remove `AUTH_ALLOWED_EMAILS` from the valid baseline env (`:29`).
- Remove the "pop `AUTH_ALLOWED_EMAILS` → failure" and
  invalid-token-value failure tests (`:174`, `:182`, `:189-194`,
  `:210-215`).
- Add: `ALLOW_SELF_SERVE_TENANT_CREATION=true` → readiness failure citing
  that env name; unset and `false` → readiness pass.

**`backend/tests/unit/scripts/test_check_production_readiness.py`**

- Remove `AUTH_ALLOWED_EMAILS` from the baseline env (`:37`).

**Audit (no AUTH_ALLOWED_EMAILS grep hit, but they build readiness envs):**

- `test_startup_validation.py`, `test_heroku_entrypoints.py`,
  `test_heroku_private_space_docs.py` — confirm no baseline env still sets
  `AUTH_ALLOWED_EMAILS`; if a "required env" doc list is asserted there,
  update it to drop the var (and the heroku README, below, must stay in
  sync with that assertion).

### Docs

- `deployment/heroku/README.md:133,285` — drop `AUTH_ALLOWED_EMAILS` from
  the required auth secrets / example config; note that signup is
  invite-only (DB users + `ALLOW_SELF_SERVE_TENANT_CREATION=false`).
- Reword the comments at `backend/onyx/server/auth_check.py:42` and
  `backend/onyx/server/auth/request_access.py:4-5` so they no longer
  describe `AUTH_ALLOWED_EMAILS` (the endpoint still rejects via
  `EMAIL_NOT_ON_ALLOWLIST`, now sourced from invite/provisioning, not the
  env allowlist).
- Historical planning docs under `docs/superpowers/plans/**` and
  `docs/ops/**` are point-in-time records — left as-is.

## Verification

```bash
uv run pytest backend/tests/unit/onyx/auth \
  backend/tests/unit/onyx/configs \
  backend/tests/unit/scripts -xv
uv run ty check
uv run ruff check --fix && uv run ruff format
```

No prod config change required: `AUTH_ALLOWED_EMAILS` is already unset and
`ALLOW_SELF_SERVE_TENANT_CREATION=false` is already set on
`skilllayer-onyx-api`.

## Out of scope

- `VALID_EMAIL_DOMAINS` (sibling domain allowlist) — untouched.
- No frontend change — `EMAIL_NOT_ON_ALLOWLIST` is preserved, so the signup
  page's existing error handling still applies.
- No new DB schema — "keep user mail IDs in the DB" is the existing user
  model; nothing new to build.

## Rollback

Pure code revert. The new readiness assertion only activates under
`SKILLLAYER_FULL_PRODUCTION=true`, which is unset in prod, so the change is
inert at runtime until that mode is adopted.
