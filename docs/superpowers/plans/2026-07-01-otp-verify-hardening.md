# OTP Verify-Hardening Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Harden the shipped email-OTP login with a verify-side per-IP rate limit, an `AUTH_BACKEND==redis` fail-fast at mount, and a double-gated (prod-impossible) E2E verify seam.

**Architecture:** Three additive changes behind the existing `EMAIL_OTP_LOGIN_ENABLED` flag (default OFF). Item 1 mirrors `enforce_otp_request_rate_limit` as an IP-only verify limiter. Item 2 raises at router-mount time. Item 3 stores plaintext under a separate Redis key only when `DEV_MODE and EMAIL_OTP_TEST_SEAM_ENABLED`, exposes it via a guarded HTTP endpoint, asserts both off in production-readiness, and un-skips the Playwright spec.

**Tech Stack:** Python 3.11, FastAPI, redis-py (async), Pydantic; Playwright (TypeScript) for E2E.

## Global Constraints

- Raise `OnyxError`, never `HTTPException`. Codes in `backend/onyx/error_handling/error_codes.py`. Reuse `OnyxErrorCode.OTP_RATE_LIMITED`.
- No `response_model=` on routes.
- **Never log the OTP code or its hash.**
- Strict types — `uv run ty check` (basedpyright strict) must pass on touched files.
- Rate-limiters **fail OPEN** on Redis error, by design (runbook fact — do not "fix").
- Verify keeps **no captcha** (intentional asymmetry, commit `4ae461ac7`); this slice only adds the IP throttle.
- Scoped tests only: `backend/tests/unit/onyx/auth`, `backend/tests/unit/onyx/server/auth`, `backend/tests/unit/onyx/configs`.
- FE formatter is `oxfmt` (never prettier).
- Run `graphify update .` after code changes.
- Atomic commits. Finish via `superpowers:finishing-a-development-branch`.

Branch: `feat/otp-verify-hardening` (already created off `main`, spec committed).

---

### Task 1: Verify-side per-IP rate limit

**Files:**

- Modify: `backend/onyx/configs/app_configs.py` (after line 198, in the EMAIL_OTP block)
- Modify: `backend/onyx/auth/otp_rate_limit.py`
- Modify: `backend/onyx/server/auth/otp_login.py::otp_verify`
- Test: `backend/tests/unit/onyx/auth/test_otp_rate_limit.py`

**Interfaces:**

- Consumes: `get_async_redis_connection`, `get_client_ip`, `OnyxError`, `OnyxErrorCode.OTP_RATE_LIMITED` (all already imported in `otp_rate_limit.py`).
- Produces: `async def enforce_otp_verify_rate_limit(request: Request) -> None` — raises `OnyxError(OTP_RATE_LIMITED)` when the caller IP exceeds `EMAIL_OTP_VERIFY_ATTEMPTS_PER_IP_PER_HOUR` in the current hour bucket; returns `None` otherwise and on any Redis error (fail-open). New Redis key prefix `otp_verify_rate:`.

- [ ] **Step 1: Add the config knob**

In `backend/onyx/configs/app_configs.py`, immediately after the existing `EMAIL_OTP_REQUESTS_PER_IP_PER_HOUR` block (ends line 199), add:

```python
EMAIL_OTP_VERIFY_ATTEMPTS_PER_IP_PER_HOUR = int(
    os.environ.get("EMAIL_OTP_VERIFY_ATTEMPTS_PER_IP_PER_HOUR") or 60
)
```

- [ ] **Step 2: Write the failing test**

Create `backend/tests/unit/onyx/auth/test_otp_rate_limit.py` (if a file already exists there, append these tests instead):

