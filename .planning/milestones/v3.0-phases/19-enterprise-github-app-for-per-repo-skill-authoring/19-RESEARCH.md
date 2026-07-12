# Phase 19: Enterprise GitHub App for Per-Repo Skill Authoring — Research

**Researched:** 2026-06-14
**Domain:** GitHub App auth, multi-tenant token isolation, trust-import assertion generalization
**Confidence:** HIGH (all code anchors verified in current tree)

---

<user_constraints>

## User Constraints (from CONTEXT.md)

### Locked Decisions

- D-01: Install storage is schema-per-tenant — `backend/onyx/db/github_install.py` + ORM model, NO `tenant_id` column, `unique(account_login)` [+ repo], accessed only via `get_session_with_current_tenant()` through `backend/onyx/db/` helpers. Migration in DEFAULT alembic tree `backend/alembic/versions/`. Use `/db-migration` skill.
- D-02: Installation-token source in `github_auth.py`: App JWT (pyjwt RS256 from App ID + `.pem` env; `iat` backdated ~60s, `exp` ≤10min) → exchange `installation_id` → installation access token via PyGithub. Expose a FRESH-token callable (NOT a once-captured string), mint-on-demand, NO persisted cache.
- D-03: Generalize publisher — thread resolved tenant `GitHubRepoTarget` through `_configured_github_publish_dependencies` + `_PyGitHubTrustPacketClient`; remove vendor default-arg at `tasks.py:110` so a missing target is a hard error. Route `api.py:925` projection-refresh read site AND publisher read site through the seam.
- D-04: Tenant-aware trust assertions (security boundary) — in `reviewed_import.py:265/276`, `authoring_lifecycle.py:50`, `auto_pr.py:_target_status_from_run` (+ OPENED-state gate), assert `target == the tenant's SERVER install-row target` — resolved server-side from the install row, NEVER a client- or projection-supplied value.
- D-05: Security tests are written FIRST (T5 before T1–T4 land). Coverage: tenant A cannot mint/use tenant B install; reviewed_import REJECT(tenant B) + ACCEPT(own); no-secret-in-logs caplog; scope minimization; CSRF forged/expired/replay.
- D-06: Kill `(None,None)` silent swallow at `tasks.py:389` — narrow except to genuine missing-env only; mint/lookup failure raises typed `OnyxError` → reconnect state.
- D-07: Reconcile re-mint — reconcile cycle detects PENDING_PR with retryable publish state → `enqueue_trust_packet_republish` with backoff + WARNING/metric.
- D-08: CSRF state hardening — signed `state = {tenant, user_id, jti, iat, exp}` with short exp; burn `jti` in Redis with TTL; validate tenant via `is_valid_schema_name`; raise `CSRF_FAILURE`.
- D-09: Install routes + error codes — freeze `GET /trust-packet/github/install` + `/callback`; add `TP_GITHUB_INSTALL_WRONG_ORG`, `_NO_ADMIN_RIGHTS`, `_NO_REPOS_GRANTED`, `_OAUTH_STATE_MISMATCH`; state-mismatch → `CSRF_FAILURE`, never bare 500. Raise `OnyxError`, never `HTTPException`.
- D-10 (= design D-A): Connect UI lives on NEW admin route `/admin/skills/github`; `/app/skills` shows read-only "Connected to org/repo" status only + "Manage in admin" link.
- D-11 (= design D-B): Gate Connect + repo-picker routes with `require_permission(Permission.FULL_ADMIN_PANEL_ACCESS)` — deliberately stricter than curator-gated review routes; document why.
- D-12: Ops + dev runbook `deployment/heroku/github-app-runbook.md` (3 perms, callback URL, `.pem` newline-escaping, `heroku config:set … -a <frontend>` AND `-a <worker>`, local `.env`). Update `TP_GITHUB_PUBLISH_NOT_CONFIGURED` fix-text (`errors.py:487`) to name `GITHUB_APP_ID`/`GITHUB_APP_PRIVATE_KEY`; add `TP_GITHUB_APP_KEY_INVALID`.
- D-13: App private key held only inside the auth object, env-only, never logged. Must be present in BOTH the web process AND the PRIMARY Celery worker.
- D-14: Drop in-memory token cache for V1 — mint-on-demand only.
- D-15 (Gate G1): Before any T2 token code: secure in writing (1) exact private repo, (2) who has admin rights to click Install AND approve scope, (3) security team's reaction to `contents:write`+`pull_requests:write`. Human/customer action, not code.
- D-16 (Gate G2): Before T2: engineering first-proof (~one afternoon, zero product code) — register a dev App, run App-JWT → installation-token → open a draft PR against a throwaway private repo (~30-line script).

### Claude's Discretion

- Branch/path convention inside the customer repo (publisher already derives branch keys) — confirm whether clients want a dedicated `skills/` path; default to the existing publisher convention. [informational]
- Exact ORM column types / index names for `github_install` (follow `candidate_skills` conventions). [informational]
- Internal module/function names within `github_auth.py` for the mint path. [informational]

### Deferred Ideas (OUT OF SCOPE)

- Webhooks (instant revoke / repo-change detection) — V1 uses reconcile-on-use.
- Installs admin surface on `/app/skills` (list / revoke / re-scope) — one install needs no management UI.
- Per-skill repo targeting — one-repo-per-tenant for V1.
- Personal-account installs — enterprise/org demand only for V1.
- Self-hosted Enterprise Server token-source provider — leave seam declared, not built.
- Persisted token cache — mint-on-demand only.
- The formal `GitHubTokenProvider` interface + dev-only `PatTokenProvider` — dropped at Option-A scope reduction.
- Broader `reviewed_import` single-skill/single-runtime generalization beyond the tenant-target assertion.
- Any change to the review model.
  </user_constraints>

<phase_requirements>

## Phase Requirements

| ID       | Description                                                                                                                                                                                                                                        | Research Support                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| -------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| GHAPP-01 | Per-tenant GitHub App installations stored schema-per-tenant, NO `tenant_id` col, `unique(account_login)` + repo, accessed via `get_session_with_current_tenant()` through `backend/onyx/db/github_install.py`; migration in DEFAULT alembic tree. | Model `CandidateSkill` at `models.py:908` is the exact schema-per-tenant precedent; Alembic DEFAULT tree confirmed as the correct tree for single-tenant prod.                                                                                                                                                                                                                                                                                                            |
| GHAPP-02 | Short-lived scoped installation token minted on-demand from App JWT (RS256); FRESH-token callable; App private key env-only, never logged.                                                                                                         | `github_auth.py` is today an env reader (lines 9–26). PyGithub `GithubIntegration.get_access_token(installation_id)` + `Auth.AppAuth` confirmed at version 2.5.0 pinned in lock. `pyjwt==2.12.0[crypto]` confirmed in `uv.lock` + `requirements/default.txt`.                                                                                                                                                                                                             |
| GHAPP-03 | Skill PRs target tenant's own server-configured repo; global PAT and `parthgupta812/Skills` removed from App write path; missing target is hard error.                                                                                             | `_PyGitHubTrustPacketClient` default arg `target=V2_AUTHORING_GITHUB_TARGET` at `tasks.py:110`. `_configured_github_publish_dependencies` at `tasks.py:385–402` returns `(None, None)` on token-is-None and also on exception (the broad swallow). `V2_AUTHORING_GITHUB_TARGET` imported at `tasks.py:69` from `github_publisher.py:71`.                                                                                                                                  |
| GHAPP-04 | Trust-import/publish target asserted server-side from tenant install row; tenant A's target rejected for tenant B; security-tests-first coverage.                                                                                                  | `reviewed_import.py:265` (`if target != V2_AUTHORING_GITHUB_TARGET: raise`) and `reviewed_import.py:276` (`if github_evidence.target != V2_AUTHORING_GITHUB_TARGET: raise`). `authoring_lifecycle.py:50` (`AUTHORING_GITHUB_TARGET = V2_AUTHORING_GITHUB_TARGET`). `auto_pr.py:152` in `_target_status_from_run` (`is_safe_github_pr_url(projection.pr_url, V2_AUTHORING_GITHUB_TARGET)`).                                                                                |
| GHAPP-05 | Revoked/un-granted installation surfaces clean "reconnect" state; wedged PENDING_PR candidate re-enqueued with WARNING/metric.                                                                                                                     | `_configured_github_publish_dependencies` currently swallows all exceptions to `(None, None)`. `enqueue_trust_packet_republish` exists at `tasks.py:432–440`. Reconcile loop (`reconcile_candidate` in `auto_pr.py:165–217`) reads projection only, never re-mints — the PENDING_PR re-enqueue is NOT yet wired.                                                                                                                                                          |
| GHAPP-06 | Self-serve Connect/Reconnect on `/admin/skills/github` behind `FULL_ADMIN_PANEL_ACCESS`; `/app/skills` read-only status; brand-leakage guard passes.                                                                                               | `require_permission(Permission.FULL_ADMIN_PANEL_ACCESS)` pattern confirmed at `backend/onyx/server/settings/api.py:52` and `backend/onyx/server/api_key/api.py`. `CandidateBanner.tsx` at `web/src/sections/skilllayer/CandidateBanner.tsx` (role pattern confirmed). `PROTECTED_PATH_GLOBS` in `check-skilllayer-leakage.mjs:11` includes `src/sections/skilllayer/**/*.{ts,tsx}`. No `SvgGithub` in Opal (`web/lib/opal/src/icons/` — 206 icons, none named `github*`). |
| GHAPP-07 | Ops runbook with App-registration + dual-process key-provisioning; error catalog names live env vars; `TP_GITHUB_APP_KEY_INVALID` for unparseable key.                                                                                             | `TP_GITHUB_PUBLISH_NOT_CONFIGURED` at `errors.py:487` currently names the RETIRED `TRUST_PACKET_GITHUB_TOKEN` (line 491: `"The TRUST_PACKET_GITHUB_TOKEN env var is unset..."`). `deployment/heroku/` directory to receive new `github-app-runbook.md`.                                                                                                                                                                                                                   |

