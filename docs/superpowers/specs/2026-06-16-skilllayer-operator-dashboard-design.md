# SkiLLLayer Operator Dashboard + Invite→Provision (Phase 2) — Design

**Date:** 2026-06-16
**Status:** Approved design; ready for `writing-plans`
**Author:** brainstorming session (Nirmit + Claude)
**Predecessor:** `docs/superpowers/specs/2026-06-15-skilllayer-multi-tenant-onboarding-design.md`
(Phase 2 was an outline there; this is its standalone spec.)

## Goal

Give SkiLLLayer staff ("operators") a web dashboard to onboard customer
companies. An operator invites a company by **company name + admin email**; the
backend provisions a **new fully isolated Onyx tenant**, records it in a
`company` registry, emails the admin an invite, and the admin signs up into
their own tenant as its **ADMIN**. Phase 1 built the multi-tenant foundation;
Phase 2 is the operator-facing surface plus the invite→provision flow on top.

## Relationship to Phase 1 / deployment dependency

- **Phase 1 foundation is MERGED** (PR #219): native multi-tenancy,
  data-plane-only, invite-only. Flags `CONTROL_PLANE_ENABLED`,
  `ALLOW_SELF_SERVE_TENANT_CREATION`; `get_or_provision_tenant` rejects unmapped
  signups with `OnyxError(EMAIL_NOT_ON_ALLOWLIST)`; the entrypoint migrates both
  alembic trees under MT.
- **A prod cutover is in progress in another session** (enable `MULTI_TENANT` on
  `skilllayer-onyx-api`, provision the HQ tenant). It is currently **BLOCKED on a
  migration fix (PR #222)** — gives the `schema_private` alembic tree its own
  `version_table` so it does not collide with the default tree's
  `public.alembic_version` on a single-tenant→MT conversion.
- **Phase 2 does NOT need MT live to be specced or planned**, but **Phase 2
  deployment depends on the Phase 1 cutover landing.** `provision_tenant` raises
  `OnyxError(SINGLE_TENANT_ONLY)` until `MULTI_TENANT=true`, an HQ tenant exists,
  and `SUPER_USERS` is set. Phase 2 ships behind that cutover; PR #222 unblocks
  it.

## Decisions locked (with rationale)

Carried forward from the Phase 1 / overall design:

1. **One company = one Onyx tenant (schema-per-tenant), full isolation.** Reuse
   `provision_tenant()` — Onyx's only real per-customer isolation primitive.
2. **Invite-only; operator auth = `SUPER_USERS` env allowlist.** Operators are
   normal users in a dedicated **HQ tenant**; emails in `SUPER_USERS` unlock the
   operator dashboard + cross-tenant provisioning. Data-plane-only (no control
   plane).

Decided in this brainstorm:

3. **Provisioning is SYNCHRONOUS with a persisted status row (NO Celery).** The
   invite handler writes the `company` row = `PROVISIONING` (commit), runs
   `provision_tenant` **inline**, then flips `ACTIVE` (+ send invite email) or
   `FAILED` (+ `rollback_tenant_provisioning`), and returns the final row.
   _Rationale:_ simpler than an async Celery task + polling protocol; and the
   persisted row means a **Heroku H12** (router 30s timeout — provisioning runs
   Alembic migrations + Vespa setup inline, often >30s) never loses state: the
   table reconciles to truth on the next list refresh. _This diverges from the
   2026-06-15 outline's "enqueue Celery provision task."_ It is a reversible
   decision — if provisioning routinely exceeds 30s in practice, revisit
   async+Celery (see Risks).
4. **Operator actions in scope:** list companies (with a seat/user-count
   column), invite company, **resend-invite** (ACTIVE rows), **retry-failed**
   (FAILED rows → re-run the shared provision core).
5. **Suspend/delete company is DEFERRED** to its own later phase. It is
   destructive and Onyx has no clean tenant-suspend primitive; doing it safely
   (revoke sign-in, stop indexing, retain or purge data, reversibility) is a
   project in itself. _This diverges from the outline's `SUSPENDED` status and
   "optional suspend" — Phase 2 ships only `PROVISIONING | ACTIVE | FAILED`._
6. **Operator nav = gated sidebar entry.** An "Operator" item appears in the app
   sidebar only when `is_cloud_superuser=true`, linking to
   `/operator/companies`. Reuses the existing flag and mirrors the admin
   sidebar; zero new auth plumbing client-side.
7. **Email-failure handling: keep ACTIVE, log, Resend.** If `provision_tenant`
   succeeds but `send_user_email_invite` then raises (SES hiccup), the row stays
   **ACTIVE** (the tenant is healthy) and the error is logged; the operator uses
   **Resend**. We do **not** mark `FAILED` for an email hiccup — that would
   misrepresent a live tenant and trigger a destructive retry against an
   already-provisioned tenant (`user_owns_a_tenant` → `CONFLICT`).

## End-state flow (synchronous)

```
SkiLLLayer operator ──login──▶ HQ tenant (schema tenant_<hq>)
   │  is_cloud_superuser=true  →  sidebar shows "Operator" → /operator/companies
   │
   ▼  POST /operator/companies/invite { company_name, admin_email }   (operator-gated)
Operator API handler (HQ-tenant request; registry I/O via get_session_with_shared_schema)
   │  1. validate body (Pydantic: admin_email EmailStr; company_name trimmed, non-empty)
   │  2. pre-check user_owns_a_tenant(admin_email)  ──True──▶ raise OnyxError(CONFLICT)
   │  3. tenant_id = TENANT_ID_PREFIX + uuid4()
   │  4. INSERT company row (status=PROVISIONING, created_by=operator.email)  ──COMMIT──
   │  5. _provision_and_activate(row):
   │        await provision_tenant(tenant_id, admin_email)     # schema + migrations +
   │        │                                                  # default keys + Vespa +
   │        │                                                  # maps admin (add_users_to_tenant)
   │        ├─ success: try send_user_email_invite(admin_email, operator, AUTH_TYPE)
   │        │              except → log error, stay ACTIVE       # decision #7
   │        │           status = ACTIVE ; COMMIT
   │        └─ except OnyxError: rollback_tenant_provisioning(tenant_id)   # best-effort
   │                            status = FAILED ; COMMIT ; re-raise
   ▼  return final company row
Admin receives email → signs up at WEB_DOMAIN → get_tenant_id_for_email routes to
   own tenant → first user → ADMIN → uses normal Onyx admin tooling for coworkers.
```

`provision_tenant` already maps the admin via
`assign_tenant_to_user → add_users_to_tenant([email], tenant_id)`, so the
handler does **not** separately call `add_users_to_tenant`. On failure,
`rollback_tenant_provisioning` drops the schema **and** the mappings, so a later
`retry` re-runs cleanly against the same `tenant_id`.

## Backend design

All file references are existing code unless marked **(new)**.

### Data model — `Company` (shared `public` schema)

New ORM model in `backend/onyx/db/models.py`, sibling to `UserTenantMapping` /
`AvailableTenant`, with `__table_args__ = ({"schema": "public"},)`:

| column         | type               | notes                                |
| -------------- | ------------------ | ------------------------------------ |
| `tenant_id`    | `str`, **PK**      | the provisioned tenant id            |
| `company_name` | `str`              | human label (Onyx stores none today) |
| `admin_email`  | `str`, **indexed** | first/primary admin                  |
| `status`       | `str` (String col) | app-level `CompanyStatus` value      |
| `created_by`   | `str`              | operator email who invited           |
| `created_at`   | `datetime`         | server default now                   |
| `updated_at`   | `datetime`         | `onupdate` now                       |

- **`CompanyStatus`** is an **app-level `str` Enum** (`PROVISIONING | ACTIVE |
FAILED`) stored in a **`String` column** (not a Postgres enum) — matches Onyx's
  existing status-column convention and avoids a PG-enum migration. Verify the
  exact convention against a neighboring status column during planning.
- **Consider a unique index on `admin_email`** to prevent two companies for the
  same admin under concurrent invites (planning decision; the `user_owns_a_tenant`
  pre-check + `provision_tenant`'s internal `CONFLICT` already guard the _tenant
  mapping_, but two `company` rows could still be inserted). Tradeoff: a unique
  constraint also blocks re-inviting a previously-used admin email; since
  **retry reuses the existing row**, that is acceptable.

### Migration

Shared/public table → the migration goes in the **`backend/alembic_tenants/`
(schema_private / `PublicBase`) tree**, authored via the **`db-migration`
skill**. Note: that skill's tree-description table is **backwards** — trust
`alembic_tenants/env.py`, which targets `PublicBase`. Give the revision a
**unique revision id** (do **not** reuse a fake-hex id that could collide with
the default tree — the cross-tree collision is exactly what PR #222 addresses).

### DB accessors — `backend/ee/onyx/db/company.py` **(new)**

Repo rule: no inline `session.query(...)` in `server/`. CRUD lives here,
siblings: `connector.py`, `document.py`, …. Each function takes an explicit
**shared-schema** `Session`:

- `create_company(db, tenant_id, company_name, admin_email, created_by) -> Company`
- `get_company(db, tenant_id) -> Company | None`
- `list_companies(db) -> list[Company]`
- `set_company_status(db, tenant_id, status) -> Company`

### Multi-tenant session safety (the crux)

The operator request executes in **HQ-tenant context** (the operator is a user
in the HQ tenant). The `company` registry lives in **`public`**. Every registry
read/write therefore uses **`get_session_with_shared_schema()`**
(`backend/onyx/db/engine/sql_engine.py`) — **never** the default
`get_session` (which would bind to the HQ tenant schema and leak the registry
into HQ). `provision_tenant` / `rollback_tenant_provisioning` manage their own
sessions/schema internally and are called as-is.

### Operator auth — `current_operator` dependency

`backend/ee/onyx/auth/users.py` already has `current_cloud_superuser`
(`users.py:41`), but it is **API-key + `SUPER_USERS`** — wrong for a browser
dashboard. Add a **session-based** `current_operator` **(new)** in the same
module:

> authenticated `current_user` **AND** `user.email ∈ SUPER_USERS` →
> else `raise OnyxError(INSUFFICIENT_PERMISSIONS)` (403).

Use the **same predicate** that sets `is_cloud_superuser` on the user response
(`= user.email in super_users_list`, `backend/onyx/server/manage/users.py:935`;
`SUPER_USERS` JSON list at `backend/ee/onyx/configs/app_configs.py:117`) so
server gate and client nav agree.

### Router — `backend/ee/onyx/server/tenants/operator_api.py` **(new)**

Prefix `/operator`; **every** route `Depends(current_operator)`. Registers via
the `backend/ee/onyx/server/tenants/api.py` aggregator → `backend/ee/onyx/main.py`.

| method + path                                        | behavior                                                                                                |
| ---------------------------------------------------- | ------------------------------------------------------------------------------------------------------- |
| `GET  /operator/companies`                           | `list_companies`; for **ACTIVE** rows attach `seat_count = get_tenant_count(tenant_id)`, else `null`.   |
| `POST /operator/companies/invite`                    | the synchronous flow above; returns the final `CompanyResponse`.                                        |
| `POST /operator/companies/{tenant_id}/resend-invite` | **ACTIVE** only (else `CONFLICT`): `send_user_email_invite` again.                                      |
| `POST /operator/companies/{tenant_id}/retry`         | **FAILED** only (else `CONFLICT`): flip `PROVISIONING` (commit), re-run `_provision_and_activate(row)`. |

- **`_provision_and_activate(db, row)` (new, shared)** is the provision core used
  by both **invite** and **retry**: `await provision_tenant` → email (best-effort
  per #7) → `ACTIVE`; on `OnyxError` → `rollback_tenant_provisioning` → `FAILED`
  → re-raise.
- **`get_tenant_count`** = `backend/ee/onyx/server/tenants/user_mapping.py:340`.
  The per-ACTIVE-row call is **N+1** but fine at operator scale; batch later if
  needed (no silent cap — list returns all rows).
- **Status-precondition violations** (resend on non-ACTIVE, retry on non-FAILED)
  raise `OnyxError(CONFLICT)` — the closest existing code; **no new error codes.**

### Pydantic models (validate every body)

- `InviteCompanyRequest`: `company_name: str` (trimmed, non-empty), `admin_email:
EmailStr`. Normalize `admin_email` to match how `user_mapping` stores it.
- `CompanyResponse`: `tenant_id`, `company_name`, `admin_email`, `status`,
  `seat_count: int | None`, `created_by`, `created_at`, `updated_at`.

### Error handling (no new codes)

`OnyxErrorCode` already has everything needed: `EMAIL_NOT_ON_ALLOWLIST`,
`CONFLICT`, `INSUFFICIENT_PERMISSIONS`, `INTERNAL_ERROR`, `SINGLE_TENANT_ONLY`
(`backend/onyx/error_handling/error_codes.py`). Raise
`OnyxError(code, detail, *, status_code_override=None)`
(`backend/onyx/error_handling/exceptions.py:35`); the global handler
(`backend/onyx/main.py`) renders the canonical `{error_code, detail}`. **Never
raise `HTTPException`.** Map known raises:

- `user_owns_a_tenant(admin_email)` True → `CONFLICT`.
- `provision_tenant` failures → propagate its `OnyxError` (incl.
  `SINGLE_TENANT_ONLY` pre-cutover, `CONFLICT` if email already owns a tenant).
- `send_user_email_invite` `ValueError` (email not configured) → translate to
  `OnyxError(INTERNAL_ERROR)` on **resend** (on **invite** it is caught and
  logged per #7, row stays ACTIVE).

## Frontend design

Clone the **`web/src/app/admin/token-rate-limits/page.tsx`** pattern:
`SettingsLayouts.Root/Header/Body` + `useSWR(url, errorHandlingFetcher)` +
`Modal` + `Formik` + `toast` + `mutate`.

### Files

- `web/src/app/operator/layout.tsx` **(new)** — calls `requireOperatorAuth()`.
- `web/src/app/operator/companies/page.tsx` **(new)** — the dashboard.
- `web/src/app/operator/companies/lib.ts` **(new)** — fetch helpers
  (`inviteCompany`, `resendInvite`, `retryCompany`) + the `Company` /
  `CompanyStatus` client types.
- `web/src/lib/operator-routes.ts` **(new)** — parallel to
  `web/src/lib/admin-routes.ts`.
- `requireOperatorAuth()` **(new)** in `web/src/lib/auth/requireAuth.ts` —
  mirrors `requireAdminAuth()`; redirects if `!is_cloud_superuser`. (Client
  `User` type, `web/src/lib/types.ts`, already has `role` + optional
  `is_cloud_superuser`.)

### Gating + nav

- **Server-side gate:** `web/src/app/operator/layout.tsx` → `requireOperatorAuth()`
  redirects non-operators (same model as `web/src/layouts/admin/Layout.tsx` →
  `requireAdminAuth()`).
- **Sidebar entry (decision #6):** add an "Operator" item to the app sidebar,
  rendered only when `user.is_cloud_superuser`, linking to `/operator/companies`.
  Strings must be **SkiLLLayer-safe** (no "Onyx"/"Danswer"/etc.).

### Table + actions

Columns: **company name / admin email / status / seats / created**, plus a
row-actions cell. Status uses Opal **`Tag`**
(`web/lib/opal/src/components/tag/components.tsx`): **PROVISIONING = blue**,
**ACTIVE = green**, **FAILED = amber**. Seats = `seat_count` for ACTIVE rows,
`—` otherwise. Row actions: **Resend** on ACTIVE, **Retry** on FAILED.

### Invite modal

`Modal` (`web/src/refresh-components/Modal.tsx`) + Formik + **Yup**
(`company_name` required/trimmed, `admin_email` email/required). On submit show a
**submitting** state (provisioning is slow). On success → `toast` + `mutate`. On
**fetch timeout** (browser/router H12 while provisioning runs >30s) → toast
_"Provisioning is taking longer than expected — refresh for status"_ and
**`mutate` anyway**: the `PROVISIONING` row is already persisted server-side and
the list reconciles on refresh.

### Polling

`useSWR(url, errorHandlingFetcher)` with `refreshInterval` = **2000ms while any
row is PROVISIONING, else 0**.

### Brand leakage

`cd web && npm run brand:leakage:check` must pass
(`web/scripts/check-skilllayer-leakage.mjs` scans protected paths incl. the app
sidebar for forbidden tokens). New `/operator/**` files are not protected globs
but must still avoid forbidden tokens. Pages inherit
`web/src/app/css/skilllayer-theme.css` via Tailwind — **no new CSS**.

## Testing

**Backend (primary).** Mirror the monkeypatch style of
`backend/tests/unit/ee/onyx/server/tenants/test_get_or_provision_tenant.py`.
Patch `provision_tenant`, `rollback_tenant_provisioning`,
`send_user_email_invite`, `user_owns_a_tenant`, `get_tenant_count`, and the
shared-schema session. Cases:

- **gate:** non-`SUPER_USERS` user → `INSUFFICIENT_PERMISSIONS` (403); operator
  passes.
- **invite CONFLICT:** `user_owns_a_tenant` True → `CONFLICT`, no provisioning.
- **invite happy:** `provision_tenant` ok → row `ACTIVE`, `send_user_email_invite`
  called once.
- **invite provision-failure:** `provision_tenant` raises `OnyxError` →
  `rollback_tenant_provisioning` called, row `FAILED`, `OnyxError` re-raised.
- **invite email-failure:** provision ok but `send_user_email_invite` raises →
  row still `ACTIVE` (decision #7).
- **resend:** ACTIVE → email sent; non-ACTIVE → `CONFLICT`.
- **retry:** FAILED → provision core re-run; non-FAILED → `CONFLICT`.
- **list:** rows returned; `seat_count` via `get_tenant_count` for ACTIVE only.

Scoped run: `uv run pytest backend/tests/unit/ee/onyx/server/tenants -xv`.

**Frontend.** Manual verify via `preview_start`: operator login → sidebar
"Operator" → `/operator/companies`; invite modal happy path; status badge
colors; polling flips PROVISIONING→ACTIVE; Resend (ACTIVE) and Retry (FAILED)
buttons. `npm run brand:leakage:check` green. (Playwright E2E deferred — needs
an MT-enabled test env.)

## Repo guardrails (must hold)

- Raise **`OnyxError`**, never `HTTPException`.
- **Validate every body** with Pydantic models.
- **All ORM via** `backend/onyx/db/` or `backend/ee/onyx/db/` helpers — no inline
  `session.query` in `server/`.
- **Gate every operator route** with `Depends(current_operator)`.
- **Multi-tenant-safe sessions:** registry I/O via `get_session_with_shared_schema()`.
- **SkiLLLayer Trust-Packet / brand-leakage rules** per `backend/CLAUDE.md` and
  root `CLAUDE.md`; never log raw credentials.

## Out of scope (YAGNI)

- **Suspend / delete company** — its own later phase (destructive; no clean
  tenant-suspend primitive).
- Billing / seats / plans per company.
- Per-company custom domains / SSO.
- Pre-provisioned (warm) tenant pool — provision on demand.
- Open self-serve signup.
- Managed `platform_admins` table + operator self-service (env allowlist first).
- A standalone operator deployment.

## Risks & dependencies

1. **Needs Phase 1 cutover live** (`MULTI_TENANT=true` + HQ tenant +
   `SUPER_USERS`); until then `provision_tenant` raises `SINGLE_TENANT_ONLY`.
   PR #222 unblocks the cutover.
2. **Heroku H12 on slow provisioning** (Alembic + Vespa inline, often >30s).
   _Accepted_, mitigated by the persisted `PROVISIONING` row + reconcile-on-
   refresh. Reversible: if provisioning routinely exceeds 30s, revisit
   async+Celery (the 2026-06-15 outline's approach).
3. **Session leakage:** registry ops MUST use `get_session_with_shared_schema()`
   — the operator request runs in HQ-tenant context.
4. **Concurrency:** two operators inviting the same `admin_email` near-
   simultaneously both pass the pre-check; the second `provision_tenant` hits its
   internal `CONFLICT` → second row `FAILED` + rollback (which only touches the
   second tenant_id). A **unique index on `admin_email`** would block the
   duplicate `company` row outright — recommended; confirm in planning.
5. **Email config dependency** (SES in prod, `ENABLE_EMAIL_INVITES=true`);
   invite/resend email failures handled per decisions #7 / error mapping.
6. **N+1 `get_tenant_count`** in the list — acceptable at operator scale.

## Build order

1. **Backend:** `Company` model + migration (db-migration skill) →
   `ee/onyx/db/company.py` → `current_operator` → `operator_api.py` + register →
   unit tests (scoped) green.
2. **Frontend:** `requireOperatorAuth` + `/operator` layout + routes → companies
   page (clone token-rate-limits) → invite modal → polling → sidebar entry →
   `brand:leakage:check` green → manual preview verify.
3. **Ship behind the Phase 1 cutover** (PR #222 → cutover → Phase 2).
