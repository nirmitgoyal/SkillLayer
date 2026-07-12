# Email-OTP Login Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add email one-time-passcode (OTP) as an additive, passwordless login method for existing/invited users — enter email, get a 6-digit code, enter it, you're signed in.

**Architecture:** Two new unauthenticated backend endpoints (`POST /auth/otp/request`, `POST /auth/otp/verify`) on the OSS auth surface. Request issues a hashed code into Redis (TTL, one-time, attempt-capped) and emails it via the existing Resend `send_email` choke point; verify checks the code, resolves the tenant exactly like password `authenticate()`, JIT-creates the user via the existing `UserManager.create` path if needed, and establishes the normal cookie session via `auth_backend.login` + `on_after_login`. Frontend adds an "Email me a login code" two-step form beside the password form, gated by a new `/auth/type` flag. No provisioning, no new DB schema, no change to invite-only invariants.

**Tech Stack:** FastAPI + fastapi-users, Redis (`get_async_redis_connection`), Resend email, SQLAlchemy (async, tenant-scoped sessions), Next.js + Formik + SWR, Oxc `oxfmt`.

## Global Constraints

- **Errors:** raise `OnyxError(OnyxErrorCode.X, ...)`, never `HTTPException`. Add codes to `backend/onyx/error_handling/error_codes.py` (tuple form `NAME = ("NAME", http_status)`).
- **No `response_model=`** on routes — annotate the return type instead (`backend/onyx/server/CLAUDE.md`).
- **Strict types:** annotate everything; CI runs `basedpyright` strict on touched files.
- **DB access** goes through tenant-scoped sessions; don't inline `session.query` in `server/`. Reuse the auth helpers in `users.py`.
- **EE indirection:** reach tenant code only via `fetch_ee_implementation_or_noop(...)`, never a direct `ee.onyx...` import.
- **Email requires Resend:** `EMAIL_CONFIGURED = bool(RESEND_API_KEY)`; never log the code or its hash.
- **Multi-tenant:** every login must run through `on_after_login` so the `onyx_tid` cookie is pinned. Use the lookup resolver (`get_tenant_id_for_email`), never a provisioning path, on the OTP surface.
- **Frontend formatter is `oxfmt`** (`cd web && npm run format:check`): multiline call-args and array/object literals keep trailing commas; single-line don't. Match surrounding style.
- **After code changes:** run `graphify update .` to keep the graph current.
- **Feature flag:** all behavior is behind `EMAIL_OTP_LOGIN_ENABLED` (default off).

---

### Task 1: Config flags + error codes

**Files:**

- Modify: `backend/onyx/configs/app_configs.py` (Auth Configs section, near `VALID_EMAIL_DOMAINS` ~`:170`)
- Modify: `backend/onyx/error_handling/error_codes.py` (near `RATE_LIMITED` `:70`)
- Test: `backend/tests/unit/onyx/configs/test_email_otp_config.py`

**Interfaces:**

- Produces: config constants `EMAIL_OTP_LOGIN_ENABLED: bool`, `EMAIL_OTP_CODE_TTL_SECONDS: int`, `EMAIL_OTP_MAX_ATTEMPTS: int`, `EMAIL_OTP_REQUESTS_PER_EMAIL_PER_HOUR: int`, `EMAIL_OTP_REQUESTS_PER_IP_PER_HOUR: int`; error codes `OnyxErrorCode.OTP_INVALID_OR_EXPIRED` (400), `OTP_TOO_MANY_ATTEMPTS` (429), `OTP_RATE_LIMITED` (429).

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/unit/onyx/configs/test_email_otp_config.py
from onyx.error_handling.error_codes import OnyxErrorCode


def test_otp_error_codes_exist_with_expected_status() -> None:
    assert OnyxErrorCode.OTP_INVALID_OR_EXPIRED.status_code == 400
    assert OnyxErrorCode.OTP_TOO_MANY_ATTEMPTS.status_code == 429
    assert OnyxErrorCode.OTP_RATE_LIMITED.status_code == 429


def test_otp_config_defaults_present() -> None:
    from onyx.configs import app_configs

    assert isinstance(app_configs.EMAIL_OTP_LOGIN_ENABLED, bool)
    assert app_configs.EMAIL_OTP_CODE_TTL_SECONDS == 600
    assert app_configs.EMAIL_OTP_MAX_ATTEMPTS == 5
    assert app_configs.EMAIL_OTP_REQUESTS_PER_EMAIL_PER_HOUR == 5
    assert app_configs.EMAIL_OTP_REQUESTS_PER_IP_PER_HOUR == 20
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest backend/tests/unit/onyx/configs/test_email_otp_config.py -xv`
Expected: FAIL — `AttributeError: OTP_INVALID_OR_EXPIRED` / `EMAIL_OTP_LOGIN_ENABLED`.

- [ ] **Step 3: Add the error codes**

In `backend/onyx/error_handling/error_codes.py`, add after the `RATE_LIMITED` entry (`:70`):

```python
    OTP_INVALID_OR_EXPIRED = ("OTP_INVALID_OR_EXPIRED", 400)
    OTP_TOO_MANY_ATTEMPTS = ("OTP_TOO_MANY_ATTEMPTS", 429)
    OTP_RATE_LIMITED = ("OTP_RATE_LIMITED", 429)
```

- [ ] **Step 4: Add the config flags**

In `backend/onyx/configs/app_configs.py`, in the Auth Configs section (after `VALID_EMAIL_DOMAINS`, ~`:187`):

```python
# Email one-time-passcode (OTP) passwordless login for existing/invited users.
EMAIL_OTP_LOGIN_ENABLED = (
    os.environ.get("EMAIL_OTP_LOGIN_ENABLED", "").lower() == "true"
)
EMAIL_OTP_CODE_TTL_SECONDS = int(
    os.environ.get("EMAIL_OTP_CODE_TTL_SECONDS") or 600
)
EMAIL_OTP_MAX_ATTEMPTS = int(os.environ.get("EMAIL_OTP_MAX_ATTEMPTS") or 5)
EMAIL_OTP_REQUESTS_PER_EMAIL_PER_HOUR = int(
    os.environ.get("EMAIL_OTP_REQUESTS_PER_EMAIL_PER_HOUR") or 5
)
EMAIL_OTP_REQUESTS_PER_IP_PER_HOUR = int(
    os.environ.get("EMAIL_OTP_REQUESTS_PER_IP_PER_HOUR") or 20
)
```

- [ ] **Step 5: Run test to verify it passes**

Run: `uv run pytest backend/tests/unit/onyx/configs/test_email_otp_config.py -xv`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/onyx/configs/app_configs.py backend/onyx/error_handling/error_codes.py backend/tests/unit/onyx/configs/test_email_otp_config.py
git commit -m "feat(auth): OTP login config flags + error codes"
```

---

### Task 2: OTP code store (`otp_store.py`)

**Files:**

- Create: `backend/onyx/auth/otp_store.py`
- Test: `backend/tests/unit/onyx/auth/test_otp_store.py`

**Interfaces:**

- Consumes: `EMAIL_OTP_CODE_TTL_SECONDS`, `EMAIL_OTP_MAX_ATTEMPTS` (Task 1); `get_async_redis_connection` from `onyx.redis.redis_pool`.
- Produces: `async issue_code(email: str) -> str`; `async verify_code(email: str, submitted_code: str) -> OtpVerifyResult`; enum `OtpVerifyResult` with members `OK`, `INVALID`, `EXPIRED`, `TOO_MANY_ATTEMPTS`.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/unit/onyx/auth/test_otp_store.py
from unittest.mock import AsyncMock
from unittest.mock import patch