</phase_requirements>

---

## Summary

Phase 19 replaces the single global PAT + hardcoded vendor repo with a GitHub App auth layer: each enterprise tenant installs the SkiLLLayer App against their private repo, SkiLLLayer mints a scoped per-installation token on demand, and skill PRs land in — and after merge activate from — that tenant's repo. The security blast radius is the trust-import/publish layer: four vendor-target hard-pins in `reviewed_import.py`, `authoring_lifecycle.py`, and `auto_pr.py` must be made tenant-aware (assert tenant's own server-configured install-row target) before the feature delivers its stated outcome.

All code anchors in the CONTEXT.md have been verified against the current tree. Line numbers and function signatures match what was described; drift was minimal and is documented in the Reality Map section below. The dependencies `PyGithub==2.5.0`, `pyjwt==2.12.0[crypto]`, and `cryptography` are all already pinned in `uv.lock` and `requirements/default.txt` — NO new dependencies are needed.

The `enqueue_trust_packet_republish` function already exists at `tasks.py:432`; the PENDING_PR re-mint loop (T7) must wire it into the reconcile cycle in `auto_pr.py`. Security-tests-first (T5) is a hard mandate: tests for cross-tenant isolation, reviewed_import REJECT/ACCEPT, no-secret-in-logs, CSRF replay must be written before T1–T4 implementation.

**Primary recommendation:** Write T5 security tests against mocked seams first. Then implement T1 (install DB) → T2 (token source) → T3 (publisher generalization) → T4 (tenant trust assertions) → T6 (kill silent failure) → T7 (reconcile re-mint) → T8 (CSRF) → T9 (routes+errors) → T10 (UI) → T11 (runbook). T2 is blocked by pre-code gates G1 (customer sign-off) + G2 (eng first-proof).

---

## Architectural Responsibility Map

| Capability                                                | Primary Tier                                          | Secondary Tier | Rationale                                                                                            |
| --------------------------------------------------------- | ----------------------------------------------------- | -------------- | ---------------------------------------------------------------------------------------------------- |
| App JWT signing + installation-token minting              | API/Backend                                           | —              | Server-only secret; never browser. Lives in `github_auth.py` called from Celery PRIMARY worker task. |
| Per-tenant install storage (installation_id, repo)        | Database / Storage                                    | API/Backend    | Schema-per-tenant ORM model in `db/github_install.py`.                                               |
| Publisher target resolution                               | API/Backend                                           | —              | Resolved server-side from install row before publish; must not read from client/projection.          |
| Trust assertion (reviewed_import, auto_pr, lifecycle)     | API/Backend                                           | —              | Security boundary — must assert SERVER install-row target, never client-supplied value.              |
| CSRF state signing + jti burn                             | API/Backend                                           | —              | Signed state emitted server-side; jti burned in Redis TTL on callback.                               |
| Install flow (Connect CTA, OAuth redirect, callback)      | API/Backend (routes) + Frontend Server (Next.js page) | —              | Backend routes gate by FULL_ADMIN; Next.js admin page under `/admin/skills/github`.                  |
| Connect/Reconnect UI                                      | Frontend Server (SSR admin page)                      | —              | New admin route behind FULL_ADMIN; NOT in `/app/skills`.                                             |
| `/app/skills` status-only display                         | Browser / Client                                      | —              | Read-only "Connected to org/repo" text + "Manage in admin" link; no actions.                         |
| Reconnect banner (publish_state → tier/title/body/action) | Browser / Client                                      | —              | Mirror `getCandidateBannerSpec` pattern in `web/src/sections/skilllayer/`.                           |
| Ops runbook                                               | Documentation                                         | —              | `deployment/heroku/github-app-runbook.md`.                                                           |

---

## Standard Stack

### Core (all already pinned — no new dependencies)

| Library        | Version                           | Purpose                                                                                              | Provenance                                                                                                |
| -------------- | --------------------------------- | ---------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| `PyGithub`     | `2.5.0`                           | GitHub API client — `GithubIntegration.get_access_token()` for App JWT → installation token exchange | [VERIFIED: `pyproject.toml:93`, `uv.lock`, `requirements/default.txt`]                                    |
| `PyJWT`        | `2.12.0`                          | RS256 JWT signing for App JWT — `import jwt; jwt.encode({...}, key, algorithm="RS256")`              | [VERIFIED: `uv.lock:5830`, `backend/requirements/default.txt:2780`]                                       |
| `cryptography` | (transitive dep of pyjwt[crypto]) | RSA key loading for RS256 signing                                                                    | [VERIFIED: `uv.lock` — `pyjwt[crypto]` at lines 1669, 3769, 3840, 5809, 7078]                             |
| `redis`        | (existing)                        | jti burn for CSRF replay defense; existing `TenantRedisClient` pattern                               | [VERIFIED: `tasks.py:21–22` — already uses `get_redis_client(tenant_id=tenant_id)` + `_RedisPublishLock`] |

### Supporting (all already present in codebase)

| Library            | Version    | Purpose                                                               | Pattern                                         |
| ------------------ | ---------- | --------------------------------------------------------------------- | ----------------------------------------------- |
| `pydantic`         | (existing) | Request/response model validation; `GitHubRepoTarget` already defined | [VERIFIED: `github_publisher.py:64–69`]         |
| `hmac` (stdlib)    | —          | CSRF state signing (same pattern as `source_preview_token.py`)        | [VERIFIED: `source_preview_token.py:18,57,107`] |
| `hashlib` (stdlib) | —          | Signing key derivation (same as `source_preview_token.py:44–46`)      | [VERIFIED: `source_preview_token.py:17,44`]     |

### PyGithub App-JWT API (confirmed in installed package)

```python
# Confirmed from .venv/lib/python3.11/site-packages/github/GithubIntegration.py:227-244
from github import GithubIntegration
from github.Auth import AppAuth

# AppAuth wraps the App JWT signing; GithubIntegration does token exchange
auth = AppAuth(app_id=int(app_id), private_key=pem_str)
integration = GithubIntegration(auth=auth)
token_result = integration.get_access_token(installation_id)
# token_result.token is the ghs_ installation access token (~1h expiry)
```

[VERIFIED: `Auth.py:185–242`, `GithubIntegration.py:53–244`]

---

## Package Legitimacy Audit

> No new packages. All three libraries are already pinned in `uv.lock` + `requirements/*.txt`. The Package Legitimacy Gate does not apply — installation is a no-op.

| Package                 | Registry | Age       | Verdict | Disposition                          |
| ----------------------- | -------- | --------- | ------- | ------------------------------------ |
| `PyGithub==2.5.0`       | PyPI     | 10+ years | OK      | Already pinned (`pyproject.toml:93`) |
| `pyjwt==2.12.0[crypto]` | PyPI     | 10+ years | OK      | Already pinned (`uv.lock:5830`)      |
| `cryptography`          | PyPI     | 10+ years | OK      | Transitive dep already in lock       |

