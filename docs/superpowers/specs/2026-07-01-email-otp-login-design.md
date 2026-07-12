# Email-OTP login (passwordless) for existing / invited users

**Date:** 2026-07-01
**Status:** Approved (design)

## Goal

Add **email one-time-passcode (OTP)** as an additional, passwordless login
method. A user enters their email, receives a 6-digit code by email, enters
the code, and is signed in — no password required. This lets invited users
(both new and existing) sign in without ever completing an explicit
password-signup step.

## Scope & non-goals

**In scope.** A new login path that authenticates users who **already
exist or have already been invited**. It is purely additive:

- Password login and OAuth/OIDC/SAML are untouched.
- Invite-only enforcement is unchanged. OTP **does not provision** a new
  tenant and does not create any new "whitelist". Only emails that already
  resolve to a tenant (active mapping or a pending invite) can obtain a code.
- New and existing users both get it once the feature flag is on.

**Out of scope (explicit non-goals).**

- OTP does **not** provision a company tenant. A whitelisted admin is still
  provisioned through the existing operator/invite flow
  (`ee/onyx/server/tenants/operator_api.py`); OTP only lets them log in
  without a password afterward.
- No domain whitelist, no `domain → tenant` registry, no change to
  `ALLOW_SELF_SERVE_TENANT_CREATION` (stays `false`; production-readiness
  invariant preserved).
- No operator-dashboard UI changes.
- Not embedding a code directly in the operator invite email (possible
  fast-follow — see Follow-ups).
- No SMS / alternative channels. No removal of password login.

## Background — how login and tenancy work today

(All references verified against the current tree.)

- **Auth backends** are wired in `backend/onyx/auth/users.py:1500-1513`:
  a module-level `auth_backend = AuthenticationBackend(...)` over a shared
  `cookie_transport`, with a Redis / Postgres / JWT strategy chosen by
  `AUTH_BACKEND`. FastAPI-Users' login route internally calls
  `auth_backend.login(strategy, user)` (writes the session cookie) and then
  `UserManager.on_after_login(...)`.
- **Tenant is resolved from email** at login. `on_after_login`
  (`users.py:950-967`) pins the `onyx_tid` (`TENANT_ID_COOKIE_NAME`) cookie
  via `get_tenant_id_for_email` so later requests resolve the tenant schema.
  This step is **mandatory** in multi-tenant mode.
- **email → tenant mapping** lives in `UserTenantMapping`
  (`backend/onyx/db/models.py:5427`, `public` schema). `get_tenant_id_for_email`
  (`ee/onyx/server/tenants/user_mapping.py:23-69`) returns the active mapping,
  else activates the first pending (invited) one, else raises
  `UserNotExists`. **This is our eligibility signal.**
- **JIT user creation without a password** already exists:
  `_get_or_create_user_from_jwt` (`users.py:1692-1747`) calls
  `user_manager.create(UserCreate(email=..., password=generate_password(),
is_verified=True), request=request)`. That `create()` path runs all the
  existing gates (`verify_email_domain`, `verify_email_is_invited`, tenant
  resolution, role default: first user in a tenant → ADMIN else BASIC). We
  reuse this shape verbatim.
- **Email** flows through one choke point, `send_email()` in
  `backend/onyx/auth/email_utils.py` (Resend transport;
  `EMAIL_CONFIGURED = bool(RESEND_API_KEY)`), with `build_html_email(...)`
  for the shared HTML shell.
- **Abuse-resistant unauthenticated endpoint precedent:**
  `backend/onyx/server/auth/request_access.py` +
  `request_access_rate_limit.py` (per-IP + per-email Redis pipeline). Login
  is additionally captcha-gated via `LoginCaptchaMiddleware` /
  `verify_captcha_token` (`onyx/auth/captcha.py`).
- **Errors:** raise `OnyxError(OnyxErrorCode.X, ...)`, never `HTTPException`
  (`backend/CLAUDE.md`). Codes live in
  `backend/onyx/error_handling/error_codes.py`.

## Architecture

Two new unauthenticated endpoints on the OSS auth surface, plus a small
Redis-backed code store, one new email template, and a login-page affordance.
No new database schema. Everything else is reuse.

```
[Login page]
   │  enter email
   ▼
POST /auth/otp/request  ──►  captcha + rate-limit
   │                          eligible? (get_tenant_id_for_email resolves)
   │                            yes → make code, store hash+TTL in Redis, send email
   │                            no  → do nothing
   └── always 200 generic ("If your account is eligible, a code was sent")
   │
   │  enter code
   ▼
POST /auth/otp/verify   ──►  check hash + TTL + attempt-cap  (else OnyxError)
   │                          resolve tenant (activate pending invite)
   │                          get-or-JIT-create user (generate_password, is_verified)
   │                          auth_backend.login(strategy, user)  → Set-Cookie
   │                          user_manager.on_after_login(...)     → onyx_tid cookie
   └── 200 + session cookies (identical to password-login success)
```