import pytest

from onyx.auth import otp_store
from onyx.auth.otp_store import issue_code
from onyx.auth.otp_store import OtpVerifyResult
from onyx.auth.otp_store import verify_code


class _FakeRedis:
    """Minimal dict-backed async Redis supporting the ops otp_store uses."""

    def __init__(self) -> None:
        self.store: dict[str, bytes] = {}
        self.counters: dict[str, int] = {}

    async def set(self, key: str, value: str, ex: int | None = None) -> None:
        self.store[key] = value.encode("utf-8")

    async def get(self, key: str) -> bytes | None:
        return self.store.get(key)

    async def delete(self, key: str) -> None:
        self.store.pop(key, None)
        self.counters.pop(key, None)

    async def incr(self, key: str) -> int:
        self.counters[key] = self.counters.get(key, 0) + 1
        return self.counters[key]

    async def expire(self, key: str, seconds: int) -> None:
        return None


@pytest.mark.asyncio
async def test_issue_then_verify_ok_and_single_use() -> None:
    fake = _FakeRedis()
    with patch.object(
        otp_store, "get_async_redis_connection", AsyncMock(return_value=fake)
    ):
        code = await issue_code("a@b.com")
        assert len(code) == 6 and code.isdigit()
        # code is never stored in clear
        assert code.encode("utf-8") not in fake.store.values()
        assert await verify_code("a@b.com", code) == OtpVerifyResult.OK
        # single-use: second verify with the same code is now EXPIRED
        assert await verify_code("a@b.com", code) == OtpVerifyResult.EXPIRED


@pytest.mark.asyncio
async def test_wrong_code_is_invalid_then_caps_out() -> None:
    fake = _FakeRedis()
    with patch.object(
        otp_store, "get_async_redis_connection", AsyncMock(return_value=fake)
    ):
        await issue_code("a@b.com")
        for _ in range(5):
            assert await verify_code("a@b.com", "000000") in (
                OtpVerifyResult.INVALID,
                OtpVerifyResult.TOO_MANY_ATTEMPTS,
            )
        # 6th attempt (or once cap exceeded) burns the code
        assert await verify_code("a@b.com", "000000") == OtpVerifyResult.EXPIRED


@pytest.mark.asyncio
async def test_verify_without_issue_is_expired() -> None:
    fake = _FakeRedis()
    with patch.object(
        otp_store, "get_async_redis_connection", AsyncMock(return_value=fake)
    ):
        assert await verify_code("nobody@b.com", "123456") == OtpVerifyResult.EXPIRED
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest backend/tests/unit/onyx/auth/test_otp_store.py -xv`
Expected: FAIL — `ModuleNotFoundError: onyx.auth.otp_store`.

- [ ] **Step 3: Write the implementation**

```python
# backend/onyx/auth/otp_store.py
"""Redis-backed store for email login one-time-passcodes.

Stores only the SHA-256 hash of the code (never the code itself), with a TTL,
single-use semantics, and a per-code attempt cap. Login is pre-tenant, so keys
live in the shared/global Redis namespace (same as the signup rate limiter).
"""

import hashlib
import secrets
from enum import Enum

from onyx.configs.app_configs import EMAIL_OTP_CODE_TTL_SECONDS
from onyx.configs.app_configs import EMAIL_OTP_MAX_ATTEMPTS
from onyx.redis.redis_pool import get_async_redis_connection
from onyx.utils.logger import setup_logger

logger = setup_logger()

_CODE_KEY_PREFIX = "otp_login:code:"
_ATTEMPTS_KEY_PREFIX = "otp_login:attempts:"
_CODE_DIGITS = 6


class OtpVerifyResult(str, Enum):
    OK = "ok"
    INVALID = "invalid"
    EXPIRED = "expired"
    TOO_MANY_ATTEMPTS = "too_many_attempts"


def _code_key(email: str) -> str:
    return f"{_CODE_KEY_PREFIX}{email}"


def _attempts_key(email: str) -> str:
    return f"{_ATTEMPTS_KEY_PREFIX}{email}"


def _hash_code(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def _generate_code() -> str:
    return f"{secrets.randbelow(10 ** _CODE_DIGITS):0{_CODE_DIGITS}d}"


async def issue_code(email: str) -> str:
    """Generate a fresh code, store its hash with a TTL, reset attempts.

    Returns the plaintext code so the caller can email it. The plaintext is
    never persisted.
    """
    code = _generate_code()
    redis = await get_async_redis_connection()
    await redis.set(
        _code_key(email), _hash_code(code), ex=EMAIL_OTP_CODE_TTL_SECONDS
    )
    await redis.delete(_attempts_key(email))
    return code


async def verify_code(email: str, submitted_code: str) -> OtpVerifyResult:
    """Check a submitted code. Consumes the code on success or attempt-cap."""
    redis = await get_async_redis_connection()
    stored = await redis.get(_code_key(email))
    if stored is None:
        return OtpVerifyResult.EXPIRED

    stored_hash = stored.decode("utf-8") if isinstance(stored, bytes) else str(stored)

    attempts = int(await redis.incr(_attempts_key(email)))
    await redis.expire(_attempts_key(email), EMAIL_OTP_CODE_TTL_SECONDS)
    if attempts > EMAIL_OTP_MAX_ATTEMPTS:
        await redis.delete(_code_key(email))
        await redis.delete(_attempts_key(email))
        return OtpVerifyResult.TOO_MANY_ATTEMPTS

    if secrets.compare_digest(stored_hash, _hash_code(submitted_code)):
        await redis.delete(_code_key(email))
        await redis.delete(_attempts_key(email))
        return OtpVerifyResult.OK

    return OtpVerifyResult.INVALID
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest backend/tests/unit/onyx/auth/test_otp_store.py -xv`
Expected: PASS (3 tests).

- [ ] **Step 5: Commit**

```bash
git add backend/onyx/auth/otp_store.py backend/tests/unit/onyx/auth/test_otp_store.py
git commit -m "feat(auth): OTP code store (hashed, TTL, single-use, attempt-capped)"
```

---

### Task 3: OTP request rate limiter (`otp_rate_limit.py`)

**Files:**

- Create: `backend/onyx/auth/otp_rate_limit.py`
- Test: `backend/tests/unit/onyx/auth/test_otp_rate_limit.py`

**Interfaces:**

- Consumes: `EMAIL_OTP_REQUESTS_PER_IP_PER_HOUR`, `EMAIL_OTP_REQUESTS_PER_EMAIL_PER_HOUR` (Task 1); `get_async_redis_connection`; `get_client_ip` from `onyx.utils.client_ip`; `OnyxErrorCode.OTP_RATE_LIMITED`.
- Produces: `async enforce_otp_request_rate_limit(request: Request, email: str) -> None` — raises `OnyxError(OTP_RATE_LIMITED)` when either bucket is exceeded; fails open on Redis error.

- [ ] **Step 1: Write the failing test** (mirrors `test_signup_rate_limit.py`'s mock pattern)

```python
# backend/tests/unit/onyx/auth/test_otp_rate_limit.py
from unittest.mock import AsyncMock
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from fastapi import Request

from onyx.auth import otp_rate_limit as rl
from onyx.auth.otp_rate_limit import enforce_otp_request_rate_limit
from onyx.error_handling.exceptions import OnyxError


def _make_request(client_host: str = "1.2.3.4") -> Request:
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/auth/otp/request",
            "headers": [],
            "client": (client_host, 54321),
        }
    )