**Packages removed due to SLOP:** none
**Packages flagged as suspicious:** none

---

## Architecture Patterns

### System Architecture Diagram

```
Admin user browser
  → GET /admin/skills/github (Next.js page, FULL_ADMIN_PANEL_ACCESS SSR check)
      → "Connect" CTA → pre-redirect trust panel → "Continue to GitHub"
      → Emit signed CSRF state = HMAC{tenant_id, user_id, jti, iat, exp}
      → Burn jti in Redis (TTL ~5min)
      → Redirect to GitHub App install screen

GitHub (external)
  → Admin clicks Install, picks repo, grants access
  → GitHub redirects to: GET /api/trust-packet/github/callback?code=&state=&installation_id=

Backend callback route (FULL_ADMIN_PANEL_ACCESS)
  → Validate CSRF state: check signature (HMAC), exp not past, jti not burned in Redis
  → Burn jti in Redis (replay defense)
  → Validate tenant via is_valid_schema_name
  → Store GitHubInstall row in schema-per-tenant DB (installation_id, account_login, repo)
  → Resolve granted repos (0/1/many cardinality picker)
  → Return 200 → frontend shows repo picker / success

PR publish path (Celery PRIMARY worker, scheduled by DynamicTenantScheduler)
  → _configured_github_publish_dependencies(tenant_id):
      → Load install row via get_session_with_current_tenant() + db/github_install.py
      → Mint FRESH installation token: AppAuth(app_id, pem) → GithubIntegration → get_access_token(install_id)
      → Build _PyGitHubTrustPacketClient(token=fresh_token, target=tenant_GitHubRepoTarget)
  → publish_trust_packet(request, client, lock)
      → Draft PR created in tenant's repo

reviewed_import / authoring_lifecycle / auto_pr (trust assertions)
  → Resolve expected_target SERVER-SIDE from install row
  → Assert projection.target == expected_target  (not client-supplied)
  → Assert github_evidence.target == expected_target
  → REJECT (TP_REVIEWED_IMPORT_BLOCKED) if any mismatch

Reconcile cycle (auto_pr.py: run_auto_pr_cycle_for_tenant)
  → PENDING_PR + retryable publish state → enqueue_trust_packet_republish + WARNING log
```

### Recommended Project Structure (new files only)

```
backend/onyx/
├── db/
│   └── github_install.py            # NEW — T1 (ORM + helpers for GitHubInstall model)
├── skills/trust_packet/
│   └── github_auth.py               # MODIFY — T2 (add App JWT + installation-token mint)
│                                    #   Keep github_token_from_env for tests/compat
├── server/features/trust_packet/
│   └── api.py                       # MODIFY — T9 (add /install + /callback routes)

backend/onyx/error_handling/
└── errors.py                        # MODIFY — T11 (update TP_GITHUB_PUBLISH_NOT_CONFIGURED,
                                     #   add TP_GITHUB_APP_KEY_INVALID)

backend/onyx/db/models.py            # ADD GitHubInstall model class (modeled on CandidateSkill)

backend/alembic/versions/
└── <rev_id>_add_github_install.py   # NEW — T1 (DEFAULT tree migration, use /db-migration skill)

deployment/heroku/
└── github-app-runbook.md            # NEW — T11

web/lib/opal/src/icons/
└── github.tsx                       # NEW — T10 (SvgGithub, follow settings.tsx pattern)

web/src/app/admin/skills/
└── github/
    └── page.tsx                     # NEW — T10 (Connect/Reconnect admin page)

web/src/sections/skilllayer/
└── GitHubConnectPanel.tsx           # NEW — T10 (Connect CTA + repo picker + trust panel)
└── GitHubReconnectBanner.tsx        # NEW — T10 (publish_state → banner spec)

tests:
backend/tests/unit/onyx/skills/trust_packet/
└── test_github_app_security.py      # NEW — T5 (cross-tenant, CSRF, no-secret-in-logs)
└── test_reviewed_import_tenant.py   # EXTEND — T5 (REJECT/ACCEPT with tenant-aware target)
```

### Pattern 1: Schema-per-tenant model (mirror CandidateSkill)

**What:** ORM model with NO `tenant_id` column. Postgres search-path (via `schema_translate_map` from `get_session_with_current_tenant()`) isolates by tenant.

**When to use:** All new tenant-scoped data in this phase.

```python
# Source: backend/onyx/db/models.py:908–1015 (CandidateSkill, verified in-tree)
class GitHubInstall(Base):
    """Schema-per-tenant (intentionally NO tenant_id column).
    Isolation comes from the Postgres search-path via get_session_with_current_tenant().
    """
    __tablename__ = "github_installs"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    installation_id: Mapped[int] = mapped_column(Integer, nullable=False)
    account_login: Mapped[str] = mapped_column(String, nullable=False)  # org or user
    account_type: Mapped[str] = mapped_column(String, nullable=False)   # Organization | User
    target_owner: Mapped[str] = mapped_column(String, nullable=False)
    target_repo: Mapped[str] = mapped_column(String, nullable=False)
    installed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("account_login", name="uq_github_installs_account_login"),
        # Re-install upserts overwrite stale installation_id (revoke-then-reinstall self-heals)
    )
```

### Pattern 2: App JWT → installation token (PyGithub 2.5.0)

**What:** Mint a fresh installation access token on demand. Do NOT cache; do NOT store. The App private key never leaves the auth object.

```python
# Source: confirmed from .venv/lib/python3.11/site-packages/github/GithubIntegration.py:227
# and .venv/lib/python3.11/site-packages/github/Auth.py:185-242
import jwt  # pyjwt 2.12.0, already pinned
from github import GithubIntegration
from github.Auth import AppAuth

def mint_installation_token(
    *,
    app_id: int,
    private_key_pem: str,    # env var, NEVER logged
    installation_id: int,
) -> str:
    """Returns a fresh ghs_ token (~1h expiry). Mint-on-demand, no cache."""
    auth = AppAuth(app_id=app_id, private_key=private_key_pem)
    integration = GithubIntegration(auth=auth)
    result = integration.get_access_token(installation_id)
    return result.token   # str: "ghs_..."
```

### Pattern 3: CSRF state signing (mirror source_preview_token.py)

**What:** HMAC-signed state payload bound to tenant_id + user_id + jti; burn jti in Redis with TTL on callback (replay defense).

```python
# Source: confirmed from backend/onyx/skills/trust_packet/source_preview_token.py
# (HMAC-SHA256 pattern with USER_AUTH_SECRET)
import hashlib, hmac, json, secrets, time
from onyx.configs.app_configs import USER_AUTH_SECRET

def mint_github_install_state(*, tenant_id: str, user_id: str) -> str:
    jti = secrets.token_urlsafe(16)
    iat = int(time.time())
    exp = iat + 300  # 5-minute window
    payload = {"tenant": tenant_id, "user": user_id, "jti": jti, "iat": iat, "exp": exp}
    payload_bytes = json.dumps(payload, separators=(",", ":")).encode()
    sig = hmac.new(
        hashlib.sha256(f"github-install-state-v1::{USER_AUTH_SECRET}".encode()).digest(),
        payload_bytes,
        hashlib.sha256,
    ).hexdigest()
    # Burn jti in Redis TTL (key = f"github_install_state_jti:{jti}")
    return f"{payload_bytes.hex()}.{sig}"
```

### Pattern 4: Fresh-token callable thread-through

**What:** T3 threads a callable (not a string token) into `_PyGitHubTrustPacketClient` and `_configured_github_publish_dependencies`. The callable is called right before use to avoid the ~1h expiry window.

```python
# Signature change for _PyGitHubTrustPacketClient (tasks.py:105-111)
# BEFORE:  token: str, target: GitHubRepoTarget = V2_AUTHORING_GITHUB_TARGET
# AFTER:   token_fn: Callable[[], str], target: GitHubRepoTarget
# (target has NO default; missing target = hard error)
class _PyGitHubTrustPacketClient:
    def __init__(self, *, token_fn: Callable[[], str], target: GitHubRepoTarget) -> None:
        self._token_fn = token_fn
        self._target = target

    def _github(self) -> Github:
        return Github(self._token_fn(), per_page=100)  # fresh token every call
```

### Anti-Patterns to Avoid