```python
from unittest.mock import AsyncMock
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from onyx.auth import otp_rate_limit
from onyx.error_handling.exceptions import OnyxError


def _fake_request(ip: str = "1.2.3.4") -> MagicMock:
    request = MagicMock()
    request.headers = {}
    request.client = MagicMock()
    request.client.host = ip
    return request


def _redis_returning(ip_count: int) -> AsyncMock:
    # pipeline().execute() -> [incr, expire] for the single IP bucket
    pipe = MagicMock()
    pipe.incr = MagicMock()
    pipe.expire = MagicMock()
    pipe.execute = AsyncMock(return_value=[ip_count, True])
    redis = MagicMock()
    redis.pipeline = MagicMock(return_value=pipe)
    return redis


@pytest.mark.asyncio
async def test_verify_rate_limit_under_cap_passes() -> None:
    with patch.object(
        otp_rate_limit, "get_async_redis_connection",
        AsyncMock(return_value=_redis_returning(3)),
    ), patch.object(
        otp_rate_limit, "EMAIL_OTP_VERIFY_ATTEMPTS_PER_IP_PER_HOUR", 60
    ):
        await otp_rate_limit.enforce_otp_verify_rate_limit(_fake_request())


@pytest.mark.asyncio
async def test_verify_rate_limit_over_cap_raises() -> None:
    with patch.object(
        otp_rate_limit, "get_async_redis_connection",
        AsyncMock(return_value=_redis_returning(61)),
    ), patch.object(
        otp_rate_limit, "EMAIL_OTP_VERIFY_ATTEMPTS_PER_IP_PER_HOUR", 60
    ):
        with pytest.raises(OnyxError):
            await otp_rate_limit.enforce_otp_verify_rate_limit(_fake_request())


@pytest.mark.asyncio
async def test_verify_rate_limit_fails_open_on_redis_error() -> None:
    with patch.object(
        otp_rate_limit, "get_async_redis_connection",
        AsyncMock(side_effect=RuntimeError("redis down")),
    ):
        # Must NOT raise — losing rate-limiting beats blocking a real login.
        await otp_rate_limit.enforce_otp_verify_rate_limit(_fake_request())
```

- [ ] **Step 3: Run the test to verify it fails**

Run: `uv run pytest backend/tests/unit/onyx/auth/test_otp_rate_limit.py -xv`
Expected: FAIL — `AttributeError: module 'onyx.auth.otp_rate_limit' has no attribute 'enforce_otp_verify_rate_limit'`.

- [ ] **Step 4: Implement the verify limiter**

In `backend/onyx/auth/otp_rate_limit.py`:

1. Add the import near the existing config imports:

```python
from onyx.configs.app_configs import EMAIL_OTP_VERIFY_ATTEMPTS_PER_IP_PER_HOUR
```

2. Add a verify key prefix next to `_REDIS_KEY_PREFIX`:

```python
_VERIFY_REDIS_KEY_PREFIX = "otp_verify_rate:"
```

3. Add the helper and the enforcer (place after `enforce_otp_request_rate_limit`):

```python
def _verify_ip_bucket_key(ip: str) -> str:
    bucket = int(time.time() // _BUCKET_SECONDS)
    return f"{_VERIFY_REDIS_KEY_PREFIX}ip:{ip}:{bucket}"


async def enforce_otp_verify_rate_limit(request: Request) -> None:
    """Raise ``OnyxError(OTP_RATE_LIMITED)`` if the caller IP has made too many
    verify attempts this hour.

    IP-only: an attacker varies the email per request, so an email bucket would
    add nothing. Fails open if Redis is unavailable — losing rate-limiting on a
    single request beats dropping a legitimate login.
    """
    ip = _client_ip(request)
    ip_key = _verify_ip_bucket_key(ip)

    try:
        redis = await get_async_redis_connection()
        pipe = redis.pipeline()
        pipe.incr(ip_key)
        pipe.expire(ip_key, _BUCKET_SECONDS)
        ip_count_raw, _ = await pipe.execute()
        ip_count = int(ip_count_raw)
    except Exception as e:
        logger.error("OTP verify rate-limit Redis error: %s", e)
        return

    if ip_count > EMAIL_OTP_VERIFY_ATTEMPTS_PER_IP_PER_HOUR:
        logger.warning(
            "OTP verify rate limit exceeded for ip=%s count=%s", ip, ip_count
        )
        raise OnyxError(
            OnyxErrorCode.OTP_RATE_LIMITED,
            "Too many attempts from this network. Please wait before trying again.",
        )
```

4. Add `"enforce_otp_verify_rate_limit"` to `__all__`.

- [ ] **Step 5: Run the tests to verify they pass**

Run: `uv run pytest backend/tests/unit/onyx/auth/test_otp_rate_limit.py -xv`
Expected: PASS (all three).

- [ ] **Step 6: Wire the limiter into `otp_verify`**

In `backend/onyx/server/auth/otp_login.py`:

1. Add the import next to the existing `enforce_otp_request_rate_limit` import:

