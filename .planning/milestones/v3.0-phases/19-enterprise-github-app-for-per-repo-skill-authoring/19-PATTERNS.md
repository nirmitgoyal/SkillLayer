# Phase 19: Enterprise GitHub App for Per-Repo Skill Authoring — Pattern Map

**Mapped:** 2026-06-14
**Files analyzed:** 16 new/modified files
**Analogs found:** 15 / 16

---

## File Classification

| New/Modified File                                                         | Role                        | Data Flow        | Closest Analog                                                                                   | Match Quality |
| ------------------------------------------------------------------------- | --------------------------- | ---------------- | ------------------------------------------------------------------------------------------------ | ------------- |
| `backend/onyx/db/models.py` (add `GitHubInstall`)                         | model                       | CRUD             | `models.py:908` `CandidateSkill`                                                                 | exact         |
| `backend/onyx/db/github_install.py`                                       | db-helper                   | CRUD             | `backend/onyx/db/trust_packet_candidate.py`                                                      | exact         |
| `backend/alembic/versions/<rev>_add_github_install.py`                    | migration                   | batch            | `backend/alembic/versions/2ce0e32285f9_add_candidate_skills.py`                                  | exact         |
| `backend/onyx/skills/trust_packet/github_auth.py`                         | auth-module                 | request-response | `backend/onyx/skills/trust_packet/source_preview_token.py` (HMAC) + existing file (env reader)   | role-match    |
| `backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py`   | celery-task                 | event-driven     | self (existing, modify only)                                                                     | self          |
| `backend/onyx/skills/trust_packet/reviewed_import.py`                     | trust-assertion             | request-response | self (existing, modify assertion at lines 265/276)                                               | self          |
| `backend/onyx/skills/trust_packet/authoring_lifecycle.py`                 | trust-assertion             | request-response | self (existing, modify line 50/151)                                                              | self          |
| `backend/onyx/skills/trust_packet/auto_pr.py`                             | trust-assertion + reconcile | event-driven     | self (existing, modify `_target_status_from_run:152` + `reconcile_candidate`)                    | self          |
| `backend/onyx/server/features/trust_packet/api.py`                        | fastapi-route               | request-response | `backend/onyx/server/settings/api.py` (FULL_ADMIN gating) + existing file (curator-gated routes) | role-match    |
| `backend/onyx/error_handling/error_codes.py`                              | error-enum                  | —                | self (existing, no new codes here — new codes go in `errors.py`)                                 | self          |
| `backend/onyx/skills/trust_packet/errors.py`                              | error-catalog               | —                | self (existing, add `TP_GITHUB_INSTALL_*` + update `TP_GITHUB_PUBLISH_NOT_CONFIGURED`)           | self          |
| `backend/tests/unit/onyx/skills/trust_packet/test_github_app_security.py` | test                        | —                | `backend/tests/unit/onyx/skills/trust_packet/` (existing test files in same dir)                 | role-match    |
| `web/lib/opal/src/icons/github.tsx`                                       | opal-icon                   | —                | `web/lib/opal/src/icons/settings.tsx`                                                            | exact         |
| `web/src/app/admin/skills/github/page.tsx`                                | next-page                   | request-response | `web/src/app/admin/agents/page.tsx` (re-export pattern)                                          | role-match    |
| `web/src/sections/skilllayer/GitHubConnectPanel.tsx`                      | component                   | request-response | `web/src/sections/skilllayer/CandidateBanner.tsx` (Opal component pattern)                       | role-match    |
| `web/src/sections/skilllayer/GitHubReconnectBanner.tsx`                   | component                   | request-response | `web/src/sections/skilllayer/CandidateBanner.tsx`                                                | exact         |
| `deployment/heroku/github-app-runbook.md`                                 | docs                        | —                | `deployment/heroku/operations-runbook.md`                                                        | role-match    |

---

## Pattern Assignments

### `backend/onyx/db/models.py` — add `GitHubInstall` model

**Analog:** `backend/onyx/db/models.py:908` — `CandidateSkill`

**Critical rule (D-01 / models.py:908 docstring):** NO `tenant_id` column. Isolation is the Postgres search-path via `get_session_with_current_tenant()`. Comment must say so explicitly.

**Column/constraint pattern** (lines 908–975):