- **Caching the installation token.** App tokens expire in ~1h. A long-lived Celery process may hold a stale/wrong-tenant token across tenant boundaries if cached in-memory. Mint on demand per D-14.
- **Reading target from client request or projection.** Tenant A can supply tenant B's repo in a request body. Always resolve expected_target server-side from the install row.
- **Logging exc_info on GitHub exceptions.** `task_logger.exception(...)` with `exc_info=True` may serialize the GitHub exception object, which can embed the token string. Use `task_logger.warning(..., exc_info=True)` only AFTER scrubbing. The `_log_unknown_github_publish_error` at `tasks.py:357` already uses `exc_info=True` — verify the exception args don't embed token strings.
- **`tenant_id` column on `github_installs`.** The schema-per-tenant model (confirmed in `CandidateSkill`) provides isolation via Postgres search-path. Adding a `tenant_id` column is a cross-tenant footgun (per E-F1 in the AUTOPLAN review).
- **Raising `HTTPException` directly.** Per `backend/CLAUDE.md` and `backend/onyx/server/CLAUDE.md`, always raise `OnyxError`. The global FastAPI handler converts it to `{"error_code": "...", "detail": "..."}`.
- **Migration in `alembic_tenants/` tree.** Confirmed from production incident #197: single-tenant prod runs ONLY the default tree `backend/alembic/versions/`. New table goes there.

---

## Don't Hand-Roll

| Problem                      | Don't Build                                                   | Use Instead                                                                                 | Why                                                                            |
| ---------------------------- | ------------------------------------------------------------- | ------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------ |
| App JWT signing + clock-skew | Custom `iat/exp` offset logic                                 | `PyGithub.Auth.AppAuth`                                                                     | Already handles clock-skew, key format validation                              |
| Installation token exchange  | Direct `POST /app/installations/{id}/access_tokens` HTTP call | `GithubIntegration.get_access_token(installation_id)`                                       | Handles headers, errors, pagination — already in `_PyGitHubTrustPacketClient`  |
| CSRF state HMAC              | Custom signing scheme                                         | Mirror `source_preview_token.py` — `hmac.new` + `USER_AUTH_SECRET` + field separator `\x1f` | Already in-codebase, audited, same threat model                                |
| Replay defense               | Time-window only                                              | Burn jti in Redis with TTL                                                                  | Short-lived tokens are still replayable within their window without jti burn   |
| Tenant CSRF validation       | Parse tenant from state                                       | `is_valid_schema_name(tenant_id)` from `onyx.db.engine.sql_engine:56`                       | Already imported by middleware; validates schema name regex `^[a-zA-Z0-9_-]+$` |
| Reconnect banner UI          | Custom status-to-UI map                                       | Mirror `CandidateBanner.tsx` (role pattern) + `getCandidateBannerSpec` pattern              | Already implements role="status"/"alert", a11y, Opal design tokens             |

---

## Verified Code Anchors (Current Tree)

### `github_auth.py` — `backend/onyx/skills/trust_packet/github_auth.py`

VERIFIED in-tree. Current state: pure env reader.

- `TRUST_PACKET_GITHUB_TOKEN_ENV_NAMES: tuple[str, ...]` — line 9 (reads `TRUST_PACKET_GITHUB_TOKEN`, `GITHUB_TOKEN`)
- `TRUST_PACKET_GITHUB_PUBLISH_TOKEN_ENV_NAMES` — line 13 (adds `GH_TOKEN`)
- `github_token_from_env(env_names) -> str | None` — lines 19–26

**T2 modifies this file:** Add `mint_installation_token(*, app_id, private_key_pem, installation_id) -> str` using `AppAuth` + `GithubIntegration`. Keep `github_token_from_env` for tests/legacy.

### `github_publisher.py` — `backend/onyx/skills/trust_packet/github_publisher.py`

VERIFIED in-tree (full file read).

- `GitHubRepoTarget` (Pydantic model, frozen) — line 64–69
- `V2_AUTHORING_GITHUB_TARGET = GitHubRepoTarget(owner="parthgupta812", repo="Skills")` — **line 71** [VERIFIED]
- `publish_trust_packet(*, request, client, publish_lock)` — line 184
- `GitHubPublishState` enum — line 40–57 (includes `APP_UNINSTALLED`, `PERMISSION_DENIED`, `REPO_MOVED` — all match UI-SPEC reconnect states)
- `classify_github_publish_error` — line 507 (error classification for reconnect banner states)

**T3 does NOT modify `github_publisher.py` significantly** — the publisher already accepts `target` through `GitHubPublishRequest`. The change is in `tasks.py` threading the tenant-resolved target.

### `tasks.py` — `backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py`

VERIFIED in-tree (full file read).

| Anchor                                            | Actual Line                                                                      | Description                                                                                                        |
| ------------------------------------------------- | -------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| `_PyGitHubTrustPacketClient.__init__` default arg | **line 109–110**                                                                 | `target: GitHubRepoTarget = V2_AUTHORING_GITHUB_TARGET` — T3 removes default                                       |
| `_configured_github_publish_dependencies`         | **lines 385–402**                                                                | Reads `github_token_from_env`; returns `(None, None)` if token absent OR on any exception (broad swallow = T6 fix) |
| `(None, None)` swallow                            | **line 392** (token is None) + **lines 397–402** (broad except → `(None, None)`) | D-06 narrows to genuine missing-env only                                                                           |
| Task on PRIMARY queue                             | **line 408** — `queue=OnyxCeleryQueues.PRIMARY`                                  | `enqueue_trust_packet_generation` already uses PRIMARY; T2 must be present in PRIMARY Celery worker                |
| `enqueue_trust_packet_republish`                  | **lines 432–440**                                                                | Function ALREADY EXISTS — T7 wires it into `reconcile_candidate` for retryable PENDING_PR                          |
| `_log_unknown_github_publish_error`               | **lines 357–372**                                                                | Uses `exc_info=True` — T5/T6 must verify exception objects don't embed tokens                                      |
| `_publish_and_project_authoring_run`              | **lines 651–707**                                                                | The publish path; `github_client is None or publish_lock is None` check at line 673                                |
| `run_trust_packet_generation` `@shared_task`      | **line 847–873**                                                                 | Calls `_configured_github_publish_dependencies(tenant_id=tenant_id)`                                               |
| Import of `V2_AUTHORING_GITHUB_TARGET`            | **line 69**                                                                      | Must be removed from tasks.py once T3 removes the vendor default                                                   |

### `reviewed_import.py` — `backend/onyx/skills/trust_packet/reviewed_import.py`

VERIFIED in-tree (full file read).

| Anchor                                             | Actual Line  | Description                                                                                                                                                                                                                        |
| -------------------------------------------------- | ------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `_require_projection` vendor-target assertion      | **line 265** | `if target != V2_AUTHORING_GITHUB_TARGET: raise TP_REVIEWED_IMPORT_BLOCKED`                                                                                                                                                        |
| `_require_github_evidence` vendor-target assertion | **line 276** | `if github_evidence.target != V2_AUTHORING_GITHUB_TARGET: raise TP_REVIEWED_IMPORT_BLOCKED`                                                                                                                                        |
| `_require_phase_6_skill` hard-pin                  | **line 169** | `if candidate.skill_slug != _SEND_DISCOUNT_OFFER: raise` — **this is an ADDITIONAL vendor-lock beyond the target assertions**; T4 must decide if this too becomes tenant-aware, or if it is left as-is (only one skill slug in V1) |
| `V2_AUTHORING_GITHUB_TARGET` imported              | **line 21**  | Will be replaced with server-resolved tenant target                                                                                                                                                                                |

