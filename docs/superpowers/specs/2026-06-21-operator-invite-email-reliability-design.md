# Reliable + visible operator company-admin invites

**Date:** 2026-06-21
**Status:** Approved (design)
**Area:** `backend/ee/onyx/server/tenants` (operator API), `backend/onyx/db`, `web/src/app/operator/companies`

## Problem

When the super admin (`nirmit@skilllayer.tech`, the EE `current_operator`) invites a
company admin via the operator dashboard, two things must happen for that admin to use
`app.skilllayer.tech`:

1. The admin **receives an invite email**.
2. A **tenant + Postgres schema is provisioned** for them (schema, migrations, default
   API keys, default setup).

Today (2) works but (1) silently fails. `_provision_and_activate` in
`backend/ee/onyx/server/tenants/operator_api.py` provisions the tenant, then calls
`send_user_email_invite` inside a bare `try/except Exception` that only logs. The company
row is flipped to `ACTIVE` regardless of whether the email went out. `Company` has no
email-delivery field, so the operator has no signal that the email failed.

### Confirmed root cause (debugging session, 2026-06-21)

- `cristian@skilllayer.tech` → company `tenant_2b52773a-1b30-49f3-be74-471049c639e9`,
  status `ACTIVE`, schema present in `information_schema.schemata`, `user_tenant_mapping`
  `active=True`. **Provisioning succeeded.**
- The invite email never arrived. Direct reproduction of the exact
  `send_email_with_smtplib` path from a prod dyno returned:
  ```
  554 Message rejected: Email address is not verified.
  The following identities failed the check in region US-EAST-1: cristian@skilllayer.tech
  ```
- That is **AWS SES sandbox mode**: SES only delivers to verified identities. The
  sender domain `mail.skilllayer.tech` is verified (MAIL FROM → `250 Ok`); the recipient
  is not. Other recipients (e.g. `cristian.sfetcu10@gmail.com`) were verified, so their
  invites worked.
- The operator path swallowed this at create time (company still `ACTIVE`); a later
  `resend-invite` surfaced it only as a generic `500 "Failed to send the invite email."`
  with the SES reason discarded.

**Split of responsibility:** No code change makes the email physically arrive while SES
is in sandbox — that is an AWS production-access step (Section 6, operational hand-off).
Code's job is to make the flow **honest, visible, and retryable**: track delivery,
surface the real reason, and let the operator resend.

## Goal

The operator invite flow records and surfaces invite-email delivery as a first-class,
persisted, retryable status, so a "schema provisioned but email not delivered" outcome is
clearly flagged in the dashboard rather than masquerading as full success.

## Decision (from brainstorming)