```python
from onyx.auth.otp_rate_limit import enforce_otp_verify_rate_limit
```

2. In `otp_verify`, replace the existing comment + first line so the limiter runs before `verify_code`:

```python
@router.post("/otp/verify")
async def otp_verify(body: OtpVerifyBody, request: Request) -> Response:
    email = _normalize(body.email)

    # Per-IP throttle so one IP can't brute-force across many emails. Captcha is
    # still intentionally OFF here (unlike otp_request): success requires
    # possession of a code emailed only to the eligible address, and
    # verify_code's per-code attempt cap bounds guessing against a single code.
    await enforce_otp_verify_rate_limit(request)

    result = await verify_code(email, body.code)
```

(Leave the rest of the function unchanged.)

- [ ] **Step 7: Run the auth + server/auth scoped suites**

Run: `uv run pytest backend/tests/unit/onyx/auth backend/tests/unit/onyx/server/auth -xv`
Expected: PASS.

- [ ] **Step 8: Type check**

Run: `uv run ty check backend/onyx/auth/otp_rate_limit.py backend/onyx/server/auth/otp_login.py`
Expected: no new errors.

- [ ] **Step 9: Commit**

```bash
git add backend/onyx/configs/app_configs.py backend/onyx/auth/otp_rate_limit.py backend/onyx/server/auth/otp_login.py backend/tests/unit/onyx/auth/test_otp_rate_limit.py
git commit -m "feat(auth): per-IP rate limit on OTP verify endpoint"
```

---

### Task 2: Fail-fast `AUTH_BACKEND == redis` at router mount

**Files:**

- Modify: `backend/onyx/main.py` (imports + the `if EMAIL_OTP_LOGIN_ENABLED:` block ~line 558)
- Test: `backend/tests/unit/onyx/server/auth/test_otp_mount_guard.py`

**Interfaces:**

- Consumes: `EMAIL_OTP_LOGIN_ENABLED` (already imported in `main.py` at line 43), `AUTH_BACKEND` + `AuthBackend` (to be imported).
- Produces: a module-level guard function `require_redis_backend_for_otp(otp_enabled: bool, auth_backend: AuthBackend) -> None` in `backend/onyx/auth/users.py` that raises `RuntimeError` when `otp_enabled` and `auth_backend != AuthBackend.REDIS`. Testing the guard in isolation avoids importing the whole FastAPI app.

- [ ] **Step 1: Write the failing test**

Create `backend/tests/unit/onyx/server/auth/test_otp_mount_guard.py`:

```python
import pytest

from onyx.auth.schemas import AuthBackend
from onyx.auth.users import require_redis_backend_for_otp


def test_guard_raises_when_otp_enabled_and_backend_not_redis() -> None:
    with pytest.raises(RuntimeError, match="AUTH_BACKEND=redis"):
        require_redis_backend_for_otp(True, AuthBackend.POSTGRES)


def test_guard_ok_when_otp_enabled_and_backend_redis() -> None:
    require_redis_backend_for_otp(True, AuthBackend.REDIS)


def test_guard_ok_when_otp_disabled_regardless_of_backend() -> None:
    require_redis_backend_for_otp(False, AuthBackend.POSTGRES)
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `uv run pytest backend/tests/unit/onyx/server/auth/test_otp_mount_guard.py -xv`
Expected: FAIL — `ImportError: cannot import name 'require_redis_backend_for_otp'`.

- [ ] **Step 3: Implement the guard in `users.py`**

In `backend/onyx/auth/users.py`, add near `get_or_create_user_and_login_via_otp` (which already imports `AuthBackend` context is available via `onyx.auth.schemas`). Add the import if absent:

```python
from onyx.auth.schemas import AuthBackend
```

Then add:

```python
def require_redis_backend_for_otp(
    otp_enabled: bool, auth_backend: AuthBackend
) -> None:
    """Fail fast if OTP login is enabled on a non-redis auth backend.

    OTP login mints sessions via the redis strategy (get_redis_strategy); a
    non-redis AUTH_BACKEND would produce sessions inconsistent with the rest of
    auth. Raise at mount time rather than failing silently at request time.
    """
    if otp_enabled and auth_backend != AuthBackend.REDIS:
        raise RuntimeError(
            "EMAIL_OTP_LOGIN_ENABLED requires AUTH_BACKEND=redis "
            f"(got {auth_backend.value}); OTP login mints redis-strategy sessions."
        )
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `uv run pytest backend/tests/unit/onyx/server/auth/test_otp_mount_guard.py -xv`
Expected: PASS (all three).