### Unit boundaries

- **`backend/onyx/auth/otp_store.py`** — code lifecycle, pure of HTTP.
  `issue_code(email) -> str`, `verify_code(email, code) -> bool`.
  Stores only `hash(code)` (sha256) + an attempt counter in Redis under a
  dedicated prefix, TTL = `EMAIL_OTP_CODE_TTL_SECONDS` (default 600). Uses the
  shared/global Redis client (login is pre-tenant, same as signup rate limit).
  One-time: a correct verify deletes the key; the attempt counter burns the
  key at `EMAIL_OTP_MAX_ATTEMPTS` (default 5).
- **`backend/onyx/auth/otp_rate_limit.py`** — `enforce_otp_request_rate_limit(
request, email)`, a direct clone of `request_access_rate_limit.py`'s
  per-IP + per-email Redis-pipeline shape. Defaults: 5 / email / hour,
  20 / IP / hour (env-tunable).
- **`backend/onyx/auth/email_utils.py`** — add
  `send_login_code_email(user_email, code)` built on `build_html_email` +
  `send_email` (mirrors `send_user_verification_email`). No template engine.
- **`backend/onyx/server/auth/otp_login.py`** — the two endpoints
  (`APIRouter`, mirrors `request_access.py`'s file placement). Thin: validate
  Pydantic body, call captcha + rate-limit + store + user/session helpers.
- **`backend/onyx/auth/users.py`** — one small helper reused by verify:
  `get_or_create_user_and_login(email, request) -> Response` that resolves
  tenant, JIT-creates via the existing `create()` path if absent, then
  `auth_backend.login` + `on_after_login`. Factor the session-establishment
  out of the shared login logic so both the JWT path and OTP can call it (the
  JWT path already does the create half; only the login half is new).

### Request body models (Pydantic, per `backend/CLAUDE.md`)

- `OtpRequestBody { email: EmailStr; captcha_token: str | None }`
- `OtpVerifyBody { email: EmailStr; code: str }`

### Router mounting

Mount the OTP router in `backend/onyx/main.py get_application()` alongside the
FastAPI-Users auth router, under `AuthType.BASIC` / `AuthType.CLOUD` (~`:556`),
and only when `EMAIL_OTP_LOGIN_ENABLED`.

## Config

Add to `backend/onyx/configs/app_configs.py` (Auth Configs section), same
plain `os.environ.get` pattern as neighbours:

- `EMAIL_OTP_LOGIN_ENABLED = os.environ.get("EMAIL_OTP_LOGIN_ENABLED", "").lower() == "true"`
- `EMAIL_OTP_CODE_TTL_SECONDS` (default 600)
- `EMAIL_OTP_MAX_ATTEMPTS` (default 5)
- `EMAIL_OTP_REQUESTS_PER_EMAIL_PER_HOUR` (default 5)
- `EMAIL_OTP_REQUESTS_PER_IP_PER_HOUR` (default 20)

Hard dependency: OTP requires `EMAIL_CONFIGURED` (Resend). If
`EMAIL_OTP_LOGIN_ENABLED` is true but email isn't configured, the router is
not mounted and `/auth/type` reports the feature off (log a warning at
startup).

## Error codes

Add to `backend/onyx/error_handling/error_codes.py`:

- `OTP_INVALID_OR_EXPIRED = ("OTP_INVALID_OR_EXPIRED", 400)`
- `OTP_TOO_MANY_ATTEMPTS = ("OTP_TOO_MANY_ATTEMPTS", 429)`
- `OTP_RATE_LIMITED = ("OTP_RATE_LIMITED", 429)`

The **request** endpoint never reveals eligibility — it returns a generic
`200` whether or not a code was sent (anti-enumeration). These error codes are
only raised by **verify** and by the rate limiter.

## Security

- **Anti-enumeration.** For a given, non-rate-limited request,
  `/auth/otp/request` returns the same generic `200` whether or not the email
  is eligible — it never discloses whether the email exists / is invited. The
  only non-`200` from request is the eligibility-independent rate-limit
  (`OTP_RATE_LIMITED`, per-IP + per-email) or captcha failure, neither of
  which leaks membership (an ineligible email hits the same limit as an
  eligible one). Response timing is kept uniform — the email send is
  fire-and-forget so the eligible path doesn't run visibly longer.
- **Invite-only preserved.** A code is issued only when
  `get_tenant_id_for_email(email)` resolves. Even if an attacker forged a
  code, verify re-resolves the tenant and JIT-create runs the existing
  invite gates — an un-invited email cannot mint a session or a tenant.
- **Code hardness.** 6-digit numeric code, compared as `sha256` hash
  (never stored/logged in clear), single-use, 10-minute TTL, 5-attempt cap
  then burned. Codes are generated with `secrets` (CSPRNG).
- **Rate limiting.** Per-IP + per-email on request (Redis pipeline). Verify
  is bounded by the per-code attempt cap.
- **Captcha.** `/auth/otp/request` calls `verify_captcha_token` (same
  `CaptchaAction` gate as login) when captcha is enabled.
- **No secret in logs.** Never log the code or the hash; the Resend send is
  the only place the code leaves the process.
- **MT correctness.** verify goes through `on_after_login`, so `onyx_tid` is
  pinned exactly as password login does — no cross-tenant leak, no default-
  schema fallback. We deliberately reuse the single provisioning-vs-lookup
  path (lookup only) to avoid the 2026-06-23 "DB outage looked like
  user-not-found" class of bug (`user_mapping.py:53-60`).

## Frontend

`web/src/app/auth/login/`:

- `GET /auth/type` (`backend/onyx/server/manage/get_state.py:73-89`) gains
  `email_otp_login_enabled: bool`; mirror it in `AuthTypeMetadata`
  (`web/src/lib/userSS.ts` / `web/src/hooks/useAuthTypeMetadata.ts`). **No new
  `AuthType` enum value** — OTP is not a redirect-to-IdP flow, so we do not
  touch `getAuthUrlSS`'s switch.
- Under `BASIC` / `CLOUD`, when `email_otp_login_enabled`, `LoginPage.tsx`
  renders an "Email me a login code" affordance beside `EmailPasswordForm`
  (coexists with the OAuth button + password form).
- Two-step client flow: submit email → show code-entry field → submit code
  → on success `window.location.href = "/app/skills"` (same as
  `EmailPasswordForm` success; honor a validated `nextUrl`).
- `web/src/lib/user.ts`: `requestLoginCode(email)` →
  `POST /api/auth/otp/request`; `verifyLoginCode(email, code)` →
  `POST /api/auth/otp/verify`. Map `OTP_INVALID_OR_EXPIRED`,
  `OTP_TOO_MANY_ATTEMPTS`, `OTP_RATE_LIMITED` to inline messages (same
  pattern as `EMAIL_NOT_ON_ALLOWLIST` handling at
  `EmailPasswordForm.tsx:128`).

## Testing

Scope: `backend/tests/unit/onyx/auth` (+ `.../server/auth`). Follow the
`scoped-tests` skill.

- **`otp_store`**: issue → verify happy path; wrong code increments attempts;
  6th attempt burns the key → `OTP_TOO_MANY_ATTEMPTS`; expiry past TTL →
  `OTP_INVALID_OR_EXPIRED`; correct verify is single-use (second use fails);
  code never stored in clear (assert stored value ≠ code).
- **request endpoint**: eligible email → `send_email` called once + generic
  200; ineligible email → **no** `send_email` + identical generic 200
  (anti-enumeration); over-limit → `OTP_RATE_LIMITED`; captcha failure path.
- **verify endpoint**: valid code + existing user → session cookie set,
  `on_after_login` invoked (assert `onyx_tid` set in MT); valid code +
  invited-but-no-user-row → JIT user created via `create()` then logged in;
  invalid/expired → error, no cookie.
- **email**: `send_login_code_email` builds the Resend payload with the code
  in the body (monkeypatch `requests.post`, mirror `test_email.py`).
- Feature-flag off → router not mounted (404) and `/auth/type` reports off.

## Rollout

- Ship behind `EMAIL_OTP_LOGIN_ENABLED` (default off). Enable per-env once
  `RESEND_API_KEY` is confirmed set.
- Additive and backward-compatible: existing password/OAuth users are
  unaffected whether the flag is on or off.
- No DB migration, no data backfill, no config invariant change.

## Verification

```bash
uv run pytest backend/tests/unit/onyx/auth backend/tests/unit/onyx/server/auth -xv
uv run ty check
uv run ruff check --fix && uv run ruff format
cd web && npm run types:check && npm run lint
```

Live smoke: with `EMAIL_OTP_LOGIN_ENABLED=true` + a real `RESEND_API_KEY`,
request a code as an invited user, confirm the email arrives, verify the
code, land in `/app/skills` inside the correct tenant.

## Follow-ups (not this slice)

- Operator invite email offers a one-click "sign in with a code" instead of
  the password-set link.
- Operator-dashboard visibility into OTP logins.
- Optional: remember-device / longer-lived trusted sessions.
