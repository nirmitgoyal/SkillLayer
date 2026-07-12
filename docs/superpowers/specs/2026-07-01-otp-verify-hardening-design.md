# OTP verify-hardening slice — design

Date: 2026-07-01
Branch: `feat/otp-verify-hardening` (off `main` @ `4ae461ac7`)
Status: approved, ready for plan

## Context

Email-OTP passwordless login shipped to local `main` (`4ae461ac7`, flag
`EMAIL_OTP_LOGIN_ENABLED` default OFF, not pushed). The final whole-branch
review passed it merge-ready (0 Critical) and flagged three deferred
fast-follows that exceed the original plan's scope. This slice hardens those
three items. It is additive: no behavior change while the flag is off.

Existing surface:

- `backend/onyx/server/auth/otp_login.py` — `POST /auth/otp/request` +
  `POST /auth/otp/verify` (unauthenticated).
- `backend/onyx/auth/otp_rate_limit.py` — `enforce_otp_request_rate_limit`
  (per-IP + per-email hourly buckets, fails OPEN on Redis error, raises
  `OnyxError(OTP_RATE_LIMITED)`). **Request-side only.**
- `backend/onyx/auth/otp_store.py` — Redis store; persists only the SHA-256
  **hash** under `otp_login:code:<email>`, plus per-code attempt cap.
- `backend/onyx/auth/users.py::get_or_create_user_and_login_via_otp` —
  hardcodes `get_redis_strategy()`, assumes `AUTH_BACKEND=redis`.
- `backend/onyx/main.py` ~L558 — flag-gated router mount.
- `web/tests/e2e/auth/email_otp_login.spec.ts` — honest `test.skip` (no seam
  to read the emailed code).

## Preserve as-is (do NOT "fix")

- The **request** rate-limit fails OPEN on Redis outage — by design (runbook
  fact). The new verify-side limit mirrors this fail-open behavior.
- Verify has **no captcha** — intentional asymmetry documented in `4ae461ac7`.
  This slice keeps captcha off verify; it only adds the IP throttle.

## Item 1 — Verify-side per-IP rate limit

**Problem.** `otp_verify` calls `verify_code` with no per-IP throttle. The
per-code attempt cap in `otp_store.verify_code` only bounds guessing against a
single issued code; a single IP can still fire unlimited verify requests across
many emails.

**Design.**

- New `enforce_otp_verify_rate_limit(request: Request) -> None` in
  `otp_rate_limit.py`. **IP-only** bucket — an attacker varies the email per
  request, so an email bucket adds nothing here.
- Redis key prefix `otp_verify_rate:`, same hourly (`_BUCKET_SECONDS = 3600`)
  window, one INCR + EXPIRE.
- Fails OPEN on Redis error (mirrors request-side); logs at error level, no
  code/hash logged.
- Over limit → `raise OnyxError(OnyxErrorCode.OTP_RATE_LIMITED, "Too many
attempts from this network. Please wait before trying again.")`.
- New config `EMAIL_OTP_VERIFY_ATTEMPTS_PER_IP_PER_HOUR` in `app_configs.py`,
  default `60`.
- Call at the top of `otp_verify` (before `verify_code`). Update the inline
  comment: captcha stays off (intentional); IP throttle now present.

Reuses the existing `OTP_RATE_LIMITED` error code — no new code needed.

## Item 2 — Fail-fast `AUTH_BACKEND == redis` at mount

**Problem.** `get_or_create_user_and_login_via_otp` hardcodes
`get_redis_strategy()`. On a non-redis `AUTH_BACKEND`, OTP login would mint a
session inconsistent with the rest of auth — and only fail (or misbehave) at
request time.

**Design.** In `main.py`, inside `if EMAIL_OTP_LOGIN_ENABLED:` (~L558), before
mounting `otp_login_router`:

```python
if AUTH_BACKEND != AuthBackend.REDIS:
    raise RuntimeError(
        "EMAIL_OTP_LOGIN_ENABLED requires AUTH_BACKEND=redis "
        f"(got {AUTH_BACKEND}); OTP login mints redis-strategy sessions."
    )
```

Loud fail-fast at startup — the app refuses to boot on misconfig rather than
silently minting inconsistent sessions later. Import `AUTH_BACKEND` +
`AuthBackend` in `main.py` if not already present.

## Item 3 — E2E verify seam (double-gated, prod-impossible)

**Problem.** The happy-path E2E is `test.skip` because there is no way to read
the emailed code in tests. The Redis store keeps only the code **hash**, so a
raw Redis reader can't recover a submittable plaintext; and the e2e harness is
HTTP-only (`OnyxApiClient` over `localhost:3000/api`, no Redis client).

**Design — guarded test-only endpoint.**

- Gate: `_otp_test_seam_enabled()` → `DEV_MODE and EMAIL_OTP_TEST_SEAM_ENABLED`.
  New config `EMAIL_OTP_TEST_SEAM_ENABLED` in `app_configs.py`, default false.
  **Double-gate** = impossible in prod: production never sets `DEV_MODE`, and a
  single stray env var can't expose codes.
- Store: `issue_code()` additionally stashes plaintext under
  `otp_login:test_code:<email>` (same TTL as the hash) **only when**
  `_otp_test_seam_enabled()`. Off-gate, no plaintext is ever written.
- Route: `GET /auth/otp/test/last-code?email=` in `otp_login.py`. The **route
  body** re-checks the gate and returns a bare `Response(status_code=404)` when
  off — never trusts the mount alone (a hidden test endpoint returns a plain
  404, not an `OnyxError` envelope, so it is indistinguishable from a
  nonexistent route). On-gate, returns the stashed plaintext (`{"code": "..."}`)
  or the same bare 404 if none is present.
- E2E: un-skip `email_otp_login.spec.ts`. Flow: fill email → "Email me a login
  code" → read plaintext via the new endpoint through `OnyxApiClient` → fill
  code → "Sign In" → assert redirect to `/app/skills`.
- Production-readiness assertion: extend the existing readiness gate to require
  both the seam flags OFF in prod (ties into `EMAIL_OTP_TEST_SEAM_ENABLED` and
  the `DEV_MODE`-off invariant).

## Testing

Scoped only (per repo convention):

- `backend/tests/unit/onyx/auth` — verify IP limit (under limit passes, over
  limit raises `OTP_RATE_LIMITED`, Redis error fails open); seam gate
  (plaintext stashed only when both flags on; absent when either off).
- `backend/tests/unit/onyx/server/auth` — `otp_verify` calls the IP limit;
  test-code endpoint 404s when gate off, returns code when on; mount guard
  raises `RuntimeError` when `AUTH_BACKEND != redis` and flag on.
- `uv run ty check` (strict).
- FE: `oxfmt` (never prettier). Un-skipped spec compiles/lints.
- `graphify update .` after code changes.

## Constraints (repo conventions)

- Raise `OnyxError`, never `HTTPException`. Codes in
  `error_handling/error_codes.py` (`OTP_RATE_LIMITED` reused).
- No `response_model=`.
- Never log the OTP code or hash.
- Tenant-scoped DB sessions; EE via `fetch_ee_implementation_or_noop` (no EE
  overlay expected for this slice).
- Atomic commits. Finish via `superpowers:finishing-a-development-branch`.