def _fake_pipeline_redis(ip_count: int, email_count: int) -> MagicMock:
    pipeline = MagicMock()
    pipeline.incr = MagicMock()
    pipeline.expire = MagicMock()
    pipeline.execute = AsyncMock(return_value=[ip_count, 1, email_count, 1])
    redis = MagicMock()
    redis.pipeline = MagicMock(return_value=pipeline)
    return redis


@pytest.mark.asyncio
async def test_allows_under_limit() -> None:
    fake = _fake_pipeline_redis(ip_count=1, email_count=1)
    with patch.object(
        rl, "get_async_redis_connection", AsyncMock(return_value=fake)
    ):
        await enforce_otp_request_rate_limit(_make_request(), "a@b.com")


@pytest.mark.asyncio
async def test_rejects_over_ip_limit() -> None:
    fake = _fake_pipeline_redis(
        ip_count=rl.EMAIL_OTP_REQUESTS_PER_IP_PER_HOUR + 1, email_count=1
    )
    with patch.object(
        rl, "get_async_redis_connection", AsyncMock(return_value=fake)
    ):
        with pytest.raises(OnyxError) as exc:
            await enforce_otp_request_rate_limit(_make_request(), "a@b.com")
    assert exc.value.error_code.status_code == 429


@pytest.mark.asyncio
async def test_rejects_over_email_limit() -> None:
    fake = _fake_pipeline_redis(
        ip_count=1, email_count=rl.EMAIL_OTP_REQUESTS_PER_EMAIL_PER_HOUR + 1
    )
    with patch.object(
        rl, "get_async_redis_connection", AsyncMock(return_value=fake)
    ):
        with pytest.raises(OnyxError):
            await enforce_otp_request_rate_limit(_make_request(), "a@b.com")


@pytest.mark.asyncio
async def test_fails_open_on_redis_error() -> None:
    with patch.object(
        rl,
        "get_async_redis_connection",
        AsyncMock(side_effect=RuntimeError("redis down")),
    ):
        await enforce_otp_request_rate_limit(_make_request(), "a@b.com")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest backend/tests/unit/onyx/auth/test_otp_rate_limit.py -xv`
Expected: FAIL — `ModuleNotFoundError: onyx.auth.otp_rate_limit`.

- [ ] **Step 3: Write the implementation** (clone of `request_access_rate_limit.py`)

```python
# backend/onyx/auth/otp_rate_limit.py
"""Rate limit for `POST /auth/otp/request`.

Unauthenticated endpoint that triggers an outbound email, so it is a mail-flood
vector. Two buckets are checked in one Redis pipeline: per caller IP and per
requested (lowercased) email. Fails open on Redis errors — losing rate limiting
on a single request beats dropping a legitimate login.
"""

import time

from fastapi import Request

from onyx.configs.app_configs import EMAIL_OTP_REQUESTS_PER_EMAIL_PER_HOUR
from onyx.configs.app_configs import EMAIL_OTP_REQUESTS_PER_IP_PER_HOUR
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.redis.redis_pool import get_async_redis_connection
from onyx.utils.client_ip import get_client_ip
from onyx.utils.logger import setup_logger

logger = setup_logger()

_BUCKET_SECONDS = 3600
_REDIS_KEY_PREFIX = "otp_request_rate:"


def _client_ip(request: Request) -> str:
    return get_client_ip(request) or "unknown"


