# Resend-only email backend

**Date:** 2026-06-26
**Status:** Approved

## Goal

Replace email sending with [Resend](https://resend.com). Remove the SendGrid
and SMTP backends entirely — Resend becomes the only transport.

## Background

All email flows through one choke point, `send_email()` in
`backend/onyx/auth/email_utils.py`, which today dispatches to SendGrid (if
`SENDGRID_API_KEY` set) else SMTP. Callers:

- `send_user_email_invite`, `send_forgot_password_email`,
  `send_user_verification_email`, `send_subscription_cancellation_email`
  (same file)
- `ee/onyx/utils/license_notifications._send_email_for_stage`
- `ee/onyx/server/tenants/operator_api` (via the invite helper)
- `onyx/server/auth/request_access.py`

Every email embeds a logo as an inline PNG: callers pass
`inline_png=("logo.png", bytes)` and the HTML template references
`cid:logo.png`. Prod email pain has historically been on the SMTP/SES path.

`SMTP_*`, `SENDGRID_API_KEY`, and the `sendgrid` package are referenced
**only** in `email_utils.py` (verified repo-wide). `EMAIL_FROM` is also
imported by `request_access.py`, so it stays.

## Decision: REST, not the SDK

Send via `requests` (already a dependency) — a single authenticated POST.
No new dependency, no `resend` SDK, no extra lockfile surface. The codebase
used the `sendgrid` SDK, but that is being deleted.

Resend confirmed to support inline CID images via the attachment
`content_id` field — so the existing `cid:logo.png` HTML needs **no change**.

## Changes

### 1. `backend/onyx/auth/email_utils.py`

- Delete `send_email_with_sendgrid()` and `send_email_with_smtplib()`.
- Delete imports: `sendgrid` (+ helpers), `smtplib`, the `email.mime.*` /
  `email.utils` MIME imports, and the `SMTP_*` / `SENDGRID_API_KEY` config
  imports. Keep `base64` (needed to encode the attachment).
- Add `send_email_with_resend(user_email, subject, html_body, text_body,
mail_from=EMAIL_FROM, inline_png=None)`:
  - `POST https://api.resend.com/emails`
  - Header `Authorization: Bearer {RESEND_API_KEY}`
  - JSON body: `{"from": mail_from or "noreply@onyx.app", "to": [user_email],
"subject": subject, "html": html_body, "text": text_body}`
  - If `inline_png` is set, add
    `"attachments": [{"filename": name, "content": base64(data),
"content_type": "image/png", "content_id": name}]`
  - `resp.raise_for_status()`; on error, log the response body before raising.
    (Surfaces failures instead of burying them — matches what the SendGrid
    SDK effectively did, which raised on non-2xx.)
- `send_email()` keeps its `if not EMAIL_CONFIGURED: raise ValueError(...)`
  guard, then calls `send_email_with_resend(...)`.
- HTML templates (`HTML_EMAIL_TEMPLATE`, `build_html_email`) untouched.

### 2. `backend/onyx/configs/app_configs.py`

- Add `RESEND_API_KEY = os.environ.get("RESEND_API_KEY") or ""`.
- Delete `SMTP_SERVER`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`,
  `SENDGRID_API_KEY`.
- `EMAIL_FROM = os.environ.get("EMAIL_FROM") or ""` (was `or SMTP_USER`).
- `EMAIL_CONFIGURED = bool(RESEND_API_KEY)`.

### 3. `pyproject.toml`

- Remove `sendgrid==6.12.5`.
- Regenerate `uv.lock` and the `backend/requirements/*.txt` exports
  (pre-commit `uv-lock` / `uv-export` hooks do this).
- No new dependency added.

### 4. `backend/tests/unit/onyx/auth/test_email.py`

- Add one unit test that monkeypatches `requests.post` (returns a fake 200)
  and calls `send_email(...)` with an `inline_png`, asserting:
  - URL is `https://api.resend.com/emails`
  - `Authorization` header is `Bearer <key>`
  - JSON body has `from`, `to=[addr]`, `subject`, `html`, `text`
  - `attachments[0]` has `content_id == "logo.png"`, `content_type ==
"image/png"`, and `content` decodes from base64 back to the input bytes
- Leave the existing `@pytest.mark.skip` real-send test as-is.

## Env vars (deployment)

- `RESEND_API_KEY` — required wherever email is sent. Unset →
  `EMAIL_CONFIGURED=False` → `send_email()` raises `"Email is not
configured."` (unchanged guard).
- `EMAIL_FROM` — must be a Resend-verified domain sender.

## Out of scope

- No change to HTML/text email content or the logo asset.
- No retry/queue layer for failed sends (callers that already wrap in
  try/except keep doing so).

## Verification

- `uv run pytest backend/tests/unit/onyx/auth/test_email.py -xv`
- `uv run ruff check --fix && uv run ruff format`
- `uv run ty check` on touched files
- Live smoke test with a real `RESEND_API_KEY` (user provides via env).