```python
class GitHubInstall(Base):
    """Per-tenant GitHub App installation record.

    Tenant-scoped via the Postgres schema search-path (schema-per-tenant),
    so there is intentionally NO tenant_id column here. Isolation comes from
    get_session_with_current_tenant() setting the schema search-path.
    """
    __tablename__ = "github_installs"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid4
    )
    installation_id: Mapped[int] = mapped_column(Integer, nullable=False)
    account_login: Mapped[str] = mapped_column(String, nullable=False)   # org login
    account_type: Mapped[str] = mapped_column(String, nullable=False)    # Organization | User
    target_owner: Mapped[str] = mapped_column(String, nullable=False)
    target_repo: Mapped[str] = mapped_column(String, nullable=False)
    installed_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("account_login", name="uq_github_installs_account_login"),
    )
```

**Imports to mirror** (from `models.py` top):

```python
from sqlalchemy import DateTime, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func
from uuid import uuid4
```

---

### `backend/onyx/db/github_install.py` — new DB helper module

**Analog:** `backend/onyx/db/trust_packet_candidate.py`

**Import block pattern** (lines 1–27 of analog):

```python
from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from onyx.db.models import GitHubInstall
```

**Session usage pattern** — always accept a `Session` parameter, never open sessions inside the helper. Callers obtain sessions via `get_session_with_current_tenant()`:

```python
def get_github_install(db_session: Session) -> GitHubInstall | None:
    return db_session.scalar(select(GitHubInstall))

def upsert_github_install(
    db_session: Session,
    *,
    installation_id: int,
    account_login: str,
    account_type: str,
    target_owner: str,
    target_repo: str,
) -> GitHubInstall:
    stmt = (
        pg_insert(GitHubInstall)
        .values(
            installation_id=installation_id,
            account_login=account_login,
            account_type=account_type,
            target_owner=target_owner,
            target_repo=target_repo,
        )
        .on_conflict_do_update(
            constraint="uq_github_installs_account_login",
            set_={
                "installation_id": installation_id,
                "target_owner": target_owner,
                "target_repo": target_repo,
            },
        )
        .returning(GitHubInstall)
    )
    return db_session.scalar(stmt)
```

**Read pattern from callers** (`tasks.py:28` import line, `api.py:34` import line):

```python
from onyx.db.engine.sql_engine import get_session_with_current_tenant

with get_session_with_current_tenant() as db_session:
    install = get_github_install(db_session)
```

---

### `backend/alembic/versions/<rev>_add_github_install.py` — DEFAULT tree migration

**Analog:** `backend/alembic/versions/2ce0e32285f9_add_candidate_skills.py`