def _ip_bucket_key(ip: str) -> str:
    bucket = int(time.time() // _BUCKET_SECONDS)
    return f"{_REDIS_KEY_PREFIX}ip:{ip}:{bucket}"


def _email_bucket_key(email: str) -> str:
    bucket = int(time.time() // _BUCKET_SECONDS)
    return f"{_REDIS_KEY_PREFIX}email:{email}:{bucket}"


async def enforce_otp_request_rate_limit(request: Request, email: str) -> None:
    ip = _client_ip(request)
    ip_key = _ip_bucket_key(ip)
    email_key = _email_bucket_key(email)

    try:
        redis = await get_async_redis_connection()
        pipe = redis.pipeline()
        pipe.incr(ip_key)
        pipe.expire(ip_key, _BUCKET_SECONDS)
        pipe.incr(email_key)
        pipe.expire(email_key, _BUCKET_SECONDS)
        ip_count_raw, _, email_count_raw, _ = await pipe.execute()
        ip_count = int(ip_count_raw)
        email_count = int(email_count_raw)
    except Exception as e:
        logger.error("OTP request rate-limit Redis error: %s", e)
        return

    if ip_count > EMAIL_OTP_REQUESTS_PER_IP_PER_HOUR:
        logger.warning("OTP request rate limit exceeded for ip=%s count=%s", ip, ip_count)
        raise OnyxError(
            OnyxErrorCode.OTP_RATE_LIMITED,
            "Too many code requests from this network. Please wait before trying again.",
        )

    if email_count > EMAIL_OTP_REQUESTS_PER_EMAIL_PER_HOUR:
        logger.warning(
            "OTP request rate limit exceeded for email=%s count=%s", email, email_count
        )
        raise OnyxError(
            OnyxErrorCode.OTP_RATE_LIMITED,
            "Too many code requests for this email. Please wait before trying again.",
        )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest backend/tests/unit/onyx/auth/test_otp_rate_limit.py -xv`
Expected: PASS (4 tests).

- [ ] **Step 5: Commit**

```bash
git add backend/onyx/auth/otp_rate_limit.py backend/tests/unit/onyx/auth/test_otp_rate_limit.py
git commit -m "feat(auth): per-IP + per-email rate limit for OTP request endpoint"
```

---

### Task 4: OTP email helper (`send_login_code_email`)

**Files:**

- Modify: `backend/onyx/auth/email_utils.py` (add function next to `send_user_verification_email`)
- Test: `backend/tests/unit/onyx/auth/test_otp_email.py`

**Interfaces:**

- Consumes: existing `build_html_email`, `send_email`, `OnyxRuntime.get_emailable_logo`, `EMAIL_FROM`, `ONYX_DEFAULT_APPLICATION_NAME`, `EMAIL_OTP_CODE_TTL_SECONDS`.
- Produces: `send_login_code_email(user_email: str, code: str) -> None`.

- [ ] **Step 1: Write the failing test** (mirrors `test_email.py`'s `requests.post` monkeypatch)

```python
# backend/tests/unit/onyx/auth/test_otp_email.py
import json
from unittest.mock import MagicMock
from unittest.mock import patch

from onyx.auth.email_utils import send_login_code_email


def test_send_login_code_email_includes_code() -> None:
    fake_resp = MagicMock()
    fake_resp.raise_for_status = MagicMock()
    with (
        patch("onyx.auth.email_utils.EMAIL_CONFIGURED", True),
        patch("onyx.auth.email_utils.RESEND_API_KEY", "test-key"),
        patch("onyx.auth.email_utils.requests.post", return_value=fake_resp) as post,
    ):
        send_login_code_email("user@corp.com", "123456")

    assert post.call_args.args[0] == "https://api.resend.com/emails"
    body = json.loads(post.call_args.kwargs["data"])
    assert body["to"] == ["user@corp.com"]
    assert "123456" in body["html"]
    assert "123456" in body["text"]
```

> NOTE: confirm the Resend send's exact call shape against the current
> `send_email_with_resend` in `email_utils.py` (it POSTs to
> `https://api.resend.com/emails`). If it passes the payload as `json=` rather
> than `data=`, adjust the assertion's `kwargs["json"]` accordingly — read the
> function first and match it. The behavioral assertion (code present in
> `html` and `text`) is what matters.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest backend/tests/unit/onyx/auth/test_otp_email.py -xv`
Expected: FAIL — `ImportError: cannot import name 'send_login_code_email'`.

- [ ] **Step 3: Write the implementation**

Add to `backend/onyx/auth/email_utils.py` (near `send_user_verification_email`), importing `EMAIL_OTP_CODE_TTL_SECONDS` at the top with the other config imports:

```python
def send_login_code_email(user_email: str, code: str) -> None:
    minutes = max(1, EMAIL_OTP_CODE_TTL_SECONDS // 60)
    subject = f"Your {ONYX_DEFAULT_APPLICATION_NAME} login code: {code}"
    heading = "Your login code"
    message = (
        f"<p>Use this code to sign in. It expires in {minutes} minutes.</p>"
        f'<p style="font-size:28px;font-weight:700;letter-spacing:6px;">{code}</p>'
        "<p>If you didn't request this, you can ignore this email.</p>"
    )
    html_body = build_html_email(
        application_name=ONYX_DEFAULT_APPLICATION_NAME,
        heading=heading,
        message=message,
    )
    text_body = (
        f"Your {ONYX_DEFAULT_APPLICATION_NAME} login code is: {code}\n"
        f"It expires in {minutes} minutes.\n"
        "If you didn't request this, you can ignore this email.\n"
    )
    logo = OnyxRuntime.get_emailable_logo()
    send_email(
        user_email=user_email,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
        mail_from=EMAIL_FROM,
        inline_png=("logo.png", logo.data),
    )
```

> Confirm `ONYX_DEFAULT_APPLICATION_NAME`, `EMAIL_FROM`, `build_html_email`,
> `send_email`, and `OnyxRuntime` are already imported in `email_utils.py`
> (they are used by the sibling senders); add only the missing
> `EMAIL_OTP_CODE_TTL_SECONDS` import.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest backend/tests/unit/onyx/auth/test_otp_email.py -xv`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/onyx/auth/email_utils.py backend/tests/unit/onyx/auth/test_otp_email.py
git commit -m "feat(auth): send_login_code_email Resend template"
```

---

### Task 5: Tenant resolution + session helpers (`users.py`)

**Files:**

- Modify: `backend/onyx/auth/users.py` (add two module-level async functions near `_get_or_create_user_from_jwt` ~`:1692`)
- Test: `backend/tests/unit/onyx/auth/test_otp_session_helpers.py`

**Interfaces:**

- Consumes: `fetch_ee_implementation_or_noop`, `POSTGRES_DEFAULT_SCHEMA`, `MULTI_TENANT`, `get_async_session_context_manager`, `SQLAlchemyUserAdminDB`, `OAuthAccount`, `UserManager`, `UserCreate`, `generate_password`, `auth_backend`, `get_redis_strategy`, `CURRENT_TENANT_ID_CONTEXTVAR`, `exceptions.UserNotExists` — all already imported/defined in `users.py`.
- Produces:
  - `async resolve_eligible_tenant_for_otp(email: str) -> str | None` — the tenant a code-eligible email belongs to, else `None` (not existing, not invited).
  - `async get_or_create_user_and_login_via_otp(email: str, request: Request) -> Response` — resolves tenant, JIT-creates the user if absent, establishes the cookie session, returns the login `Response`.

- [ ] **Step 1: Write the failing test** (unit-level; exercises the eligibility resolver's branches with the EE resolver + session mocked)

```python
# backend/tests/unit/onyx/auth/test_otp_session_helpers.py
from unittest.mock import AsyncMock
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from onyx.auth import users as users_mod
from onyx.auth.users import resolve_eligible_tenant_for_otp


@pytest.mark.asyncio
async def test_eligible_when_mapping_resolves_in_mt() -> None:
    resolver = MagicMock(return_value="tenant_abc")
    with (
        patch.object(users_mod, "MULTI_TENANT", True),
        patch.object(
            users_mod, "fetch_ee_implementation_or_noop", return_value=resolver
        ),
    ):
        assert await resolve_eligible_tenant_for_otp("a@corp.com") == "tenant_abc"


@pytest.mark.asyncio
async def test_ineligible_when_no_mapping_in_mt() -> None:
    resolver = MagicMock(side_effect=Exception("UserNotExists"))
    with (
        patch.object(users_mod, "MULTI_TENANT", True),
        patch.object(
            users_mod, "fetch_ee_implementation_or_noop", return_value=resolver
        ),
    ):
        assert await resolve_eligible_tenant_for_otp("ghost@corp.com") is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest backend/tests/unit/onyx/auth/test_otp_session_helpers.py -xv`
Expected: FAIL — `ImportError: cannot import name 'resolve_eligible_tenant_for_otp'`.

- [ ] **Step 3: Write the implementation**

Add to `backend/onyx/auth/users.py` after `_get_or_create_user_from_jwt` (~`:1747`). This mirrors `UserManager.authenticate`'s tenant-resolution (`:1145-1193`) and `_get_or_create_user_from_jwt`'s JIT create:

```python
async def resolve_eligible_tenant_for_otp(email: str) -> str | None:
    """Return the tenant an OTP-eligible email belongs to, else None.

    Eligible == existing or already-invited user. This never provisions and
    never widens invite-only: in multi-tenant mode eligibility is a resolvable
    `UserTenantMapping`; in single-tenant mode it's an existing web-login user.
    """
    try:
        tenant_id = fetch_ee_implementation_or_noop(
            "onyx.server.tenants.provisioning",
            "get_tenant_id_for_email",
            POSTGRES_DEFAULT_SCHEMA,
        )(email=email)
    except Exception as e:
        logger.info("OTP eligibility: no tenant mapping for %s (%s)", email, e)
        return None

    if not tenant_id:
        return None

    if MULTI_TENANT:
        # A resolvable mapping (active or pending invite) is sufficient.
        return tenant_id

    # Single-tenant: require an existing web-login user in the default schema.
    async with get_async_session_context_manager(tenant_id) as db_session:
        user_db: SQLAlchemyUserDatabase = SQLAlchemyUserDatabase(db_session, User)
        user_manager = UserManager(user_db)
        try:
            user = await user_manager.get_by_email(email)
        except exceptions.UserNotExists:
            return None
        if not user.account_type.is_web_login():
            return None
        return tenant_id


async def get_or_create_user_and_login_via_otp(
    email: str, request: Request
) -> Response:
    """Establish a normal cookie session for a verified-OTP email.

    Resolves the tenant, JIT-creates the user via the standard create() path if
    absent (reusing all invite/domain gates), then logs them in exactly like
    password login (`auth_backend.login` + `on_after_login` → onyx_tid cookie).

    Assumes AUTH_BACKEND=redis (the deployed default). The Redis strategy is
    tenant-aware and zero-arg, so it composes with the tenant contextvar set
    below.
    """
    tenant_id = await resolve_eligible_tenant_for_otp(email)
    if not tenant_id:
        # Should not happen (request-side gated it), but never mint a session.
        raise OnyxError(
            OnyxErrorCode.OTP_INVALID_OR_EXPIRED,
            "This code is no longer valid. Please request a new one.",
        )

    tenant_token = CURRENT_TENANT_ID_CONTEXTVAR.set(tenant_id)
    try:
        async with get_async_session_context_manager(tenant_id) as db_session:
            user_db: SQLAlchemyUserAdminDB[User, uuid.UUID] = SQLAlchemyUserAdminDB(
                db_session, User, OAuthAccount
            )
            user_manager = UserManager(user_db)
            try:
                user = await user_manager.get_by_email(email)
                if not user.is_active:
                    raise OnyxError(
                        OnyxErrorCode.OTP_INVALID_OR_EXPIRED,
                        "This account can't sign in. Contact your administrator.",
                    )
            except exceptions.UserNotExists:
                user = await user_manager.create(
                    UserCreate(
                        email=email,
                        password=generate_password(),
                        is_verified=True,
                    ),
                    request=request,
                )

            strategy = get_redis_strategy()
            response = await auth_backend.login(strategy, user)
            await user_manager.on_after_login(user, request, response)
            return response
    finally:
        CURRENT_TENANT_ID_CONTEXTVAR.reset(tenant_token)
```

> Verify these names are already imported in `users.py` before adding: `Response`
> (from `fastapi` / `starlette`), `OnyxError`, `OnyxErrorCode`,
> `SQLAlchemyUserDatabase`, `SQLAlchemyUserAdminDB`, `OAuthAccount`,
> `get_async_session_context_manager`, `CURRENT_TENANT_ID_CONTEXTVAR`,
> `MULTI_TENANT`, `POSTGRES_DEFAULT_SCHEMA`, `generate_password`, `UserCreate`,
> `exceptions`, `uuid`. `authenticate()` and `_get_or_create_user_from_jwt`
> already use most of these; add only what's missing (likely `OnyxError`/
> `OnyxErrorCode` and `MULTI_TENANT`).

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest backend/tests/unit/onyx/auth/test_otp_session_helpers.py -xv`
Expected: PASS (2 tests).

- [ ] **Step 5: Commit**

```bash
git add backend/onyx/auth/users.py backend/tests/unit/onyx/auth/test_otp_session_helpers.py
git commit -m "feat(auth): OTP tenant-eligibility + session-establishment helpers"
```

---

### Task 6: OTP endpoints + router mount (`otp_login.py`)

**Files:**

- Create: `backend/onyx/server/auth/otp_login.py`
- Modify: `backend/onyx/main.py` (import + mount, near `request_access_router` `:554`)
- Test: `backend/tests/unit/onyx/server/auth/test_otp_login_endpoints.py`

**Interfaces:**

- Consumes: Task 2 (`issue_code`, `verify_code`, `OtpVerifyResult`), Task 3 (`enforce_otp_request_rate_limit`), Task 4 (`send_login_code_email`), Task 5 (`resolve_eligible_tenant_for_otp`, `get_or_create_user_and_login_via_otp`), `verify_captcha_token` + `CaptchaAction` + `CAPTCHA_ENABLED`, `EMAIL_CONFIGURED`, `EMAIL_OTP_LOGIN_ENABLED`, `PUBLIC_API_TAGS`.
- Produces: `router` (APIRouter, prefix `/auth`) with `POST /auth/otp/request` → `OtpRequestResponse{status}` and `POST /auth/otp/verify` → `Response` (session cookies).

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/unit/onyx/server/auth/test_otp_login_endpoints.py
from unittest.mock import AsyncMock
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from httpx import ASGITransport
from httpx import AsyncClient

from onyx.auth.otp_store import OtpVerifyResult
from onyx.server.auth import otp_login


def _app() -> FastAPI:
    app = FastAPI()
    app.include_router(otp_login.router)
    from onyx.server.middleware.error_handling import add_onyx_error_handlers

    add_onyx_error_handlers(app)  # maps OnyxError -> {error_code, detail}
    return app


@pytest.mark.asyncio
async def test_request_eligible_sends_code_generic_200() -> None:
    with (
        patch.object(otp_login, "CAPTCHA_ENABLED", False),
        patch.object(otp_login, "EMAIL_CONFIGURED", True),
        patch.object(
            otp_login, "enforce_otp_request_rate_limit", AsyncMock()
        ),
        patch.object(
            otp_login,
            "resolve_eligible_tenant_for_otp",
            AsyncMock(return_value="tenant_abc"),
        ),
        patch.object(otp_login, "issue_code", AsyncMock(return_value="123456")),
        patch.object(otp_login, "send_login_code_email") as send,
    ):
        transport = ASGITransport(app=_app())
        async with AsyncClient(transport=transport, base_url="http://t") as c:
            r = await c.post("/auth/otp/request", json={"email": "a@corp.com"})
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
    send.assert_called_once()


@pytest.mark.asyncio
async def test_request_ineligible_no_send_same_200() -> None:
    with (
        patch.object(otp_login, "CAPTCHA_ENABLED", False),
        patch.object(otp_login, "EMAIL_CONFIGURED", True),
        patch.object(
            otp_login, "enforce_otp_request_rate_limit", AsyncMock()
        ),
        patch.object(
            otp_login,
            "resolve_eligible_tenant_for_otp",
            AsyncMock(return_value=None),
        ),
        patch.object(otp_login, "issue_code", AsyncMock()) as issue,
        patch.object(otp_login, "send_login_code_email") as send,
    ):
        transport = ASGITransport(app=_app())
        async with AsyncClient(transport=transport, base_url="http://t") as c:
            r = await c.post("/auth/otp/request", json={"email": "ghost@corp.com"})
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}  # identical to eligible
    issue.assert_not_called()
    send.assert_not_called()


@pytest.mark.asyncio
async def test_verify_bad_code_returns_400_error_code() -> None:
    with (
        patch.object(
            otp_login,
            "verify_code",
            AsyncMock(return_value=OtpVerifyResult.INVALID),
        ),
    ):
        transport = ASGITransport(app=_app())
        async with AsyncClient(transport=transport, base_url="http://t") as c:
            r = await c.post(
                "/auth/otp/verify", json={"email": "a@corp.com", "code": "000000"}
            )
    assert r.status_code == 400
    assert r.json()["error_code"] == "OTP_INVALID_OR_EXPIRED"
```

> Confirm the error-handler helper name/import (`add_onyx_error_handlers` or
> equivalent) from `backend/onyx/server/middleware/`; use whatever the app
> uses to register the `OnyxError` handler so the JSON shape matches. If a
> simpler existing test app fixture exists under `backend/tests/api/`, prefer it.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest backend/tests/unit/onyx/server/auth/test_otp_login_endpoints.py -xv`
Expected: FAIL — `ModuleNotFoundError: onyx.server.auth.otp_login`.

- [ ] **Step 3: Write the endpoints**

```python
# backend/onyx/server/auth/otp_login.py
"""Passwordless email one-time-passcode login for existing/invited users.

`POST /auth/otp/request` issues a code to eligible emails (existing or invited)
and emails it; the response is intentionally identical whether or not a code was
sent, to avoid leaking membership. `POST /auth/otp/verify` checks the code and,
on success, establishes the normal session cookie. Neither endpoint provisions a
tenant or widens invite-only.
"""

from fastapi import APIRouter
from fastapi import Request
from fastapi import Response
from pydantic import BaseModel
from pydantic import Field

from onyx.auth.captcha import CaptchaAction
from onyx.auth.captcha import verify_captcha_token
from onyx.auth.otp_rate_limit import enforce_otp_request_rate_limit
from onyx.auth.otp_store import issue_code
from onyx.auth.otp_store import OtpVerifyResult
from onyx.auth.otp_store import verify_code
from onyx.auth.email_utils import send_login_code_email
from onyx.auth.users import get_or_create_user_and_login_via_otp
from onyx.auth.users import resolve_eligible_tenant_for_otp
from onyx.configs.app_configs import CAPTCHA_ENABLED
from onyx.configs.app_configs import EMAIL_CONFIGURED
from onyx.configs.constants import PUBLIC_API_TAGS
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.utils.logger import setup_logger

logger = setup_logger()

router = APIRouter(prefix="/auth", tags=PUBLIC_API_TAGS)

_MAX_EMAIL_CHARS = 320  # RFC 3696 §3 upper bound
_CODE_LEN = 6


class OtpRequestBody(BaseModel):
    email: str = Field(..., max_length=_MAX_EMAIL_CHARS)


class OtpRequestResponse(BaseModel):
    status: str = "ok"


class OtpVerifyBody(BaseModel):
    email: str = Field(..., max_length=_MAX_EMAIL_CHARS)
    code: str = Field(..., min_length=_CODE_LEN, max_length=_CODE_LEN)


def _normalize(email: str) -> str:
    return email.strip().lower()


@router.post("/otp/request")
async def otp_request(body: OtpRequestBody, request: Request) -> OtpRequestResponse:
    email = _normalize(body.email)

    if CAPTCHA_ENABLED:
        token = request.headers.get("X-Captcha-Token", "")
        await verify_captcha_token(token, CaptchaAction.LOGIN)

    await enforce_otp_request_rate_limit(request, email)

    # From here every path returns the same generic 200 (anti-enumeration).
    if not EMAIL_CONFIGURED:
        logger.error("OTP request but email is not configured; skipping %s", email)
        return OtpRequestResponse()

    tenant_id = await resolve_eligible_tenant_for_otp(email)
    if tenant_id is None:
        logger.info("OTP request for ineligible email; no code sent")
        return OtpRequestResponse()

    try:
        code = await issue_code(email)
        send_login_code_email(email, code)
    except Exception:
        # Swallow so callers can't enumerate mail-infra/eligibility state.
        logger.exception("Failed to issue/send OTP login code")

    return OtpRequestResponse()


@router.post("/otp/verify")
async def otp_verify(body: OtpVerifyBody, request: Request) -> Response:
    email = _normalize(body.email)

    result = await verify_code(email, body.code)
    if result is OtpVerifyResult.TOO_MANY_ATTEMPTS:
        raise OnyxError(
            OnyxErrorCode.OTP_TOO_MANY_ATTEMPTS,
            "Too many incorrect attempts. Please request a new code.",
        )
    if result is not OtpVerifyResult.OK:
        raise OnyxError(
            OnyxErrorCode.OTP_INVALID_OR_EXPIRED,
            "That code is invalid or has expired. Please request a new one.",
        )

    return await get_or_create_user_and_login_via_otp(email, request)
```

- [ ] **Step 4: Mount the router**

In `backend/onyx/main.py`, add the import near the other auth-router imports (~`:73`):

```python
from onyx.server.auth.otp_login import router as otp_login_router
```

And mount it right after `request_access_router` (`:554`), guarded by the flag:

```python
    include_router_with_global_prefix_prepended(application, request_access_router)

    if EMAIL_OTP_LOGIN_ENABLED:
        include_router_with_global_prefix_prepended(application, otp_login_router)
```

Add the config import at the top of `main.py` if not present:

```python
from onyx.configs.app_configs import EMAIL_OTP_LOGIN_ENABLED
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest backend/tests/unit/onyx/server/auth/test_otp_login_endpoints.py -xv`
Expected: PASS (3 tests).

- [ ] **Step 6: Commit**

```bash
git add backend/onyx/server/auth/otp_login.py backend/onyx/main.py backend/tests/unit/onyx/server/auth/test_otp_login_endpoints.py
git commit -m "feat(auth): OTP request/verify endpoints + flag-gated mount"
```

---

### Task 7: Expose the flag on `/auth/type`

**Files:**

- Modify: `backend/onyx/server/manage/models.py` (`AuthTypeResponse` `:53`)
- Modify: `backend/onyx/server/manage/get_state.py` (`get_auth_type` `:73`)
- Test: `backend/tests/unit/onyx/server/manage/test_auth_type_otp_flag.py`

**Interfaces:**

- Consumes: `EMAIL_OTP_LOGIN_ENABLED`, `EMAIL_CONFIGURED`.
- Produces: `AuthTypeResponse.email_otp_login_enabled: bool` in the `/auth/type` payload — true only when the flag AND email are both configured.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/unit/onyx/server/manage/test_auth_type_otp_flag.py
import pytest

from onyx.server.manage import get_state


@pytest.mark.asyncio
async def test_auth_type_reports_otp_enabled(monkeypatch) -> None:
    monkeypatch.setattr(get_state, "EMAIL_OTP_LOGIN_ENABLED", True, raising=False)
    monkeypatch.setattr(get_state, "EMAIL_CONFIGURED", True, raising=False)
    resp = await get_state.get_auth_type()
    assert resp.email_otp_login_enabled is True


@pytest.mark.asyncio
async def test_auth_type_reports_otp_disabled_when_no_email(monkeypatch) -> None:
    monkeypatch.setattr(get_state, "EMAIL_OTP_LOGIN_ENABLED", True, raising=False)
    monkeypatch.setattr(get_state, "EMAIL_CONFIGURED", False, raising=False)
    resp = await get_state.get_auth_type()
    assert resp.email_otp_login_enabled is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest backend/tests/unit/onyx/server/manage/test_auth_type_otp_flag.py -xv`
Expected: FAIL — `email_otp_login_enabled` not a field / not set.

- [ ] **Step 3: Add the model field**

In `backend/onyx/server/manage/models.py`, add to `AuthTypeResponse` (after `oauth_enabled`, `:62`):

```python
    email_otp_login_enabled: bool = False
```

- [ ] **Step 4: Populate it**

In `backend/onyx/server/manage/get_state.py`, add imports:

```python
from onyx.configs.app_configs import EMAIL_CONFIGURED
from onyx.configs.app_configs import EMAIL_OTP_LOGIN_ENABLED
```

And extend the `AuthTypeResponse(...)` return in `get_auth_type` (`:82`):

```python
    return AuthTypeResponse(
        auth_type=AUTH_TYPE,
        requires_verification=user_needs_to_be_verified(),
        anonymous_user_enabled=anonymous_user_enabled(),
        password_min_length=PASSWORD_MIN_LENGTH,
        has_users=has_users,
        oauth_enabled=OAUTH_ENABLED,
        email_otp_login_enabled=EMAIL_OTP_LOGIN_ENABLED and EMAIL_CONFIGURED,
    )
```

- [ ] **Step 5: Run test to verify it passes**

Run: `uv run pytest backend/tests/unit/onyx/server/manage/test_auth_type_otp_flag.py -xv`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/onyx/server/manage/models.py backend/onyx/server/manage/get_state.py backend/tests/unit/onyx/server/manage/test_auth_type_otp_flag.py
git commit -m "feat(auth): surface email_otp_login_enabled on /auth/type"
```

---

### Task 8: Frontend — auth-type plumbing + API calls

**Files:**

- Modify: `web/src/lib/userSS.ts` (`AuthTypeMetadata` interface + `getAuthTypeMetadataSS`)
- Modify: `web/src/hooks/useAuthTypeMetadata.ts` (`AuthTypeMetadata` interface + parse + `DEFAULT_AUTH_TYPE_METADATA`)
- Modify: `web/src/lib/user.ts` (add `requestLoginCode`, `verifyLoginCode`)

**Interfaces:**

- Consumes: backend `/auth/type` field `email_otp_login_enabled` (Task 7).
- Produces: `AuthTypeMetadata.emailOtpLoginEnabled: boolean` (both declarations); `requestLoginCode(email, captchaToken?) => Promise<Response>`; `verifyLoginCode(email, code) => Promise<Response>`.

- [ ] **Step 1: Add the API calls in `web/src/lib/user.ts`**

Append (model on `basicLogin`; `/api/auth/otp/*` auto-proxies to the backend — no new Next route):

```typescript
export const requestLoginCode = async (
  email: string,
  captchaToken?: string,
): Promise<Response> => {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (captchaToken) {
    headers["X-Captcha-Token"] = captchaToken;
  }
  return await fetch("/api/auth/otp/request", {
    method: "POST",
    credentials: "include",
    headers,
    body: JSON.stringify({ email }),
  });
};

export const verifyLoginCode = async (
  email: string,
  code: string,
): Promise<Response> => {
  return await fetch("/api/auth/otp/verify", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, code }),
  });
};
```

- [ ] **Step 2: Extend `AuthTypeMetadata` in `web/src/lib/userSS.ts`**

Add the field to the interface (after `oauthEnabled`):

```typescript
emailOtpLoginEnabled: boolean;
```

Add to the destructured JSON type inside `getAuthTypeMetadataSS`:

```typescript
email_otp_login_enabled: boolean;
```

And add `emailOtpLoginEnabled: data.email_otp_login_enabled ?? false,` to BOTH returned objects (the OIDC/SAML auto-redirect branch and the default branch).

- [ ] **Step 3: Extend `AuthTypeMetadata` in `web/src/hooks/useAuthTypeMetadata.ts`**

- Add `email_otp_login_enabled: boolean;` to `AuthTypeAPIResponse`.
- Add `emailOtpLoginEnabled: boolean;` to the `AuthTypeMetadata` interface.
- Add `emailOtpLoginEnabled: false,` to `DEFAULT_AUTH_TYPE_METADATA`.
- Add `emailOtpLoginEnabled: data.email_otp_login_enabled ?? false,` to the object returned by `fetchAuthTypeMetadata`.

- [ ] **Step 4: Verify types + format**

Run: `cd web && npm run types:check && npm run format:check`
Expected: PASS (fix any oxfmt trailing-comma churn it reports, then re-run).

- [ ] **Step 5: Commit**

```bash
git add web/src/lib/user.ts web/src/lib/userSS.ts web/src/hooks/useAuthTypeMetadata.ts
git commit -m "feat(web): OTP auth-type flag plumbing + request/verify API calls"
```

---

### Task 9: Frontend — `EmailOtpForm` + login page wiring

**Files:**

- Create: `web/src/app/auth/login/EmailOtpForm.tsx`
- Modify: `web/src/app/auth/login/LoginPage.tsx` (render it under BASIC + CLOUD when the flag is on)
- Test: `web/tests/e2e/` (covered in Task 10)

**Interfaces:**

- Consumes: `requestLoginCode`, `verifyLoginCode` (Task 8); `useCaptcha` (`getCaptchaToken("login")`); `validateInternalRedirect`; the `@opal/components` `Button`, refresh-components `FormField`/`InputTypeIn`, `toast`.
- Produces: `<EmailOtpForm nextUrl={...} />` — a two-step (email → code) passwordless form that redirects to `/app/skills` (or a validated `nextUrl`) on success.

- [ ] **Step 1: Create the component**

```tsx
// web/src/app/auth/login/EmailOtpForm.tsx
"use client";

import { useState } from "react";
import { Button } from "@opal/components";
import { SvgArrowRightCircle } from "@opal/icons";
import { toast } from "@/hooks/useToast";
import { requestLoginCode, verifyLoginCode } from "@/lib/user";
import { useCaptcha } from "@/lib/hooks/useCaptcha";
import { validateInternalRedirect } from "@/lib/auth/redirectValidation";
import { FormField } from "@/refresh-components/form/FormField";
import InputTypeIn from "@/refresh-components/inputs/InputTypeIn";

interface EmailOtpFormProps {
  nextUrl?: string | null;
}

const OTP_ERROR_MESSAGES: Record<string, string> = {
  OTP_INVALID_OR_EXPIRED: "That code is invalid or expired. Request a new one.",
  OTP_TOO_MANY_ATTEMPTS: "Too many attempts. Request a new code.",
  OTP_RATE_LIMITED: "Too many requests. Please wait and try again.",
};

export default function EmailOtpForm({ nextUrl }: EmailOtpFormProps) {
  const { getCaptchaToken } = useCaptcha();
  const [step, setStep] = useState<"email" | "code">("email");
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [isWorking, setIsWorking] = useState(false);
  const [error, setError] = useState("");

  async function onRequest() {
    setIsWorking(true);
    setError("");
    const normalized = email.trim().toLowerCase();
    const captchaToken = await getCaptchaToken("login");
    const res = await requestLoginCode(normalized, captchaToken);
    setIsWorking(false);
    if (res.status === 429) {
      setError(OTP_ERROR_MESSAGES.OTP_RATE_LIMITED);
      return;
    }
    // Generic success: always advance to the code step (anti-enumeration).
    setEmail(normalized);
    setStep("code");
    toast.success("If your account is eligible, a code is on its way.");
  }

  async function onVerify() {
    setIsWorking(true);
    setError("");
    const res = await verifyLoginCode(email, code.trim());
    if (res.ok) {
      const validated = validateInternalRedirect(nextUrl ?? null);
      window.location.href = validated ? validated : "/app/skills";
      return;
    }
    setIsWorking(false);
    const body: { error_code?: string } = await res.json().catch(() => ({}));
    setError(
      (body.error_code && OTP_ERROR_MESSAGES[body.error_code]) ||
        "Something went wrong. Please try again.",
    );
  }

  return (
    <div className="flex flex-col w-full gap-3">
      {step === "email" ? (
        <FormField name="otp-email" className="w-full">
          <FormField.Label>Email Address</FormField.Label>
          <FormField.Control>
            <InputTypeIn
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="email@yourcompany.com"
              data-testid="otp-email"
              showClearButton={false}
            />
          </FormField.Control>
          <Button
            disabled={isWorking || !email.trim()}
            onClick={onRequest}
            width="full"
            rightIcon={SvgArrowRightCircle}
          >
            Email me a login code
          </Button>
        </FormField>
      ) : (
        <FormField name="otp-code" className="w-full">
          <FormField.Label>Enter the 6-digit code</FormField.Label>
          <FormField.Control>
            <InputTypeIn
              value={code}
              onChange={(e) => setCode(e.target.value)}
              placeholder="000000"
              data-testid="otp-code"
              showClearButton={false}
            />
          </FormField.Control>
          <Button
            disabled={isWorking || code.trim().length !== 6}
            onClick={onVerify}
            width="full"
            rightIcon={SvgArrowRightCircle}
          >
            Sign In
          </Button>
          <button
            type="button"
            className="text-xs text-action-link-05 mx-auto"
            onClick={() => {
              setStep("email");
              setCode("");
              setError("");
            }}
          >
            Use a different email
          </button>
        </FormField>
      )}
      {error && <p className="text-sm text-status-error-05">{error}</p>}
    </div>
  );
}
```

> The exact prop names on `InputTypeIn`/`FormField`/`Button` and the error text
> color class come from the existing `EmailPasswordForm.tsx` — read it and match
> the props/classes it uses (e.g. `variant`, `data-testid`, the status color
> token). Keep the two-step state machine and the redirect target as written.

- [ ] **Step 2: Wire into `LoginPage.tsx`**

In the `BASIC` branch (currently only `<EmailPasswordForm nextUrl={effectiveNextUrl} />`, `:82-87`), render the OTP form under an "or" divider when enabled:

```tsx
{
  authTypeMetadata?.authType === AuthType.BASIC && (
    <div className="flex flex-col w-full gap-6">
      <LoginText />
      <EmailPasswordForm nextUrl={effectiveNextUrl} />
      {authTypeMetadata?.emailOtpLoginEnabled && (
        <>
          <div className="flex flex-row items-center w-full gap-2">
            <div className="flex-1 border-t border-text-01" />
            <Text as="p" text03 mainUiMuted>
              or
            </Text>
            <div className="flex-1 border-t border-text-01" />
          </div>
          <EmailOtpForm nextUrl={effectiveNextUrl} />
        </>
      )}
    </div>
  );
}
```

Add the import at the top of `LoginPage.tsx`:

```tsx
import EmailOtpForm from "./EmailOtpForm";
```

For the `CLOUD` branch, add the same `{authTypeMetadata?.emailOtpLoginEnabled && (... <EmailOtpForm .../> )}` block after `<EmailPasswordForm shouldVerify={true} ... />` (reuse the existing "or" divider markup already in that branch).

- [ ] **Step 3: Verify types + format**

Run: `cd web && npm run types:check && npm run lint && npm run format:check`
Expected: PASS (apply oxfmt fixes if flagged).

- [ ] **Step 4: Commit**

```bash
git add web/src/app/auth/login/EmailOtpForm.tsx web/src/app/auth/login/LoginPage.tsx
git commit -m "feat(web): EmailOtpForm two-step passwordless login + login-page wiring"
```

---

### Task 10: End-to-end verification + full-suite gate

**Files:**

- Create: `web/tests/e2e/email_otp_login.spec.ts` (Playwright happy path)
- (No production code — verification task)

**Interfaces:**

- Consumes: everything above; a running stack with `EMAIL_OTP_LOGIN_ENABLED=true` + `RESEND_API_KEY` set (or a test seam that reads the code).

- [ ] **Step 1: Write the E2E happy-path test**

Model on the existing specs in `web/tests/e2e/`. Because the real code arrives by email, drive verification through a test seam — read the issued code from Redis (or a test-only endpoint) rather than a mailbox. Concretely:

```typescript
// web/tests/e2e/email_otp_login.spec.ts
import { test, expect } from "@playwright/test";

// Pre-req: an invited user exists (use the same provisioning the suite's
// global-setup uses). EMAIL_OTP_LOGIN_ENABLED=true for this run.
test("invited user signs in via email OTP", async ({ page }) => {
  await page.goto("/auth/login");
  await page.getByTestId("otp-email").fill("admin_user@example.com");
  await page.getByRole("button", { name: "Email me a login code" }).click();
  await expect(page.getByTestId("otp-code")).toBeVisible();

  // Retrieve the code via the test seam (implement a guarded test-only reader
  // of the `otp_login:code:` hash's source, or assert on a captured Resend
  // payload if the suite stubs email). Fill and submit:
  const code = await readTestOtpCode("admin_user@example.com");
  await page.getByTestId("otp-code").fill(code);
  await page.getByRole("button", { name: "Sign In" }).click();

  await expect(page).toHaveURL(/\/app\/skills/);
});
```

> If the suite has no email/redis test seam, mark this spec `test.skip` with a
> comment and rely on the manual smoke below — do not fake a passing E2E.

- [ ] **Step 2: Run the scoped backend suite**

Run:

```bash
uv run pytest backend/tests/unit/onyx/auth backend/tests/unit/onyx/server/auth backend/tests/unit/onyx/server/manage backend/tests/unit/onyx/configs -xv
```

Expected: PASS (all Task 1-7 tests).

- [ ] **Step 3: Types, lint, format (both stacks)**

Run:

```bash
uv run ty check
uv run ruff check --fix && uv run ruff format
cd web && npm run types:check && npm run lint && npm run format:check
```

Expected: clean (allowing for the pre-existing red baseline noted in the repo).

- [ ] **Step 4: Manual smoke (local)**

With `EMAIL_OTP_LOGIN_ENABLED=true` and a real `RESEND_API_KEY`, from `http://localhost:3000/auth/login`: enter an invited user's email, confirm the email arrives, enter the code, confirm you land in `/app/skills` inside the correct tenant. Confirm an un-invited email advances to the code step but no email is sent (anti-enumeration) and that a wrong code shows the invalid-code error.

- [ ] **Step 5: Update the graph + commit**

```bash
graphify update .
git add web/tests/e2e/email_otp_login.spec.ts
git commit -m "test(auth): e2e email-OTP login happy path"
```

---

## Self-Review

**Spec coverage:**

- Two endpoints (request/verify) → Task 6. ✓
- Redis code store (hashed, TTL, one-time, attempt-cap) → Task 2. ✓
- Rate limit per-IP + per-email → Task 3. ✓
- Captcha on request → Task 6 (`verify_captcha_token`, `CaptchaAction.LOGIN`). ✓
- Anti-enumeration generic 200 → Task 6 (both eligible/ineligible return `{status:"ok"}`; test asserts identical). ✓
- Eligibility = existing/invited only, no provisioning → Task 5 (`resolve_eligible_tenant_for_otp`). ✓
- Session via existing backend + `on_after_login` (onyx_tid) → Task 5. ✓
- JIT create reusing `create()` gates → Task 5. ✓
- New error codes → Task 1. ✓
- Config flag + `EMAIL_CONFIGURED` hard-dep → Tasks 1, 6, 7. ✓
- `/auth/type` exposure → Task 7. ✓
- Frontend affordance (BASIC + CLOUD), coexists with password/OAuth → Tasks 8-9. ✓
- Tests across store/rate-limit/email/endpoints/flag + E2E → Tasks 2-10. ✓
- No DB migration, additive rollout → confirmed (no models touched). ✓

**Type consistency:** `OtpVerifyResult` members (`OK`/`INVALID`/`EXPIRED`/`TOO_MANY_ATTEMPTS`) used identically in Tasks 2 and 6. `resolve_eligible_tenant_for_otp` / `get_or_create_user_and_login_via_otp` signatures match between Task 5 (def) and Task 6 (call). `emailOtpLoginEnabled` (camel) on the frontend vs `email_otp_login_enabled` (snake) on the wire — mapped in Task 8. ✓

**Known verification points flagged inline (read-then-match, not placeholders):** exact Resend call kwarg (`data=` vs `json=`) in Task 4; the OnyxError-handler registration helper in Task 6's test app; `@opal` component prop names in Task 9; existing imports already present in `users.py`/`email_utils.py` before adding. These are "match the existing code" checks, each with a concrete fallback.

## Notes / limitations

- **AUTH_BACKEND assumption:** `get_or_create_user_and_login_via_otp` uses `get_redis_strategy()` (prod default). If a deployment runs `AUTH_BACKEND=postgres`/`jwt`, generalize to the matching strategy getter before enabling OTP there.
- **Single-tenant eligibility** requires an existing web-login user (no mapping table); MT eligibility is a resolvable `UserTenantMapping`. Both handled in Task 5.
- **Follow-ups (out of scope):** operator invite email offering a one-click code; operator-dashboard OTP visibility; remember-device sessions.
