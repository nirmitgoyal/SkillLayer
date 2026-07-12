# SkiLLLayer Multi-Tenant Company Onboarding — Design

**Date:** 2026-06-15
**Status:** Approved design; Phase 1 ready for planning
**Author:** brainstorming session (Nirmit + Claude)

## Goal

Give SkiLLLayer staff ("operators") a dashboard to onboard customer companies.
An operator invites a company by **company name + admin email**; the system
creates a fully isolated workspace for that company and emails its admin an
invite. The admin signs up into their own workspace as its ADMIN and from there
uses normal Onyx admin tooling to add coworkers.

## Decisions locked (with rationale)

1. **One company = one Onyx tenant (schema-per-tenant), full isolation.**
   Onyx's _only_ real per-customer isolation primitive is the multi-tenant
   system (separate Postgres schema + separate search index). There is **no
   row-level "organization" model**. Building one from scratch would be more
   work and leak-prone, so we enable the machinery Onyx already ships
   (`provision_tenant()`).
2. **Target env is near-greenfield.** `app.skilllayer.tech` has little/no real
   customer data to protect, so we can enable multi-tenancy cleanly and treat
   current data as disposable — no complex in-place migration of live tenants.
3. **Operator access = `SUPER_USERS` env allowlist.** No platform-admin role or
   control plane exists today. Reuse Onyx's existing EE super-user concept:
   operators are normal users in a dedicated **HQ tenant**, and emails listed
   in `SUPER_USERS` unlock the operator dashboard + cross-tenant provisioning.
   A managed `platform_admins` table can come later if self-service operator
   management is needed.