**Critical rule:** Goes in `backend/alembic/versions/` (DEFAULT tree), NOT `alembic_tenants/`. See D-01 and the `alembic-two-tree-deploy-trap` memory (incident #197).

**Migration structure** (entire analog file):

```python
"""add github_installs

Revision ID: <hex>
Revises: <previous_head>
Create Date: ...
"""

import sqlalchemy as sa
from alembic import op

revision = "<hex>"
down_revision = "<previous_head>"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "github_installs",
        sa.Column(
            "id",
            sa.dialects.postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("installation_id", sa.Integer(), nullable=False),
        sa.Column("account_login", sa.String(), nullable=False),
        sa.Column("account_type", sa.String(), nullable=False),
        sa.Column("target_owner", sa.String(), nullable=False),
        sa.Column("target_repo", sa.String(), nullable=False),
        sa.Column(
            "installed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("account_login", name="uq_github_installs_account_login"),
    )


def downgrade() -> None:
    op.drop_table("github_installs")
```

**Note:** Use the `/db-migration` skill to autogenerate the skeleton and revision ID, then fill in manually. Run `alembic heads` after to confirm single head.

---

### `backend/onyx/skills/trust_packet/github_auth.py` — add App JWT + installation token mint

**Analog 1 (current file to keep):** `github_auth.py` lines 1–26 — the `github_token_from_env` function stays for tests/compat.

**Analog 2 (HMAC signing — T8 CSRF state):** `backend/onyx/skills/trust_packet/source_preview_token.py`

**Current file pattern** (lines 1–27 — keep this, add below it):

```python
"""Shared GitHub authentication helpers for trust-packet workflows."""
from __future__ import annotations

import os
from collections.abc import Sequence
from typing import Final

TRUST_PACKET_GITHUB_TOKEN_ENV_NAMES: Final[tuple[str, ...]] = (
    "TRUST_PACKET_GITHUB_TOKEN",
    "GITHUB_TOKEN",
)

def github_token_from_env(
    env_names: Sequence[str] = TRUST_PACKET_GITHUB_TOKEN_ENV_NAMES,
) -> str | None:
    for env_name in env_names:
        raw_value = os.environ.get(env_name)
        if raw_value and raw_value.strip():
            return raw_value.strip()
    return None
```

**New App JWT mint function to add** (D-02; no cache per D-14; private key never logged per D-13):

```python
# New imports for the App JWT section:
from github import GithubIntegration
from github.Auth import AppAuth

# GITHUB_APP_ID and GITHUB_APP_PRIVATE_KEY env var names
GITHUB_APP_ID_ENV = "GITHUB_APP_ID"
GITHUB_APP_PRIVATE_KEY_ENV = "GITHUB_APP_PRIVATE_KEY"

def mint_installation_token(
    *,
    app_id: int,
    private_key_pem: str,   # NEVER log this value or embed in exception messages
    installation_id: int,
) -> str:
    """Return a fresh ghs_ installation access token (~1h expiry).
    Mint-on-demand — do NOT cache (D-14). AppAuth handles the RS256
    App JWT signing and iat backdating for clock-skew automatically.
    """
    auth = AppAuth(app_id=app_id, private_key=private_key_pem)
    integration = GithubIntegration(auth=auth)
    result = integration.get_access_token(installation_id)
    return result.token  # "ghs_..."
```

**CSRF state signing function** — mirror `source_preview_token.py` exactly (same `hashlib.sha256` + `hmac.new` + `USER_AUTH_SECRET` pattern, different namespace prefix):

```python
# source: source_preview_token.py:43-57 — copy this pattern
import hashlib, hmac, json, secrets, time
from onyx.configs.app_configs import USER_AUTH_SECRET

_GITHUB_INSTALL_STATE_SEP = "\x1f"   # unit separator, cannot appear in tenant IDs

def _github_install_state_signing_key() -> bytes:
    return hashlib.sha256(
        f"github-install-state-v1::{USER_AUTH_SECRET}".encode("utf-8")
    ).digest()

def mint_github_install_state(*, tenant_id: str, user_id: str) -> str:
    jti = secrets.token_urlsafe(16)
    iat = int(time.time())
    exp = iat + 300  # 5-minute window
    payload = {"tenant": tenant_id, "user": user_id, "jti": jti, "iat": iat, "exp": exp}
    payload_bytes = json.dumps(payload, separators=(",", ":")).encode()
    sig = hmac.new(
        _github_install_state_signing_key(), payload_bytes, hashlib.sha256
    ).hexdigest()
    return f"{payload_bytes.hex()}.{sig}"

def verify_github_install_state(state: str) -> dict[str, str | int]:
    """Raise OnyxError(CSRF_FAILURE) on any mismatch, expiry, or replay."""
    # split, verify sig with hmac.compare_digest, check exp, burn jti in Redis
    ...
```

**Verify pattern** (mirror `source_preview_token.py:80-111` — `hmac.compare_digest`, check expiry after sig):

```python
# source_preview_token.py:101-111
if not hmac.compare_digest(expected_sig, provided_sig):
    raise OnyxError(OnyxErrorCode.CSRF_FAILURE, "Invalid GitHub install state")
if exp < int(time.time()):
    raise OnyxError(OnyxErrorCode.CSRF_FAILURE, "GitHub install state expired")
# then burn jti in Redis (TTL match exp window)
```

---

### `backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py` — T3, T6, T7 modifications

**Self-analog** (existing file). Key lines to modify:

**T3 — Remove vendor default arg at line 109-110:**

```python
# BEFORE (tasks.py:109-110):
class _PyGitHubTrustPacketClient:
    def __init__(self, *, token: str, target: GitHubRepoTarget = V2_AUTHORING_GITHUB_TARGET) -> None:

# AFTER — target is required, token becomes a callable (mint-on-demand):
class _PyGitHubTrustPacketClient:
    def __init__(self, *, token_fn: Callable[[], str], target: GitHubRepoTarget) -> None:
        self._token_fn = token_fn
        self._target = target

    def _github(self) -> Github:
        return Github(self._token_fn(), per_page=100)  # fresh token every call
```

**T6 — Narrow the broad except at lines 385-402:**

```python
# BEFORE (tasks.py:385-402):
def _configured_github_publish_dependencies(...):
    try:
        token = github_token_from_env(...)
        if token is None:
            return None, None
        return (_PyGitHubTrustPacketClient(token=token), _RedisPublishLock(...))
    except Exception:
        task_logger.exception(...)
        return None, None

# AFTER — only genuine missing-env returns (None, None); bad key raises typed OnyxError:
def _configured_github_publish_dependencies(*, tenant_id: str):
    # 1. Check env vars present (missing → unconfigured, return None, None)
    app_id_str = os.environ.get("GITHUB_APP_ID")
    pem = os.environ.get("GITHUB_APP_PRIVATE_KEY")
    if not app_id_str or not pem:
        return None, None
    # 2. Load install row from DB (missing → unconfigured, return None, None)
    with get_session_with_current_tenant() as db_session:
        install = get_github_install(db_session)
    if install is None:
        return None, None
    # 3. Build callable — errors here are typed OnyxError → reconnect state
    try:
        app_id = int(app_id_str)
    except ValueError:
        raise OnyxError(OnyxErrorCode.INVALID_INPUT, "TP_GITHUB_APP_KEY_INVALID: ...")
    token_fn = lambda: mint_installation_token(
        app_id=app_id, private_key_pem=pem,
        installation_id=install.installation_id
    )
    target = GitHubRepoTarget(owner=install.target_owner, repo=install.target_repo)
    return (
        _PyGitHubTrustPacketClient(token_fn=token_fn, target=target),
        _RedisPublishLock(redis_client=get_redis_client(tenant_id=tenant_id)),
    )
```

**T7 — Wire `enqueue_trust_packet_republish` into reconcile** (function already exists at lines 432-440):

```python
# Pattern: call existing enqueue_trust_packet_republish with WARNING log
# (analog: enqueue_trust_packet_generation call pattern at lines 405-413)
task_logger.warning(
    "trust_packet reconcile: PENDING_PR with retryable publish state, re-enqueuing "
    "run_id=%s tenant_id=%s", run_id, tenant_id
)
enqueue_trust_packet_republish(app, run_id=run_id, tenant_id=tenant_id)
```

**Enqueue pattern to match** (lines 432-440):

```python
def enqueue_trust_packet_republish(app: Any, run_id: UUID, tenant_id: str) -> None:
    app.send_task(
        OnyxCeleryTask.TRUST_PACKET_REPUBLISH_TASK,
        kwargs={"run_id": str(run_id), "tenant_id": tenant_id},
        queue=OnyxCeleryQueues.PRIMARY,
        priority=OnyxCeleryPriority.MEDIUM,
        expires=TRUST_PACKET_GENERATION_EXPIRES_SECONDS,
        headers={"enqueued_at": time.time()},
    )
```

---

### `backend/onyx/skills/trust_packet/reviewed_import.py` — T4 tenant-aware assertion

**Self-analog** (existing file). Key lines to change (265, 276):

**Current pattern (lines 265/276):**

```python
# line 265 (_require_projection):
if target != V2_AUTHORING_GITHUB_TARGET:
    raise TP_REVIEWED_IMPORT_BLOCKED

# line 276 (_require_github_evidence):
if github_evidence.target != V2_AUTHORING_GITHUB_TARGET:
    raise TP_REVIEWED_IMPORT_BLOCKED
```

**New pattern — resolve expected_target server-side from install row:**

```python
# Resolve ONCE at the top of the import function:
with get_session_with_current_tenant() as db_session:
    install = get_github_install(db_session)
if install is None:
    raise TP_REVIEWED_IMPORT_BLOCKED  # no install configured for this tenant
expected_target = GitHubRepoTarget(owner=install.target_owner, repo=install.target_repo)

# Then assert at lines 265/276:
if target != expected_target:
    raise TP_REVIEWED_IMPORT_BLOCKED
if github_evidence.target != expected_target:
    raise TP_REVIEWED_IMPORT_BLOCKED
```

**Security note:** `expected_target` comes from the server-side install row, NEVER from the Pydantic payload or the projection row (D-04). Cross-tenant read of the install row is impossible because `get_session_with_current_tenant()` scopes to the current tenant's schema.

---

### `backend/onyx/skills/trust_packet/authoring_lifecycle.py` — T4 line 50 + line 151

**Self-analog** (existing file, two pins to change):

**Line 50 — module-level constant (change from vendor const to dynamic lookup):**

```python
# BEFORE (line 50):
AUTHORING_GITHUB_TARGET = V2_AUTHORING_GITHUB_TARGET

# AFTER — remove this module-level constant; resolve from install row at call sites
```

**Line 151-153 — Pydantic validator (remove/relax per RESEARCH.md open question A2):**

```python
# BEFORE (line 151-153):
if self.publish_target != AUTHORING_GITHUB_TARGET:
    raise ValueError(...)

# AFTER — remove this validator; server-side assertion in reviewed_import is the authority
```

---

### `backend/onyx/skills/trust_packet/auto_pr.py` — T4 + T7 modifications

**Self-analog** (existing file). Key lines:

**T4 — Line 152 `is_safe_github_pr_url` assertion:**

```python
# BEFORE (line 152):
is_safe_github_pr_url(projection.pr_url, V2_AUTHORING_GITHUB_TARGET)

# AFTER — resolve from install row server-side:
with get_session_with_current_tenant() as db_session:
    install = get_github_install(db_session)
if install is None:
    return _PR_STATUS_UNKNOWN
expected_target = GitHubRepoTarget(owner=install.target_owner, repo=install.target_repo)
is_safe_github_pr_url(projection.pr_url, expected_target)
```

**T7 — In `reconcile_candidate` (lines 165-217), add PENDING_PR re-enqueue:**

```python
# Pattern: detect PENDING_PR with retryable publish state → enqueue_trust_packet_republish
# Mirror the enqueue_trust_packet_generation call at lines 405-413
```

---

### `backend/onyx/server/features/trust_packet/api.py` — T9 add install/callback routes

**Analog:** `backend/onyx/server/settings/api.py:45-68` for `FULL_ADMIN_PANEL_ACCESS` pattern.

**Existing curator-gated route pattern** (api.py:555-561):

```python
@router.post("/candidates/{candidate_id}/dismiss", response_model=None)
def dismiss_trust_packet_candidate(
    candidate_id: UUID,
    body: CandidateDismissRequest,
    db_session: Session = Depends(get_session_with_current_tenant),
    user: User = Depends(current_curator_or_admin_user),   # curator-gated
) -> CandidateDismissResponse:
```

**New install route pattern** — FULL_ADMIN gating (D-11, deliberately stricter than curator):

```python
# Source: backend/onyx/server/settings/api.py:49-52 — the FULL_ADMIN pattern
@router.get("/github/install")
def github_install_redirect(
    _: User = Depends(require_permission(Permission.FULL_ADMIN_PANEL_ACCESS)),
) -> InstallRedirectResponse:
    # mint CSRF state, burn jti in Redis, return redirect URL
    ...

@router.get("/github/callback")
def github_install_callback(
    code: str,
    state: str,
    installation_id: int,
    _: User = Depends(require_permission(Permission.FULL_ADMIN_PANEL_ACCESS)),
    db_session: Session = Depends(get_session_with_current_tenant),
) -> InstallCallbackResponse:
    # verify CSRF state (replay + sig + exp), burn jti, upsert install row
    # raise OnyxError(OnyxErrorCode.CSRF_FAILURE, ...) on any mismatch — never HTTPException
    ...
```

**No `response_model=`** (per `backend/onyx/server/CLAUDE.md`). Annotate return type on function.

**OnyxError imports** (copy from `api.py:1-50` existing block):

```python
from onyx.auth.permissions import Permission, require_permission
from onyx.auth.users import current_curator_or_admin_user
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError
from onyx.db.engine.sql_engine import get_session_with_current_tenant
```

---

### `backend/onyx/skills/trust_packet/errors.py` — T9, T11 error catalog additions

**Self-analog** (existing file). Add new `TrustPacketErrorSpec` entries following the existing shape.

**`TrustPacketErrorSpec` shape** (lines 21-38):

```python
@dataclass(frozen=True, slots=True)
class TrustPacketErrorSpec:
    code: str
    problem: str
    cause: str
    fix: str
    docs_url: str
    retryable: bool
    owner: str      # TrustPacketErrorOwner enum value
    cli_exit_code: int
    ui_copy: str
```

**`TP_GITHUB_PUBLISH_NOT_CONFIGURED` existing entry to update** (lines 487-500):

```python
# CURRENT fix field (line 491) — stale, names retired TRUST_PACKET_GITHUB_TOKEN:
cause="The TRUST_PACKET_GITHUB_TOKEN env var is unset..."
fix="Set TRUST_PACKET_GITHUB_TOKEN on the trust-packet worker..."

# UPDATE to (D-12):
cause="GITHUB_APP_ID or GITHUB_APP_PRIVATE_KEY env var is unset on this worker.",
fix=(
    "Set GITHUB_APP_ID and GITHUB_APP_PRIVATE_KEY on BOTH the web process "
    "AND the PRIMARY Celery worker, then restart both before retrying. "
    "See deployment/heroku/github-app-runbook.md."
),
```

**New entries to add** (T9, T11):

```python
"TP_GITHUB_APP_KEY_INVALID": TrustPacketErrorSpec(
    code="TP_GITHUB_APP_KEY_INVALID",
    problem="The GitHub App private key cannot be parsed.",
    cause="GITHUB_APP_PRIVATE_KEY env var is set but is not a valid RSA PEM string.",
    fix="Re-set GITHUB_APP_PRIVATE_KEY with the exact .pem content (no extra whitespace; newlines escaped as \\n). See deployment/heroku/github-app-runbook.md.",
    docs_url=DOCS_URL,
    retryable=False,
    owner=TrustPacketErrorOwner.OPERATOR,
    cli_exit_code=5,
    ui_copy="The GitHub App key is invalid. Check GITHUB_APP_PRIVATE_KEY on both web and worker.",
),
"TP_GITHUB_INSTALL_WRONG_ORG": TrustPacketErrorSpec(...),
"TP_GITHUB_INSTALL_NO_ADMIN_RIGHTS": TrustPacketErrorSpec(...),
"TP_GITHUB_INSTALL_NO_REPOS_GRANTED": TrustPacketErrorSpec(...),
"TP_GITHUB_INSTALL_OAUTH_STATE_MISMATCH": TrustPacketErrorSpec(
    # maps to OnyxErrorCode.CSRF_FAILURE (D-09)
    ...
),
```

**`onyx_error_for` helper pattern** (lines 530-534 — reuse for new codes):

```python
def onyx_error_for(code: str) -> OnyxError:
    spec = get_error_spec(code)
    return OnyxError(OnyxErrorCode.INVALID_INPUT, f"{spec.code}: {spec.problem}")
```

---

### `backend/tests/unit/onyx/skills/trust_packet/test_github_app_security.py` — T5

**Analog:** Existing test files in `backend/tests/unit/onyx/skills/trust_packet/` (same test framework and dir).

**Mock seam pattern** (D-05 test diagram):

```python
from unittest.mock import MagicMock, patch
import pytest

# Mock AppAuth + GithubIntegration at the module boundary:
@patch("onyx.skills.trust_packet.github_auth.GithubIntegration")
@patch("onyx.skills.trust_packet.github_auth.AppAuth")
def test_mint_installation_token_success(mock_app_auth, mock_integration):
    mock_integration.return_value.get_access_token.return_value.token = "ghs_test"
    ...

# caplog for no-secret-in-logs:
def test_no_secret_in_logs_mint_path(caplog):
    # assert "-----BEGIN" not in caplog.text
    # assert "ghs_" not in caplog.text
    # assert "eyJ" not in caplog.text
```

---

### `web/lib/opal/src/icons/github.tsx` — new Opal icon

**Analog:** `web/lib/opal/src/icons/settings.tsx`

**File shape** (settings.tsx lines 1-34):

```typescript
import type { IconProps } from "@opal/types";

const SvgGithub = ({ size, ...props }: IconProps) => (
  <svg
    width={size}
    height={size}
    viewBox="0 0 16 16"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    stroke="currentColor"
    {...props}
  >
    {/* SVG path for GitHub mark from Figma */}
  </svg>
);
export default SvgGithub;
```

**Must also add to `web/lib/opal/src/icons/index.ts`** — re-export pattern (index.ts lines 4-7):

```typescript
export { default as SvgGithub } from "@opal/icons/github";
```

---

### `web/src/app/admin/skills/github/page.tsx` — new admin Next.js page

**Analog:** `web/src/app/admin/agents/page.tsx` (re-export pattern)

**File shape** (agents/page.tsx — entire file):

```typescript
export { default } from "@/refresh-pages/admin/AgentsPage";
// or inline the page directly as a server component
```

**New page (server component, SSR, FULL_ADMIN check done server-side via backend route):**

```typescript
export default function GitHubSkillsAdminPage() {
  return <GitHubConnectPanel />;
}
```

Note: Backend enforces `FULL_ADMIN_PANEL_ACCESS`; the Next.js page shell is not in `PROTECTED_PATH_GLOBS` so no leakage check fires for the page itself — but `GitHubConnectPanel.tsx` lives in `src/sections/skilllayer/` which IS protected; run `npm run brand:leakage:check`.

---

### `web/src/sections/skilllayer/GitHubReconnectBanner.tsx` — reconnect banner

**Analog:** `web/src/sections/skilllayer/CandidateBanner.tsx` (exact role-match)

**Props interface and role/live-region pattern** (CandidateBanner.tsx:1-50):

```typescript
import { Button, Text } from "@opal/components";
import { cn } from "@opal/utils";

interface GitHubReconnectBannerProps {
  tier: "warning" | "error" | "neutral";
  title: string;
  body: string;
  recoveryLabel?: string | null;
  onRecover?: () => void;
}

function GitHubReconnectBanner({ tier, title, body, recoveryLabel, onRecover }: GitHubReconnectBannerProps) {
  return (
    <section
      role={tier === "error" ? "alert" : "status"}   // a11y: alert for errors, status for warnings
      className={cn("flex min-w-0 flex-col gap-2 rounded-08 border p-4", TIER_CLASS[tier])}
    >
      <Text as="h2" font="main-ui-action" color="text-05">{title}</Text>
      <Text as="p" font="secondary-body" color="text-03">{body}</Text>
      {recoveryLabel && (
        <div className="flex">
          <Button prominence="secondary" size="sm" onClick={onRecover}>{recoveryLabel}</Button>
        </div>
      )}
    </section>
  );
}
export default GitHubReconnectBanner;
```

**TIER_CLASS tokens** (CandidateBanner.tsx:14-18):

```typescript
const TIER_CLASS: Record<CandidateBannerTier, string> = {
  warning: "border-status-warning-02 bg-status-warning-00",
  error: "border-status-error-02 bg-status-error-00",
  neutral: "border-border-02 bg-background-tint-02",
};
```

**Leakage guard:** New file lives at `src/sections/skilllayer/GitHubReconnectBanner.tsx` which matches `src/sections/skilllayer/**/*.{ts,tsx}` in `PROTECTED_PATH_GLOBS:23`. Run `cd web && npm run brand:leakage:check` after creation.

---

### `web/src/sections/skilllayer/GitHubConnectPanel.tsx` — connect CTA + repo picker

**Analog:** `web/src/sections/skilllayer/CandidateBanner.tsx` (Opal component conventions)

**Key conventions from `web/CLAUDE.md`:**

- Regular function, not arrow function
- `useSWR` for data fetching
- `Button` from `@opal/components`
- `Text` from `@opal/components`
- `SvgGithub` from `@opal/icons` (after adding it)
- `SettingsLayouts.Root/Header/Body` for admin page layout
- No `dark:` Tailwind modifiers
- No raw `<button>` or `<input>`

---

## Shared Patterns

### Authentication / RBAC gating

**Source:** `backend/onyx/server/settings/api.py:49-52` + `backend/onyx/server/features/trust_packet/api.py:555-561`

**Apply to:** All new install/callback routes (T9)

```python
# Full-admin gating (new /install and /callback routes):
_: User = Depends(require_permission(Permission.FULL_ADMIN_PANEL_ACCESS))

# Curator-gated gating (existing trust_packet review routes — do NOT change):
user: User = Depends(current_curator_or_admin_user)
```

### OnyxError (never HTTPException)

**Source:** `backend/onyx/server/CLAUDE.md`, `backend/CLAUDE.md`

**Apply to:** All new route functions, all trust assertion modifications, github_auth.py mint function

```python
from onyx.error_handling.error_codes import OnyxErrorCode
from onyx.error_handling.exceptions import OnyxError

raise OnyxError(OnyxErrorCode.CSRF_FAILURE, "GitHub install state mismatch")
raise OnyxError(OnyxErrorCode.INVALID_INPUT, "TP_GITHUB_APP_KEY_INVALID: ...")
```

### Multi-tenant session (schema-per-tenant)

**Source:** `backend/onyx/db/engine/sql_engine.py` (imported at `tasks.py:28` + `api.py:34`)

**Apply to:** `github_install.py` helpers, new route functions, all T4 assertion edits

```python
from onyx.db.engine.sql_engine import get_session_with_current_tenant

with get_session_with_current_tenant() as db_session:
    install = get_github_install(db_session)
```

### Celery enqueue pattern

**Source:** `tasks.py:405-413` + `tasks.py:432-440`

**Apply to:** Any new enqueue calls added in T7/T9

```python
app.send_task(
    OnyxCeleryTask.<TASK_NAME>,
    kwargs={...},
    queue=OnyxCeleryQueues.PRIMARY,
    priority=OnyxCeleryPriority.MEDIUM,
    expires=TRUST_PACKET_GENERATION_EXPIRES_SECONDS,
    headers={"enqueued_at": time.time()},
)
```

**Always include `expires=`** (per `backend/CLAUDE.md` non-negotiables).

### HMAC signing (CSRF state)

**Source:** `backend/onyx/skills/trust_packet/source_preview_token.py:43-111`

**Apply to:** `github_auth.py` CSRF state mint/verify functions (T8)

```python
# Signing key: hashlib.sha256(f"<namespace>::{USER_AUTH_SECRET}".encode()).digest()
# Signature: hmac.new(key, payload, hashlib.sha256).hexdigest()
# Verify: hmac.compare_digest(expected, provided) — check sig BEFORE expiry
# Error: raise OnyxError(OnyxErrorCode.CSRF_FAILURE, ...) on any failure
```

### Redis jti burn

**Source:** `tasks.py:270-303` (`_RedisPublishLock` pattern), `tasks.py:395` (`get_redis_client(tenant_id=tenant_id)`)

**Apply to:** T8 CSRF jti burn in callback route

```python
from onyx.redis.tenant_redis_client import get_redis_client

redis = get_redis_client(tenant_id=tenant_id)
jti_key = f"github_install_state_jti:{jti}"
if redis.exists(jti_key):
    raise OnyxError(OnyxErrorCode.CSRF_FAILURE, "Replayed GitHub install state")
redis.setex(jti_key, 300, "1")   # burn with TTL matching state exp window
```

### No-secret-in-logs enforcement

**Source:** `backend/CLAUDE.md`, RESEARCH.md Pitfall 2

**Apply to:** All exception handlers in `github_auth.py` and `tasks.py` T6 edits

```python
# NEVER: task_logger.exception(..., exc_info=True)  on GitHub exceptions
# (PyGithub exceptions may embed Authorization headers)
# SAFE: log only the error TYPE and a scrubbed message
task_logger.warning(
    "GitHub App token mint failed: %s (tenant_id=%s)",
    type(exc).__name__,   # NOT str(exc)
    tenant_id,
)
# T5 caplog test: assert "-----BEGIN" not in caplog.text; assert "ghs_" not in caplog.text
```

### Opal component import pattern (frontend)

**Source:** `web/src/sections/skilllayer/CandidateBanner.tsx:1-3`

**Apply to:** `GitHubReconnectBanner.tsx`, `GitHubConnectPanel.tsx`

```typescript
import { Button, Text } from "@opal/components";
import { cn } from "@opal/utils";
import { SvgGithub } from "@opal/icons"; // after adding github.tsx
```

---

## No Analog Found

| File                                      | Role    | Data Flow | Reason                                                                                                                                                                                                          |
| ----------------------------------------- | ------- | --------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `deployment/heroku/github-app-runbook.md` | runbook | —         | `operations-runbook.md` in same dir is a general-ops analog; content is novel (App registration, dual-process key provisioning, PEM newline-escaping). Use `operations-runbook.md` for Markdown structure only. |

---

## Metadata

**Analog search scope:** `backend/onyx/db/`, `backend/onyx/skills/trust_packet/`, `backend/onyx/server/features/trust_packet/`, `backend/onyx/server/settings/`, `backend/alembic/versions/`, `web/lib/opal/src/icons/`, `web/src/sections/skilllayer/`, `web/src/app/admin/`
**Files scanned:** 14 files read in full + targeted excerpt reads
**Pattern extraction date:** 2026-06-14

---

## PATTERN MAPPING COMPLETE