- [ ] **Step 5: Call the guard at mount time in `main.py`**

In `backend/onyx/main.py`:

1. Add imports near the other `onyx.configs.app_configs` / `onyx.auth` imports:

```python
from onyx.configs.app_configs import AUTH_BACKEND
from onyx.auth.users import require_redis_backend_for_otp
```

2. Change the flag-gated block (currently at ~line 558) to:

```python
    require_redis_backend_for_otp(EMAIL_OTP_LOGIN_ENABLED, AUTH_BACKEND)
    if EMAIL_OTP_LOGIN_ENABLED:
        include_router_with_global_prefix_prepended(application, otp_login_router)
```

(Guard runs unconditionally; it is a no-op when the flag is off.)

- [ ] **Step 6: Type check**

Run: `uv run ty check backend/onyx/auth/users.py backend/onyx/main.py`
Expected: no new errors.

- [ ] **Step 7: Commit**

```bash
git add backend/onyx/auth/users.py backend/onyx/main.py backend/tests/unit/onyx/server/auth/test_otp_mount_guard.py
git commit -m "feat(auth): fail fast when OTP login enabled on non-redis AUTH_BACKEND"
```

---

### Task 3: E2E verify seam — plaintext stash, guarded endpoint, readiness gate

**Files:**

- Modify: `backend/onyx/configs/app_configs.py` (new `EMAIL_OTP_TEST_SEAM_ENABLED`)
- Modify: `backend/onyx/auth/otp_store.py` (gate helper + conditional plaintext stash)
- Modify: `backend/onyx/server/auth/otp_login.py` (new guarded `GET /auth/otp/test/last-code`)
- Modify: `backend/onyx/configs/production_readiness.py::_check_security` (assert seam off)
- Test: `backend/tests/unit/onyx/auth/test_otp_store.py`, `backend/tests/unit/onyx/server/auth/test_otp_test_seam.py`, `backend/tests/unit/onyx/configs/test_production_readiness.py`

**Interfaces:**

- Consumes: `DEV_MODE` (`onyx.configs.app_configs`), `get_async_redis_connection`, `EMAIL_OTP_CODE_TTL_SECONDS`.
- Produces:
  - `EMAIL_OTP_TEST_SEAM_ENABLED: bool` in `app_configs.py`.
  - `otp_store._otp_test_seam_enabled() -> bool` → `DEV_MODE and EMAIL_OTP_TEST_SEAM_ENABLED`.
  - `otp_store._test_code_key(email) -> str` → `otp_login:test_code:<email>`.
  - `async otp_store.read_test_code(email) -> str | None` — returns stashed plaintext or `None`; raises nothing.
  - `GET /auth/otp/test/last-code?email=` — bare `Response(status_code=404)` when gate off or no code; `{"code": "..."}` (200) when present.

- [ ] **Step 1: Add the config knob**

In `backend/onyx/configs/app_configs.py`, in the EMAIL_OTP block (after the Task 1 knob), add:

```python
# Test-only seam to read the issued OTP plaintext out-of-band in E2E. Double
# gated with DEV_MODE so it can never activate in production.
EMAIL_OTP_TEST_SEAM_ENABLED = (
    os.environ.get("EMAIL_OTP_TEST_SEAM_ENABLED", "").lower() == "true"
)
```

- [ ] **Step 2: Write the failing store test**

Create/append `backend/tests/unit/onyx/auth/test_otp_store.py`:

```python
from unittest.mock import AsyncMock
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from onyx.auth import otp_store


def _fake_redis() -> MagicMock:
    redis = MagicMock()
    redis.set = AsyncMock()
    redis.get = AsyncMock(return_value=None)
    redis.delete = AsyncMock()
    return redis


@pytest.mark.asyncio
async def test_issue_code_stashes_plaintext_only_when_seam_on() -> None:
    redis = _fake_redis()
    with patch.object(
        otp_store, "get_async_redis_connection", AsyncMock(return_value=redis)
    ), patch.object(otp_store, "_otp_test_seam_enabled", return_value=True):
        await otp_store.issue_code("user@example.com")

    keys_set = [call.args[0] for call in redis.set.call_args_list]
    assert "otp_login:test_code:user@example.com" in keys_set


@pytest.mark.asyncio
async def test_issue_code_no_plaintext_when_seam_off() -> None:
    redis = _fake_redis()
    with patch.object(
        otp_store, "get_async_redis_connection", AsyncMock(return_value=redis)
    ), patch.object(otp_store, "_otp_test_seam_enabled", return_value=False):
        await otp_store.issue_code("user@example.com")

    keys_set = [call.args[0] for call in redis.set.call_args_list]
    assert "otp_login:test_code:user@example.com" not in keys_set


@pytest.mark.asyncio
async def test_read_test_code_returns_none_when_seam_off() -> None:
    with patch.object(otp_store, "_otp_test_seam_enabled", return_value=False):
        assert await otp_store.read_test_code("user@example.com") is None
```

- [ ] **Step 3: Run the test to verify it fails**

Run: `uv run pytest backend/tests/unit/onyx/auth/test_otp_store.py -xv`
Expected: FAIL — `AttributeError: ... has no attribute '_otp_test_seam_enabled'`.

- [ ] **Step 4: Implement the seam in `otp_store.py`**

In `backend/onyx/auth/otp_store.py`:

1. Add imports:

```python
from onyx.configs.app_configs import DEV_MODE
from onyx.configs.app_configs import EMAIL_OTP_TEST_SEAM_ENABLED
```

2. Add prefix + helpers (near the other `_*_KEY_PREFIX` and `_code_key`):

```python
_TEST_CODE_KEY_PREFIX = "otp_login:test_code:"


def _otp_test_seam_enabled() -> bool:
    # Double gated: DEV_MODE is never set in production, and the explicit flag
    # must also be on. Either being off disables plaintext capture entirely.
    return DEV_MODE and EMAIL_OTP_TEST_SEAM_ENABLED


def _test_code_key(email: str) -> str:
    return f"{_TEST_CODE_KEY_PREFIX}{email}"
```

3. In `issue_code`, after the existing `await redis.delete(_attempts_key(email))` line, before `return code`, add:

```python
    if _otp_test_seam_enabled():
        await redis.set(
            _test_code_key(email), code, ex=EMAIL_OTP_CODE_TTL_SECONDS
        )
```

4. Add the reader:

```python
async def read_test_code(email: str) -> str | None:
    """Return the stashed plaintext OTP for E2E, or None. Gated + never in prod."""
    if not _otp_test_seam_enabled():
        return None
    redis = await get_async_redis_connection()
    stored = await redis.get(_test_code_key(email))
    if stored is None:
        return None
    return stored.decode("utf-8") if isinstance(stored, bytes) else str(stored)
```

- [ ] **Step 5: Run the store test to verify it passes**

Run: `uv run pytest backend/tests/unit/onyx/auth/test_otp_store.py -xv`
Expected: PASS.

- [ ] **Step 6: Write the failing endpoint test**

Create `backend/tests/unit/onyx/server/auth/test_otp_test_seam.py`:

```python
from unittest.mock import AsyncMock
from unittest.mock import patch

import pytest
from fastapi import Request

from onyx.server.auth import otp_login


def _get_request() -> Request:
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/auth/otp/test/last-code",
        "headers": [],
        "query_string": b"email=user@example.com",
    }
    return Request(scope)


@pytest.mark.asyncio
async def test_last_code_404_when_seam_off() -> None:
    with patch.object(
        otp_login, "read_test_code", AsyncMock(return_value=None)
    ):
        resp = await otp_login.otp_test_last_code("user@example.com")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_last_code_returns_code_when_present() -> None:
    with patch.object(
        otp_login, "read_test_code", AsyncMock(return_value="123456")
    ):
        resp = await otp_login.otp_test_last_code("user@example.com")
    assert resp.status_code == 200
    assert b"123456" in resp.body
```

- [ ] **Step 7: Run it to verify it fails**

Run: `uv run pytest backend/tests/unit/onyx/server/auth/test_otp_test_seam.py -xv`
Expected: FAIL — `AttributeError: ... has no attribute 'otp_test_last_code'`.

- [ ] **Step 8: Implement the guarded endpoint**

In `backend/onyx/server/auth/otp_login.py`:

1. Add imports:

```python
from fastapi import Query
from fastapi.responses import JSONResponse
from onyx.auth.otp_store import read_test_code
```

2. Add the route (bare 404, never an `OnyxError` envelope, so it is indistinguishable from a nonexistent route when the seam is off):

```python
@router.get("/otp/test/last-code")
async def otp_test_last_code(
    email: str = Query(..., max_length=_MAX_EMAIL_CHARS),
) -> Response:
    # Test-only seam. read_test_code returns None unless DEV_MODE and
    # EMAIL_OTP_TEST_SEAM_ENABLED are both set, so this is a plain 404 in prod.
    code = await read_test_code(_normalize(email))
    if code is None:
        return Response(status_code=404)
    return JSONResponse({"code": code})
```

- [ ] **Step 9: Run the endpoint test to verify it passes**

Run: `uv run pytest backend/tests/unit/onyx/server/auth/test_otp_test_seam.py -xv`
Expected: PASS.

- [ ] **Step 10: Write the failing readiness test**

Append to `backend/tests/unit/onyx/configs/test_production_readiness.py`:

```python
def test_seam_flag_flagged_in_full_production() -> None:
    env = _valid_full_production_env()
    env["EMAIL_OTP_TEST_SEAM_ENABLED"] = "true"
    report = build_full_production_readiness_report(env)
    _assert_issue(
        report,
        ProductionReadinessCategory.SECURITY,
        ("EMAIL_OTP_TEST_SEAM_ENABLED",),
    )
```

- [ ] **Step 11: Run it to verify it fails**

Run: `uv run pytest backend/tests/unit/onyx/configs/test_production_readiness.py::test_seam_flag_flagged_in_full_production -xv`
Expected: FAIL — no such issue in report.

- [ ] **Step 12: Add the readiness assertion**

In `backend/onyx/configs/production_readiness.py::_check_security` (after the `ALLOW_SELF_SERVE_TENANT_CREATION` block, ~line 370), add:

```python
    if _is_true(env, "EMAIL_OTP_TEST_SEAM_ENABLED"):
        _add_issue(
            issues,
            ProductionReadinessCategory.SECURITY,
            ("EMAIL_OTP_TEST_SEAM_ENABLED",),
            "Full production must never expose the OTP test seam: "
            "EMAIL_OTP_TEST_SEAM_ENABLED must be unset or false.",
        )
```

- [ ] **Step 13: Run all three scoped suites**

Run: `uv run pytest backend/tests/unit/onyx/auth backend/tests/unit/onyx/server/auth backend/tests/unit/onyx/configs/test_production_readiness.py -xv`
Expected: PASS.

- [ ] **Step 14: Type check**

Run: `uv run ty check backend/onyx/auth/otp_store.py backend/onyx/server/auth/otp_login.py backend/onyx/configs/production_readiness.py`
Expected: no new errors.

- [ ] **Step 15: Commit**

```bash
git add backend/onyx/configs/app_configs.py backend/onyx/auth/otp_store.py backend/onyx/server/auth/otp_login.py backend/onyx/configs/production_readiness.py backend/tests/unit/onyx/auth/test_otp_store.py backend/tests/unit/onyx/server/auth/test_otp_test_seam.py backend/tests/unit/onyx/configs/test_production_readiness.py
git commit -m "feat(auth): double-gated E2E seam to read issued OTP plaintext"
```

---

### Task 4: Un-skip the E2E verify spec

**Files:**

- Modify: `web/tests/e2e/auth/email_otp_login.spec.ts`

**Interfaces:**

- Consumes: `GET /auth/otp/test/last-code?email=` from Task 3 (via Playwright `page.request`).
- Produces: an executing (non-skipped) happy-path spec. Requires the backend under test to run with `DEV_MODE=true` and `EMAIL_OTP_TEST_SEAM_ENABLED=true` and `EMAIL_OTP_LOGIN_ENABLED=true` (document this in the spec header).

- [ ] **Step 1: Rewrite the spec to exercise the verify half**

Replace the body of `web/tests/e2e/auth/email_otp_login.spec.ts` with:

```typescript
import { test, expect } from "@playwright/test";

// Email-OTP passwordless login happy path.
//
// Requires the backend under test to run with:
//   EMAIL_OTP_LOGIN_ENABLED=true DEV_MODE=true EMAIL_OTP_TEST_SEAM_ENABLED=true
// The double-gated test seam (GET /auth/otp/test/last-code) exposes the issued
// plaintext code out-of-band; it 404s unless both DEV_MODE and the seam flag are
// set, so it can never activate in production.

const OTP_EMAIL = "admin_user@example.com";

async function readTestOtpCode(
  request: import("@playwright/test").APIRequestContext,
  email: string,
): Promise<string> {
  const res = await request.get(
    `/api/auth/otp/test/last-code?email=${encodeURIComponent(email)}`,
  );
  expect(
    res.ok(),
    `OTP test seam returned ${res.status()}; is the backend running with ` +
      `DEV_MODE=true and EMAIL_OTP_TEST_SEAM_ENABLED=true?`,
  ).toBeTruthy();
  const body = (await res.json()) as { code: string };
  return body.code;
}

test.describe("Email OTP login flow", () => {
  test("invited user signs in via email OTP", async ({ page }) => {
    await page.goto("/auth/login");
    await page.getByTestId("otp-email").fill(OTP_EMAIL);
    await page.getByRole("button", { name: "Email me a login code" }).click();
    await expect(page.getByTestId("otp-code")).toBeVisible();

    const code = await readTestOtpCode(page.request, OTP_EMAIL);
    await page.getByTestId("otp-code").fill(code);
    await page.getByRole("button", { name: "Sign In" }).click();
    await expect(page).toHaveURL(/\/app\/skills/);
  });
});
```

Note: keep the exact `getByTestId` / button names that were in the original skipped spec (`otp-email`, `otp-code`, "Email me a login code", "Sign In"). If the merged `EmailOtpForm` uses different labels, match the component — verify against `web/src/**/EmailOtpForm*` before finalizing.

- [ ] **Step 2: Format with oxfmt**

Run: `cd web && npx oxfmt tests/e2e/auth/email_otp_login.spec.ts`
Expected: file formatted, no diff complaints.

- [ ] **Step 3: Type-check the web spec**

Run: `cd web && npm run types:check`
Expected: PASS (no TS errors in the spec).

- [ ] **Step 4: Commit**

```bash
git add web/tests/e2e/auth/email_otp_login.spec.ts
git commit -m "test(auth): un-skip email-OTP verify happy path via test seam"
```

---

### Task 5: Final verification + graph update

- [ ] **Step 1: Run the full scoped backend suites touched by this slice**

Run: `uv run pytest backend/tests/unit/onyx/auth backend/tests/unit/onyx/server/auth backend/tests/unit/onyx/configs/test_production_readiness.py -xv`
Expected: all PASS.

- [ ] **Step 2: Type check the whole touched set**

Run: `uv run ty check backend/onyx/auth/otp_rate_limit.py backend/onyx/auth/otp_store.py backend/onyx/auth/users.py backend/onyx/server/auth/otp_login.py backend/onyx/main.py backend/onyx/configs/production_readiness.py`
Expected: no new errors.

- [ ] **Step 3: Lint/format backend**

Run: `uv run ruff check --fix backend/onyx/auth backend/onyx/server/auth backend/onyx/configs && uv run ruff format backend/onyx/auth backend/onyx/server/auth backend/onyx/configs`
Expected: clean; commit any formatting churn.

- [ ] **Step 4: Update the knowledge graph**

Run: `graphify update .`

- [ ] **Step 5: Finish the branch**

Invoke `superpowers:finishing-a-development-branch` to decide merge/PR/cleanup.

---

## Self-Review Notes

- **Spec coverage:** Item 1 → Task 1; Item 2 → Task 2; Item 3 (store stash + endpoint + readiness) → Task 3; E2E un-skip → Task 4; verification/graph/finish → Task 5. All spec sections mapped.
- **Preserve-as-is:** request limiter untouched; verify captcha stays off (Task 1 Step 6 comment); fail-open behavior mirrored (Task 1 Step 4).
- **Type consistency:** `enforce_otp_verify_rate_limit(request)`, `require_redis_backend_for_otp(otp_enabled, auth_backend)`, `_otp_test_seam_enabled()`, `read_test_code(email)`, `otp_test_last_code(email)` — names identical across definition, tests, and call sites.
- **Never-log invariant:** no step logs `code`/`hash`; rate-limit logs use IP + count only.