4. **Invite-only (closed) signup.** Only operators create companies. A new email
   can sign in only if it was already mapped to a tenant (by an operator invite
   or by a company admin's own per-tenant invite). Self-serve tenant creation on
   signup is **disabled**. Matches the stated flow and minimizes abuse surface.
5. **Provisioning runs data-plane-only (no control plane).** Prod has no
   `CONTROL_PLANE_API_BASE_URL` / `DATA_PLANE_SECRET`. `notify_control_plane()`
   is guarded to no-op when no control plane is configured.

## Verified environment facts (skilllayer-onyx-api, 2026-06-15)

- `MULTI_TENANT` **unset** → currently single-tenant. (This is what we change.)
- No `CONTROL_PLANE_*`, no `DATA_PLANE_*`, no `SUPER_USERS` set today.
- `AUTH_TYPE=basic`.
- Email works: SMTP via AWS SES, `ENABLE_EMAIL_INVITES=true`,
  `EMAIL_FROM=noreply@mail.skilllayer.tech`, `WEB_DOMAIN=https://app.skilllayer.tech`.

## End-state architecture

```
SkiLLLayer operators ──login──▶ HQ tenant (schema tenant_<hq>)
   │  (email ∈ SUPER_USERS unlocks /operator)
   │
   ▼  POST /operator/companies/invite {company_name, admin_email}
Operator API (operator-gated)
   │  insert company row (status=PROVISIONING)
   │  enqueue Celery provision task
   ▼
Celery: provision_tenant(tenant_id, admin_email)
   ├─ create_schema_if_not_exists           (new Postgres schema)
   ├─ run_alembic_migrations                (tenant migration tree)
   ├─ configure_default_api_keys            (seed LLM providers)
   ├─ setup_onyx                            (search settings + Vespa indices)
   ├─ add_users_to_tenant(admin_email)      (UserTenantMapping route)
   ├─ company.status = ACTIVE
   └─ send_user_email_invite(admin_email)   ──email──▶ company admin
                                                          │
                                       signup at WEB_DOMAIN, routed by
                                       get_tenant_id_for_email → own tenant,
                                       first user → ADMIN
```

## New data model

One new table, `company`, in the shared `public` schema (lives next to
`UserTenantMapping` / `AvailableTenant`):

| column         | type     | purpose                                            |
| -------------- | -------- | -------------------------------------------------- |
| `tenant_id`    | str, PK  | the provisioned tenant id                          |
| `company_name` | str      | human-readable label (Onyx stores none today)      |
| `admin_email`  | str      | first/primary admin                                |
| `status`       | enum     | `PROVISIONING` / `ACTIVE` / `FAILED` / `SUSPENDED` |
| `created_by`   | str      | operator email who invited                         |
| `created_at`   | datetime |                                                    |
| `updated_at`   | datetime |                                                    |

Reused unchanged: `UserTenantMapping`, `provision_tenant()` / `setup_tenant()` /
`rollback_tenant_provisioning()`, `send_user_email_invite()`, the per-tenant
admin invite flow (`PUT /manage/admin/users`).

## Phase 1 — Enable multi-tenancy (foundation) — SPEC THIS FIRST

The dashboard is meaningless without this. Scope:

1. **Flags.** `MULTI_TENANT=true` on the backend; mirror any `NEXT_PUBLIC_`
   value the web app needs.
2. **Data-plane-only provisioning.** Guard `notify_control_plane()` (and any
   data-plane-token call) so provisioning succeeds with no control plane
   configured.
3. **Tenant migration runner.** Ensure `run_alembic_migrations(tenant_id)`
   applies the tenant tree to a new schema. Resolve the two-tree alembic heads
   trap (default tree vs `alembic_tenants/`); near-greenfield lets us realign
   migration state cleanly.
4. **Tenant-aware auth (basic auth).** Login resolves tenant via
   `get_tenant_id_for_email`; a new email with no mapping is rejected
   (invite-only). Disable self-serve tenant creation in `UserManager.create()`.
5. **Multi-tenant Vespa indices** via the existing `setup_onyx` /
   `register_multitenant_vespa_indices` path.
6. **Bootstrap.** Create the HQ tenant and seed operator account(s); set
   `SUPER_USERS`.

**Risks to resolve during planning** (verify against code, don't assume):

- Exact guard point(s) for control-plane calls in `provision_tenant`.
- Current alembic head state across both trees on prod; safe realignment.
- Whether basic-auth login path already reads `UserTenantMapping`, or needs work.
- Vespa reindex cost / whether existing single-tenant index must be rebuilt.
- Fate of current `public`-schema data (reset vs. fold into HQ tenant).

## Phase 2 — Operator dashboard + invite→provision — SEPARATE SPEC LATER

Outline only; gets its own brainstorm/spec once Phase 1 lands.

**Backend (operator-gated):**

- `current_operator` dependency: authed user whose email ∈ `SUPER_USERS`
  (adapt EE `current_cloud_superuser` to session auth, not just API key).
- `GET /operator/companies` — list from `company` registry.
- `POST /operator/companies/invite` — `{company_name, admin_email}`; reject if
  email already mapped; insert `company` row (`PROVISIONING`); enqueue Celery
  provision; return row.
- Celery provision task: `provision_tenant` → success: map `admin_email`,
  status `ACTIVE`, `send_user_email_invite`; failure:
  `rollback_tenant_provisioning` + status `FAILED`.
- Optional: resend-invite, status polling endpoint, suspend company.

**Frontend:**

- New `/operator` surface (distinct from `/admin`, which stays per-company).
- Reuse `SettingsLayouts`, `AdminListHeader`, `Modal`, Formik, SWR +
  `errorHandlingFetcher`.
- Company table (name / admin email / status badge / created) + "Invite
  company" modal (company name + admin email). Poll status until `ACTIVE`.
- Honor `web/src/app/css/skilllayer-theme.css`; pass
  `npm run brand:leakage:check`.

**Repo-rule conformance (both phases):** raise `OnyxError` (+ add codes to the
`error_codes` enum), validate bodies with Pydantic, all ORM via `backend/onyx/db/`
helpers, gate routes with the operator dependency, never log raw credentials.

## Out of scope (YAGNI for now)

- Billing / seats / plans per company.
- Managed `platform_admins` table + operator self-service (defer; env allowlist
  first).
- Open self-serve signup.
- Per-company custom domains / SSO.
- Pre-provisioned tenant pool (the cloud `AvailableTenant` warm pool) — provision
  on demand; revisit if invite latency is a problem.
- A standalone operator deployment.

## Build order

1. **Phase 1** (this spec) → its own implementation plan → ship + verify on a
   staging/near-greenfield env before touching prod data.
2. **Phase 2** → its own brainstorm → spec → plan.