**⚠ Reality-vs-Design conflict — minor:** The CONTEXT.md says two assertions at `reviewed_import.py:265` and `:276`. Actual line 265 is inside `_require_projection` (checking the projection row's target) and line 276 is inside `_require_github_evidence` (checking the GitHub evidence object target). Both are confirmed vendor-pinned and must be made tenant-aware. Additionally, `_require_phase_6_skill` at line 169 hard-pins the skill slug to `send_discount_offer`. This is a SEPARATE lock not mentioned in the design. For V1 (one customer, one skill), it may be acceptable to leave this; the planner must note this and confirm with the user whether skill-slug generalization is in scope or deferred.

### `authoring_lifecycle.py` — `backend/onyx/skills/trust_packet/authoring_lifecycle.py`

VERIFIED in-tree (full file read).

- `AUTHORING_GITHUB_TARGET = V2_AUTHORING_GITHUB_TARGET` — **line 50** [VERIFIED]
- `TrustPacketAuthoringGenerationPayload._validate_payload` at line 151–153: `if self.publish_target != AUTHORING_GITHUB_TARGET: raise ValueError(...)` — **this validation in the Pydantic model validator also hardcodes the vendor target**. T4 must remove or parameterize this check too.

**⚠ Reality-vs-Design conflict:** The Pydantic model validator in `TrustPacketAuthoringGenerationPayload` (line 151–153) raises if `publish_target != AUTHORING_GITHUB_TARGET`. This is a fifth hard-pin not listed in the canonical refs. T4 must either (a) remove the validator entirely, (b) make it accept any valid `GitHubRepoTarget`, or (c) inject the tenant target at payload-build time. Option (b) is simplest: remove the `!= AUTHORING_GITHUB_TARGET` check and instead rely on the server-side assertion in reviewed_import.

### `auto_pr.py` — `backend/onyx/skills/trust_packet/auto_pr.py`

VERIFIED in-tree (full file read).

- `_target_status_from_run` — **line 138–155** (the OPENED-state gate, line 152: `is_safe_github_pr_url(projection.pr_url, V2_AUTHORING_GITHUB_TARGET)`)
- `reconcile_candidate` — **lines 165–217** — reads projection only, never re-mints. Does NOT enqueue republish on PENDING_PR. T7 adds this.
- `run_auto_pr_cycle_for_tenant` — **lines 235–424** — the outer cycle. `enqueue_trust_packet_republish` is NOT called here currently.
- `V2_AUTHORING_GITHUB_TARGET` imported at **line 46**.

### `api.py` projection-refresh read site

VERIFIED at **line 925** in `backend/onyx/server/features/trust_packet/api.py`:

```python
def _fetch_github_projection_refresh_state(row):
    token = github_token_from_env()   # <-- line 925, reads TRUST_PACKET_GITHUB_TOKEN
    if token is None:
        return None
    ...
    headers = {"Authorization": f"Bearer {token}"}  # direct PAT usage
```

This is the projection-refresh read site (`api.py:925`). T3 must route this through the new install-token seam (resolve install row → mint token → use for GitHub API calls).

Curator-gated RBAC lines confirmed:

- `api.py:365, 425, 469, 493, 533, 560, 600, 715, 736, 757, 786` — all `current_curator_or_admin_user`
- FULL_ADMIN pattern confirmed at `api.py:226, 262` — `require_permission(Permission.BASIC_ACCESS)` for read routes

### `errors.py` — `backend/onyx/skills/trust_packet/errors.py`

VERIFIED in-tree (file is 535 lines).

- `TP_GITHUB_PUBLISH_NOT_CONFIGURED` at **line 487–500**: cause field says `"The TRUST_PACKET_GITHUB_TOKEN env var is unset..."` — CONFIRMED stale, names the RETIRED env var. T11 updates this to name `GITHUB_APP_ID`/`GITHUB_APP_PRIVATE_KEY`.
- `DOCS_URL = "/docs/superpowers/trust-packet-fixture-quickstart.md"` at **line 11** — T11 repoints this.
- `TrustPacketErrorSpec` dataclass at lines 21–38 — the shape for new `TP_GITHUB_INSTALL_*` error codes.

### `error_codes.py` — `backend/onyx/error_handling/error_codes.py`

VERIFIED in-tree (100 lines read).

- `CSRF_FAILURE = ("CSRF_FAILURE", 403)` — **line 29** [VERIFIED]. Maps to HTTP 403 as required by D-08/D-09.
- `OnyxErrorCode` enum — shape confirmed. New TP*GITHUB*\* codes go in `errors.py` (the trust-packet error catalog), not in `error_codes.py` (the global enum). The `errors.py` catalog uses string codes + `OnyxErrorCode.INVALID_INPUT.code` as the outer error_code.

### Multi-tenant helpers

- `get_session_with_current_tenant()` — import path: `from onyx.db.engine.sql_engine import get_session_with_current_tenant` [VERIFIED: `tasks.py:28`]
- `is_valid_schema_name(name: str) -> bool` — **`backend/onyx/db/engine/sql_engine.py:56`** [VERIFIED]. Pattern: `SCHEMA_NAME_REGEX = re.compile(r"^[a-zA-Z0-9_-]+$")`.
- `get_current_tenant_id()` — from `shared_configs.contextvars` [VERIFIED: `sql_engine.py:44`]
- `TenantRedisClient` — **`backend/onyx/redis/tenant_redis_client.py:71`** [VERIFIED]. Already used in `_RedisPublishLock` at `tasks.py:270–303`.
- `get_redis_client(tenant_id=tenant_id)` — already called in `_configured_github_publish_dependencies` at tasks.py:395.

### HMAC/signed-token precedent (for T8 CSRF state)

`backend/onyx/skills/trust_packet/source_preview_token.py` (full file verified):

- Pattern: `hmac.new(_signing_key(), payload.encode("utf-8"), hashlib.sha256).hexdigest()`
- Signing key: `hashlib.sha256(f"onyx-source-preview-token-v1::{USER_AUTH_SECRET}".encode()).digest()`
- Uses `USER_AUTH_SECRET` from `onyx.configs.app_configs`
- Field separator: `\x1f` (unit separator, cannot appear in tenant IDs)
- T8 can mirror this pattern exactly, using a different namespace prefix.

### Web: admin route pattern

- `/admin/skills/github` follows the Next.js App Router convention. Parent: `web/src/app/admin/layout.tsx` which delegates to `web/src/layouts/admin/Layout.tsx`. Authentication check is client-side via SWR hooks (per layout.tsx:12 comment). Server-side RBAC is enforced by the backend route (`require_permission(FULL_ADMIN_PANEL_ACCESS)`).
- New route: `web/src/app/admin/skills/github/page.tsx` — Next.js file-system routing creates `/admin/skills/github`.

### Web: Opal icons

- `SvgGithub` does NOT exist in `web/lib/opal/src/icons/` (206 icons verified, none named `github*`). Must be added before T10. Pattern from `settings.tsx`: export a function `const SvgGithub = ({ size, ...props }: IconProps) => <svg ...>`. Re-export from `web/lib/opal/src/icons/index.ts`.

### Web: `CandidateBanner.tsx`

VERIFIED at `web/src/sections/skilllayer/CandidateBanner.tsx`:

- Props: `{ tier: CandidateBannerTier, title: string, body: string, recoveryLabel?: string | null, onRecover?: () => void }`
- `role={tier === "error" ? "alert" : "status"}` — the a11y pattern D-F8 requires.
- `TIER_CLASS` maps `warning`, `error`, `neutral` to status color tokens.
- In `PROTECTED_PATH_GLOBS` (line 23 of leakage guard): `src/sections/skilllayer/**/*.{ts,tsx}` — any change to CandidateBanner or adding a sibling component in `src/sections/skilllayer/` fires the leakage guard. Must run `npm run brand:leakage:check`.

### Web: leakage guard

`PROTECTED_PATH_GLOBS` in `web/scripts/check-skilllayer-leakage.mjs:11–30`:

- `src/sections/skilllayer/**/*.{ts,tsx}` (line 23) — covers `GitHubConnectPanel.tsx`, `GitHubReconnectBanner.tsx`
- `src/sections/sidebar/AppSidebar.tsx` (line 18) — any `/app/skills` status display touches this
- `/admin/skills/github` is under `/admin/**` which is NOT in PROTECTED_PATH_GLOBS — the admin page itself does not trigger the leakage check, but any touch to `AppSidebar.tsx` does.

---

## Common Pitfalls

### Pitfall 1: Stale/wrong-tenant token from per-process cache

**What goes wrong:** Celery workers are long-lived processes. If an installation token is cached in-memory keyed by `(tenant_id, installation_id)`, a revoked token serves from cache for up to ~1h; worse, a cache miss on eviction could retrieve a token for a different tenant from a warm slot.

**Why it happens:** GitHub installation tokens expire in ~1h but the Celery process may live for days. Cache invalidation requires tracking revocation events (webhooks — V2).

**How to avoid:** D-14 mandates mint-on-demand, no cache. Each publish call mints a fresh token via `GithubIntegration.get_access_token(installation_id)` at call time.

**Warning signs:** Celery task logs showing cached token reuse; GitHub 401s on the first publish after ~1h of idle.

### Pitfall 2: App private key in logs via exc_info

**What goes wrong:** A GitHub API exception may embed the auth token or App JWT in its `args` or `message`. `task_logger.exception(...)` with `exc_info=True` serializes the entire exception chain including args.

**Why it happens:** `_log_unknown_github_publish_error` at `tasks.py:364` calls `task_logger.warning(..., exc_info=True)`. PyGithub exceptions may capture the request headers (which include `Authorization: Bearer ghs_...`).

**How to avoid:** Before logging any GitHub exception, redact token values. T5 caplog tests assert that log output does NOT contain `-----BEGIN`, `ghs_`, or `eyJ` (JWT prefix).

**Warning signs:** caplog test failure in T5.

### Pitfall 3: Tenant A targeting Tenant B's repo (cross-tenant trust injection)

**What goes wrong:** If `reviewed_import.py` resolves the expected target from the `projection_row.github_target_owner/repo` columns (which were written by the publisher), a compromised or confused publisher writing Tenant B's target into Tenant A's projection would pass the assertion. Alternatively, if the expected target is read from the `TrustPacketAuthoringGenerationPayload.publish_target` field (which came from the client's authoring request), a malicious client can supply Tenant B's target.

**Why it happens:** The current code resolves target from the Pydantic payload (which came from the client) and checks `if target != V2_AUTHORING_GITHUB_TARGET`. When V2_AUTHORING_GITHUB_TARGET is replaced with a per-tenant value, the new value MUST come from the server-side install row, not from the payload or projection.

**How to avoid:** D-04 mandates: resolve expected_target server-side from the current tenant's install row inside each assertion. The install row is written by the callback route (which validated CSRF + auth) and lives in the tenant's schema (search-path isolation). A cross-tenant read of the install row is impossible without cross-schema access.

**Warning signs:** T5 cross-tenant security test failure.

### Pitfall 4: App clock-skew (GitHub rejects JWT immediately)

**What goes wrong:** GitHub's App JWT validation requires `iat` to be in the past and `exp` to be ≤10 minutes from `iat`. If the server clock is ahead of GitHub's clock, the JWT is rejected as "not valid yet."

**Why it happens:** Server clocks can drift. GitHub enforces this to prevent token hoarding.

**How to avoid:** D-02 mandates `iat` backdated ~60s (standard GitHub App SDK convention). `PyGithub.Auth.AppAuth` handles this automatically — it sets `iat = now - 60s` internally.

**Warning signs:** GitHub 401 on App JWT exchange; G2 first-proof would catch this in minutes.

### Pitfall 5: Migration in wrong Alembic tree (silent no-op in prod)

**What goes wrong:** A migration in `backend/alembic_tenants/versions/` is never applied in single-tenant prod. The `github_installs` table never exists in prod. The first install attempt raises `ProgrammingError: relation "github_installs" does not exist`.

**Why it happens:** Confirmed from production incident #197 (`candidate_skills` bug, fixed in PR #197). The two-tree Alembic setup (`alembic/` vs `alembic_tenants/`) trips up contributors who add tenant-scoped tables.

**How to avoid:** D-01 mandates the DEFAULT tree `backend/alembic/versions/`. Use the `/db-migration` skill. The table is created in the default schema and isolated by search-path; it is NOT a cross-tenant table.

**Warning signs:** `alembic heads` showing two heads instead of one (if a fake-hex revision ID collides — documented in the Alembic two-tree trap memory).

### Pitfall 6: Two-process secret gap (web vs PRIMARY worker)

**What goes wrong:** `GITHUB_APP_ID` and `GITHUB_APP_PRIVATE_KEY` are set on the Heroku web dyno (frontend) but not on the worker dyno (backend/PRIMARY Celery). The web process can render the Connect UI and validate callbacks, but `_configured_github_publish_dependencies` returns `(None, None)` on the worker (no token found), and every publish silently fails with `PUBLISH_NOT_CONFIGURED`.

**Why it happens:** Heroku has per-app config vars. The web app and Celery worker are separate Heroku apps in the prod topology (per memory: `frontend/backend/2 model servers`). Setting `heroku config:set GITHUB_APP_PRIVATE_KEY=... -a <frontend>` does not set it on the backend.

**How to avoid:** D-13 mandates: set on BOTH `-a <frontend>` AND `-a <worker>`. T11 documents this explicitly in the runbook.

**Warning signs:** Web shows "Connected" but no PRs appear; Celery logs show `PUBLISH_NOT_CONFIGURED`.

### Pitfall 7: `_require_phase_6_skill` undocumented hard-pin

**What goes wrong:** `reviewed_import.py:169` contains `if candidate.skill_slug != _SEND_DISCOUNT_OFFER: raise TP_REVIEWED_IMPORT_BLOCKED`. This check runs BEFORE the target assertions. Any tenant with a skill slug other than `send_discount_offer` is blocked at the import gate regardless of target.

**Why it happens:** This lock was written for the initial single-skill V1 in Phase 6.

**How to avoid:** T4 must address this. For V1 Phase 19 (one named customer, one skill), this may be acceptable to leave as-is. If the customer's skill has a different slug, this MUST be generalized to match the tenant's configured slug. **The planner must surface this as an explicit question to the user before T4 implementation.**

**Warning signs:** Customer can't import any skill that isn't `send_discount_offer`.

---

## Runtime State Inventory

> Not a rename/refactor phase — greenfield additions. But note: the global PAT `TRUST_PACKET_GITHUB_TOKEN`/`GITHUB_TOKEN`/`GH_TOKEN` in current prod env vars must be left in place during the transition (for rollback). The new env vars `GITHUB_APP_ID` and `GITHUB_APP_PRIVATE_KEY` are additive.

| Category            | Items Found                                                                                             | Action Required                                                    |
| ------------------- | ------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ |
| Stored data         | No existing `github_installs` table (new feature)                                                       | Create via migration (T1)                                          |
| Live service config | Heroku: `TRUST_PACKET_GITHUB_TOKEN` currently in prod env                                               | Keep during transition; remove ONLY after App is confirmed working |
| OS-registered state | None                                                                                                    | None                                                               |
| Secrets/env vars    | `GITHUB_APP_ID` + `GITHUB_APP_PRIVATE_KEY` — new vars, must set on BOTH frontend AND worker Heroku apps | Documented in T11 runbook                                          |
| Build artifacts     | None                                                                                                    | None                                                               |

---

## Validation Architecture

> `workflow.nyquist_validation` not explicitly false in `.planning/config.json` (file may not exist) — include section.

### Test Framework

| Property                  | Value                                                                                                             |
| ------------------------- | ----------------------------------------------------------------------------------------------------------------- |
| Framework                 | pytest (uv run pytest)                                                                                            |
| Config file               | `pyproject.toml` (pytest config)                                                                                  |
| Quick run (T5 only)       | `uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_github_app_security.py -xv`                       |
| Full suite (touched dirs) | `uv run pytest backend/tests/unit/onyx/skills/trust_packet/ backend/tests/unit/onyx/background/celery/tasks/ -xv` |

Per `backend/CLAUDE.md`: use **unit tests** (no real services, mock everything) for the security-critical paths. Use `scoped-tests` skill to pick the right target.

### Phase Requirements → Test Map

| Req ID   | Behavior                                                                | Test Type       | Automated Command                                                                                                                 | File                  |
| -------- | ----------------------------------------------------------------------- | --------------- | --------------------------------------------------------------------------------------------------------------------------------- | --------------------- |
| GHAPP-02 | Token minting: success path                                             | unit            | `uv run pytest backend/tests/unit/onyx/skills/trust_packet/test_github_app_security.py::test_mint_installation_token_success -xv` | Wave 0 gap            |
| GHAPP-02 | Token minting: failure → typed OnyxError (not silent)                   | unit            | `...::test_mint_installation_token_failure_raises_onyx_error`                                                                     | Wave 0 gap            |
| GHAPP-04 | Cross-tenant: tenant A cannot mint/use tenant B install                 | unit (security) | `...::test_cross_tenant_install_isolation`                                                                                        | Wave 0 gap — T5 FIRST |
| GHAPP-04 | reviewed_import REJECT(tenant B target)                                 | unit (security) | `backend/tests/unit/onyx/skills/trust_packet/test_reviewed_import_tenant.py::test_reject_tenant_b_target`                         | Wave 0 gap — T5 FIRST |
| GHAPP-04 | reviewed_import ACCEPT(tenant's own target, rewrite)                    | unit (security) | `...::test_accept_own_target`                                                                                                     | Wave 0 gap — T5 FIRST |
| GHAPP-04 | No secret in logs (-----BEGIN / ghs\_ / eyJ)                            | unit (caplog)   | `...::test_no_secret_in_logs_mint_path`                                                                                           | Wave 0 gap — T5 FIRST |
| GHAPP-04 | No secret in logs across publish-error path                             | unit (caplog)   | `...::test_no_secret_in_logs_publish_error_path`                                                                                  | Wave 0 gap — T5 FIRST |
| GHAPP-04 | Scope minimization (contents:write, pull_requests:write, metadata:read) | unit            | `...::test_installation_scope_minimization`                                                                                       | Wave 0 gap            |
| GHAPP-04 | CSRF: valid state accepted                                              | unit            | `...::test_csrf_valid_state_accepted`                                                                                             | Wave 0 gap            |
| GHAPP-04 | CSRF: forged state rejected                                             | unit            | `...::test_csrf_forged_state_rejected`                                                                                            | Wave 0 gap            |
| GHAPP-04 | CSRF: expired state rejected                                            | unit            | `...::test_csrf_expired_state_rejected`                                                                                           | Wave 0 gap            |
| GHAPP-04 | CSRF: replay rejected (jti already burned)                              | unit            | `...::test_csrf_replay_rejected_burned_jti`                                                                                       | Wave 0 gap            |
| GHAPP-05 | Silent failure narrowed: missing env → (None,None); bad key → OnyxError | unit            | `backend/tests/unit/onyx/background/celery/tasks/test_trust_packet_generation.py::test_configure_deps_missing_env_vs_bad_key`     | Wave 0 gap            |
| GHAPP-05 | Reconcile: PENDING_PR + retryable → enqueue_trust_packet_republish      | unit            | `backend/tests/unit/onyx/skills/trust_packet/test_auto_pr.py::test_reconcile_pending_pr_enqueues_republish`                       | Extend existing       |
| GHAPP-01 | Install storage: schema-per-tenant (no tenant_id)                       | unit/db         | `uv run pytest backend/tests/unit/onyx/db/test_trust_packet_candidate_contract.py` (extend for github_install)                    | Extend existing       |

### Sampling Rate

- **Per task commit:** `uv run pytest backend/tests/unit/onyx/skills/trust_packet/ -x --tb=short`
- **Per wave merge:** `uv run pytest backend/tests/unit/onyx/ -x`
- **Phase gate:** Full suite green + `cd web && npm run brand:leakage:check` before `/gsd-verify-work`

### Wave 0 Gaps (must exist BEFORE T1–T4 implementation — T5 mandate)

- [ ] `backend/tests/unit/onyx/skills/trust_packet/test_github_app_security.py` — covers cross-tenant, CSRF, no-secret-in-logs, scope; all tests initially FAIL (written against seams before implementation)
- [ ] `backend/tests/unit/onyx/skills/trust_packet/test_reviewed_import_tenant.py` — extends `test_reviewed_import.py` with REJECT/ACCEPT for tenant-aware target
- [ ] Mock seam for `GithubIntegration.get_access_token` and `AppAuth`

---

## Security Domain

> Phase installs external GitHub tokens and asserts trust boundaries. `security_enforcement` not explicitly disabled.

### Applicable ASVS Categories

| ASVS Category         | Applies                            | Standard Control                                                                            |
| --------------------- | ---------------------------------- | ------------------------------------------------------------------------------------------- |
| V2 Authentication     | yes (GitHub OAuth callback)        | CSRF state signing (HMAC) + jti burn in Redis; `OnyxErrorCode.CSRF_FAILURE` on mismatch     |
| V3 Session Management | yes (CSRF jti as session token)    | Short TTL (5min), single-use jti, Redis burn                                                |
| V4 Access Control     | yes (FULL_ADMIN_PANEL_ACCESS gate) | `require_permission(Permission.FULL_ADMIN_PANEL_ACCESS)` on all install/callback routes     |
| V5 Input Validation   | yes (tenant_id from CSRF state)    | `is_valid_schema_name(tenant_id)` validates against `^[a-zA-Z0-9_-]+$` before any DB access |
| V6 Cryptography       | yes (App JWT RS256, HMAC state)    | PyJWT RS256 for App JWT; `hmac.new` + `hashlib.sha256` for CSRF state — never hand-roll     |

### Known Threat Patterns for GitHub App OAuth flow

| Pattern                                       | STRIDE                 | Standard Mitigation                                                                                              |
| --------------------------------------------- | ---------------------- | ---------------------------------------------------------------------------------------------------------------- |
| CSRF: forged state binding                    | Spoofing               | HMAC-signed state with tenant+user+jti bound in the signature                                                    |
| CSRF: replay attack                           | Elevation of privilege | jti burned in Redis with TTL on callback; second use rejected                                                    |
| Cross-tenant token use                        | Elevation of privilege | Install row is schema-per-tenant; `get_session_with_current_tenant()` scopes reads                               |
| Secret in logs (PEM, ghs\_, JWT)              | Information disclosure | `exc_info=True` scrub; caplog T5 assertions; key held only in auth object, never str-formatted into log messages |
| Tenant A targets Tenant B's repo              | Tampering              | Server-side target resolution from install row; assertion in reviewed_import, auto_pr, authoring_lifecycle       |
| App JWT clock-skew (future-dated)             | Denial of service      | PyGithub `AppAuth` backdates `iat` by ~60s automatically                                                         |
| Installation token expiry during long publish | Denial of service      | Mint-on-demand (D-14); a single publish is well under 1h                                                         |

---

## Environment Availability

> Phase requires GitHub App registration (one-time ops) and Heroku config-var provisioning.

| Dependency                                       | Required By        | Available               | Version                      | Fallback                                       |
| ------------------------------------------------ | ------------------ | ----------------------- | ---------------------------- | ---------------------------------------------- |
| PyGithub                                         | T2 token exchange  | ✓                       | 2.5.0 (pinned)               | —                                              |
| PyJWT[crypto]                                    | T2 App JWT signing | ✓                       | 2.12.0 (pinned)              | —                                              |
| Redis                                            | T8 jti burn        | ✓                       | existing (TenantRedisClient) | —                                              |
| GitHub App registration (G2 first-proof dev App) | G2, T2             | ✗ (not yet registered)  | —                            | Cannot test T2 without a real App registration |
| `.pem` secret in env (dev + prod)                | T2, T11            | ✗ (not set until G2/G1) | —                            | G2 proves this path before product code        |

**Missing dependencies blocking execution:**

- GitHub App registration: blocks G2 + T2 entirely. This is a human step (G2 first-proof).
- `GITHUB_APP_ID`/`GITHUB_APP_PRIVATE_KEY` env vars: blocks T2 runtime; T5 tests must mock these.

**Missing dependencies with fallback:**

- No fallback for App registration — it IS the feature.

---

## State of the Art

| Old Approach                                     | Current Approach                               | When Changed | Impact                                                           |
| ------------------------------------------------ | ---------------------------------------------- | ------------ | ---------------------------------------------------------------- |
| Single global PAT (`TRUST_PACKET_GITHUB_TOKEN`)  | Per-tenant scoped App installation token       | Phase 19     | Removes shared credential, enables enterprise per-repo targeting |
| Hardcoded vendor repo (`parthgupta812/Skills`)   | Per-tenant `GitHubRepoTarget` from install row | Phase 19     | PRs land in tenant's own repo                                    |
| Vendor-locked trust assertions (reviewed_import) | Tenant-aware assertions vs server install row  | Phase 19     | Enables merge → runtime activation from tenant's repo            |

**Deprecated/outdated after Phase 19:**

- `TRUST_PACKET_GITHUB_TOKEN`, `GITHUB_TOKEN`, `GH_TOKEN` env vars: removed from App write path (keep only in PAT fallback for compat/tests).
- `V2_AUTHORING_GITHUB_TARGET` usage in `tasks.py`, `reviewed_import.py`, `authoring_lifecycle.py`, `auto_pr.py`: all replaced by tenant-resolved target.

---

## Assumptions Log

| #   | Claim                                                                                                                                                                                                        | Section                  | Risk if Wrong                                                                      |
| --- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------ | ---------------------------------------------------------------------------------- |
| A1  | `_require_phase_6_skill` (slug hard-pin at `reviewed_import.py:169`) is acceptable to leave as-is for V1 if the pilot customer's skill is `send_discount_offer`; if their slug differs, T4 scope must expand | Code Anchors / Pitfall 7 | Customer's merge → reviewed-import path blocked; no skill activation for Phase 19  |
| A2  | `TrustPacketAuthoringGenerationPayload._validate_payload` (line 151) validator removing/relaxing `publish_target != AUTHORING_GITHUB_TARGET` check is in scope for T4                                        | Code Anchors             | Pydantic validation rejects any tenant's non-vendor `publish_target`; breaks T3/T4 |
| A3  | Heroku `frontend` app serves the web process and `backend` app runs the PRIMARY Celery worker (from project memory)                                                                                          | Environment Availability | Dual-process key provisioning targets wrong apps; PRs never open                   |

---

## Open Questions (RESOLVED)

1. **`_require_phase_6_skill` slug lock in `reviewed_import.py:169`**
   - What we know: Hard-pins `send_discount_offer` as the ONLY importable skill slug. The four target-assertion locations named in the CONTEXT.md do NOT include this function.
   - What's unclear: Is the pilot customer's skill slug `send_discount_offer`? Or do they need a different slug?
   - Recommendation: Confirm with the user before T4 implementation. If slug must change, add `_require_phase_6_skill` generalization to T4 scope.
   - **RESOLVED:** deferred to **Plan 04 Task 1** (`checkpoint:decision`, blocking) — the slug is reconciled against the **G1 customer record** (exact repo + skill) before any T4 code; Task 2 then applies that decision to `:169`. The pin is addressed, not left implicit.

2. **`TrustPacketAuthoringGenerationPayload._validate_payload` at line 151**
   - What we know: Pydantic model validator raises if `publish_target != AUTHORING_GITHUB_TARGET` (vendor constant). This is a fifth hard-pin not listed in the CONTEXT.md.
   - What's unclear: Was this intentionally omitted or an oversight in the design?
   - Recommendation: T4 must remove or relax this check. Simplest: remove the validator entirely and rely on the server-side target assertion in reviewed_import.
   - **RESOLVED:** in scope for T4 — **Plan 04 Task 3** removes/relaxes the validator and relies on the server-side install-row target assertion. The sixth hard-pin is addressed.

3. **Redis key namespace for jti burn**
   - What we know: `TenantRedisClient` prefixes keys with tenant-scoped prefix. The CSRF jti must be unique per jti (cross-tenant burn collision is not a security issue but wastes keyspace).
   - Recommendation: Use key pattern `github_install_state_jti:{jti}` — jti is a random token, globally unique regardless of tenant.
   - **RESOLVED:** accepted — **Plan 05 (T8)** uses the `github_install_state_jti:{jti}` key pattern with a TTL == the state `exp`. Minimum `exp` accommodates an SSO-overlay redirect hop (research open-Q3); start at 10 min and confirm against the pilot's SSO during G2.

---

## Sources

### Primary (HIGH confidence — verified in current codebase)

- `backend/onyx/skills/trust_packet/github_auth.py` — verified line 9 (env var names), line 19 (function signature)
- `backend/onyx/skills/trust_packet/github_publisher.py` — verified lines 40–71 (GitHubRepoTarget, V2_AUTHORING_GITHUB_TARGET, publish_trust_packet, error states)
- `backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py` — verified lines 105–402, 432–440, 847–873
- `backend/onyx/skills/trust_packet/reviewed_import.py` — verified lines 21, 169, 257–276
- `backend/onyx/skills/trust_packet/authoring_lifecycle.py` — verified lines 46, 50, 151–153
- `backend/onyx/skills/trust_packet/auto_pr.py` — verified lines 46, 138–155, 165–217
- `backend/onyx/server/features/trust_packet/api.py` — verified lines 24–25, 226, 262, 365, 425, 469, 493, 533, 560, 600, 715, 736, 757, 773, 786, 925
- `backend/onyx/db/models.py:908–1015` — CandidateSkill schema-per-tenant model (precedent for T1)
- `backend/onyx/error_handling/error_codes.py` — verified OnyxErrorCode enum, CSRF_FAILURE at line 29
- `backend/onyx/skills/trust_packet/errors.py:487` — TP_GITHUB_PUBLISH_NOT_CONFIGURED stale fix-text confirmed
- `backend/onyx/db/engine/sql_engine.py:56` — is_valid_schema_name confirmed
- `backend/onyx/skills/trust_packet/source_preview_token.py` — HMAC pattern (T8 precedent)
- `pyproject.toml:93` + `uv.lock:5830` + `requirements/default.txt:2780` — PyGithub 2.5.0, PyJWT 2.12.0 pinned
- `.venv/lib/python3.11/site-packages/github/Auth.py:185–242` — AppAuth, get_installation_auth confirmed
- `.venv/lib/python3.11/site-packages/github/GithubIntegration.py:227–244` — get_access_token API confirmed
- `web/src/sections/skilllayer/CandidateBanner.tsx` — role/live-region pattern confirmed
- `web/scripts/check-skilllayer-leakage.mjs:11–30` — PROTECTED_PATH_GLOBS confirmed

### Secondary (MEDIUM confidence — design doc, not re-verified line-by-line)

- `~/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-claude-nostalgic-shirley-783534-design-20260613-210319.md` — AUTOPLAN REVIEW (CEO + Design + Eng + DX phases), all design decisions

### Tertiary (LOW confidence — none for this phase)

None. All implementation decisions come from code-verified AUTOPLAN review.

---

## Metadata

**Confidence breakdown:**

- Standard stack (deps): HIGH — all verified in lock file + installed .venv
- Architecture (code anchors): HIGH — all anchor files read and verified, line numbers confirmed
- Pitfalls: HIGH — derived from actual code state + AUTOPLAN engineering findings
- UI patterns: HIGH — CandidateBanner, leakage guard, Opal icons all verified

**Research date:** 2026-06-14
**Valid until:** 2026-07-14 (stable codebase; fast-moving only in trust_packet/ module)

---

## Project Constraints (from CLAUDE.md)

These directives from root `CLAUDE.md` + area `CLAUDE.md` files are binding on all plans:

**Root CLAUDE.md:**

- Multi-tenancy is implicit: use `get_session_with_current_tenant()` in any new session-using code.
- EE overlays OSS: check `backend/ee/onyx/` for any EE overrides of touched files.
- Raise `OnyxError`, never `HTTPException`.
- Every LLM call must open a tagged `LLMFlow` span. **This phase has NO LLM calls — the LLMFlow rule does not apply. Note explicitly to avoid spurious compliance checking.**
- All ORM access goes through `backend/onyx/db/` helpers — never inline `session.query(...)` from `server/` or `background/`.
- SkiLLLayer theme overrides in `web/src/app/css/skilllayer-theme.css`. Run `cd web && npm run brand:leakage:check` on any touch to `src/sections/skilllayer/**`, `AppSidebar.tsx`, auth, app shell.

**backend/CLAUDE.md:**

- Use `@shared_task`, never `@celery_app.task`.
- Always pass `expires=` when enqueuing (new T8/T9 enqueues must include expires).
- Tests: unit (no real services, mock everything) for security-critical paths; scoped-tests skill for test selection.
- EE overlay: check `backend/ee/onyx/server/features/` for any EE override of `trust_packet/api.py`.

**backend/onyx/db/CLAUDE.md:**

- NEW TABLE touching tenant-scoped data: GitHub installs ARE tenant-scoped. However, **the `github_installs` table goes in the DEFAULT alembic tree `backend/alembic/versions/`** (NOT `alembic_tenants/`) per D-01 and the prod incident #197. This contradicts the CLAUDE.md rule "New table touching tenant-scoped data → goes in alembic_tenants/" — D-01 overrides this for the same reason CandidateSkill landed in the default tree.
- Use `/db-migration` skill.

**web/CLAUDE.md:**

- Do NOT use `web/src/components/icons/icons.tsx` — forbidden (D-F6). Add `SvgGithub` to `web/lib/opal/src/icons/` only.
- Always use Opal `Button`, `Text`, `Content` — no raw HTML.
- Icons from `@opal/icons` only.
- `useSWR` for data fetching on client side.
- Regular functions (not arrow functions) for React components.

**backend/onyx/server/CLAUDE.md:**

- No `response_model=` on route functions — annotate return type on the function.
- `require_permission(Permission.FULL_ADMIN_PANEL_ACCESS)` from `onyx/auth/permissions.py`, `Permission` from `onyx/db/enums.py`.
- DB queries belong in `backend/onyx/db/`.