When provisioning succeeds but the email fails: **keep the tenant provisioned (`ACTIVE`),
persist a distinct email-delivery status on the company, and surface it in the dashboard
with the real failure reason and a Resend affordance.** (Chosen over "surface at
invite-time only" and "mark whole company FAILED".)

## Design

### 1. Data model

New enum in `backend/onyx/db/enums.py`:

```python
class InviteEmailStatus(str, PyEnum):
    PENDING = "pending"            # not yet attempted (e.g. existing rows, mid-provision)
    SENT = "sent"                  # send_user_email_invite returned cleanly
    FAILED = "failed"              # send raised (SES rejection, SMTP error, etc.)
    NOT_CONFIGURED = "not_configured"  # EMAIL_CONFIGURED is False; no attempt made
```

Distinct from the existing `EmailInviteStatus` in
`backend/onyx/server/manage/models.py` (which also has `DISABLED` for the
`ENABLE_EMAIL_INVITES` gate). The operator path always intends to invite, so it does not
need `DISABLED`; and a DB-backed enum belongs in `db/enums.py`, not a server model module.

Two new columns on `Company` (`backend/onyx/db/models.py`):

```python
invite_email_status: Mapped[InviteEmailStatus] = mapped_column(
    Enum(InviteEmailStatus, native_enum=False),
    nullable=False,
    default=InviteEmailStatus.PENDING,
    server_default=InviteEmailStatus.PENDING.value,
)
invite_email_error: Mapped[str | None] = mapped_column(String, nullable=True)
```

`invite_email_error` stores a short human-readable reason on failure (e.g. the SES
`554 … not verified` message) so the operator sees _why_, not just _that_, it failed.

### 2. Migration (`alembic_tenants` tree)

The `company` table was created by
`backend/alembic_tenants/versions/0648aafd8360_create_company_table.py`, so the new
columns are added in the **`alembic_tenants`** tree (the shared/public-schema tree), not
the default tree.

- New revision; `down_revision` = current head of `alembic_tenants`.
- `op.add_column("company", ...)` for both columns, `schema="public"`.
- Existing rows fall to `pending` via `server_default` — operator resends to obtain real
  status. (No data backfill beyond the default.)

### 3. Backend — `operator_api.py`

A small helper centralizes the send + classify so invite and resend share it:

```python
def _send_invite_and_classify(admin_email, operator) -> tuple[InviteEmailStatus, str | None]:
    if not EMAIL_CONFIGURED:
        return InviteEmailStatus.NOT_CONFIGURED, None
    try:
        send_user_email_invite(admin_email, operator, AUTH_TYPE)
        return InviteEmailStatus.SENT, None
    except ValueError:
        return InviteEmailStatus.NOT_CONFIGURED, None
    except Exception as e:
        logger.exception("Invite email send failed for %s", admin_email)
        return InviteEmailStatus.FAILED, _short_reason(e)
```

`_short_reason(e)` extracts a concise string — for `smtplib.SMTPException`, prefer
`smtp_error`/`smtp_code` (the SES reason); otherwise `str(e)` truncated to a sane length.

- **`_provision_and_activate`**: after provisioning succeeds, call the helper, then set
  `status=ACTIVE`, `invite_email_status`, `invite_email_error` in the same update.
  Tenant stays `ACTIVE` even on email failure. The bare swallow is removed.
- **`resend_invite`**: call the helper, persist the new status/error, and **return `200`
  with the updated `CompanyResponse`** (including status + error) instead of raising
  `500`. The dashboard badge updates and shows the reason. (Behavior change — previously
  raised `500`.) Still requires `status == ACTIVE` (tenant must exist to resend to).
- **`CompanyResponse`**: add `invite_email_status: InviteEmailStatus` and
  `invite_email_error: str | None`; populate in `from_model`.

### 4. Frontend — `web/src/app/operator/companies`

- `lib.ts`: extend the `Company` type with `invite_email_status` and
  `invite_email_error`.
- `page.tsx`: render a per-company email badge:
  - `SENT` → green "Invite sent"
  - `PENDING` → grey "Invite pending"
  - `NOT_CONFIGURED` → amber "Email not configured"
  - `FAILED` → red "Invite failed", tooltip/expander showing `invite_email_error`
    Keep the Resend button prominent for any non-`SENT` status; on resend, refresh the row
    from the returned `CompanyResponse`.
- Run `cd web && npm run brand:leakage:check` if any protected chrome is touched
  (operator surface may be in scope per the leakage guard).

### 5. Testing

Scoped unit tests under `backend/tests/unit/ee/onyx/server/tenants/` (alongside the
existing PR #225 operator tests):

- `send_user_email_invite` mocked to succeed → `invite_email_status == SENT`, tenant
  `ACTIVE`.
- mocked to raise `SMTPDataError(554, ...)` → `FAILED`, `invite_email_error` contains the
  reason, tenant still `ACTIVE` (not rolled back).
- `EMAIL_CONFIGURED` False → `NOT_CONFIGURED`, no send attempted.
- `resend_invite` on a `FAILED`-email company → returns `200`, status reflects the new
  send outcome.
- Migration smoke: column present, default `pending`.

Run: `uv run pytest backend/tests/unit/ee/onyx/server/tenants -xv` plus
`uv run ty check` and ruff on touched files; `web` type/lint for the FE change.

### 6. Operational prerequisite (hand-off, NOT part of this code change)

The email will not physically deliver to arbitrary company-admin addresses until the SES
account leaves sandbox. Required AWS step (owner: account admin, not codeable here):

1. **Request SES production access** for the SES account in **us-east-1** (SES console →
   Account dashboard → "Request production access"). Removes the verified-recipient
   restriction; mail then delivers to any address.
2. **Interim stopgap** (before production access): verify each recipient identity in SES
   (recipient clicks the AWS verification link). Works but does not scale.

Until (1) is done, `invite_email_status` will correctly read `FAILED` with
`invite_email_error = "… Email address is not verified"`. The code change makes this
visible and retryable; the AWS step makes delivery succeed.

Note (separate, observed during debugging — out of scope here): prod
`AUTH_ALLOWED_EMAILS` does not include `cristian@skilllayer.tech`, so registration would
be rejected with `EMAIL_NOT_ON_ALLOWLIST` even after the email is delivered. That is an
allow-list config decision, tracked separately from this flow change.

## Out of scope (YAGNI)

- Email retry queue / background re-send.
- Switching the transport to SendGrid.
- Editing `AUTH_ALLOWED_EMAILS`.
- Fixing SES sandbox via code (it is an AWS account setting).
- Changing what `provision_tenant` / `setup_tenant` provision (already correct).

## Files touched

- `backend/onyx/db/enums.py` — new `InviteEmailStatus`.
- `backend/onyx/db/models.py` — two new `Company` columns.
- `backend/alembic_tenants/versions/<new>_add_company_invite_email_status.py` — migration.
- `backend/ee/onyx/server/tenants/operator_api.py` — helper, `_provision_and_activate`,
  `resend_invite`, `CompanyResponse`.
- `web/src/app/operator/companies/lib.ts` — type.
- `web/src/app/operator/companies/page.tsx` — badge + resend refresh.
- `backend/tests/unit/ee/onyx/server/tenants/` — tests.
