# SES: production access request + `skilllayer.tech` domain verification

**Date:** 2026-06-21
**Why:** Operator company-admin invite emails fail in SES **sandbox** (`554 … Email
address is not verified`). Region: **us-east-1**. Sending domain `mail.skilllayer.tech`
is already verified; recipient addresses are not.

Two deliverables:

1. **Production access** — the real fix: every invited address sends automatically, no
   per-recipient step. Submit in the AWS console (you; I have no AWS API/console creds).
2. **`skilllayer.tech` domain verification** — sandbox interim that auto-covers all
   `@skilllayer.tech` recipients (does NOT cover external company admins).

---

## 1. SES production-access request (ready-to-paste)

AWS console → **Amazon SES** (us-east-1) → **Account dashboard** → **Request production
access**. Fill the form with:

- **Mail type:** Transactional
- **Website URL:** `https://app.skilllayer.tech`
- **Use case description:**

> skiLLLayer is a B2B SaaS. Our operator (super admin) invites a customer-company
> administrator from inside the product; that action provisions the company's tenant and
> sends exactly one transactional invitation email to the address the operator entered.
> All recipients are explicit business contacts of an authenticated operator — there is no
> bulk, marketing, or purchased-list mail. Volume is low (onboarding-driven, on the order
> of tens of emails per month). Each message contains a single sign-up/accept link to
> `app.skilllayer.tech` and our organization identity. Sending domain
> `mail.skilllayer.tech` is verified with DKIM. We handle bounces and complaints by
> monitoring SES bounce/complaint notifications (SNS) and suppressing repeat-failing
> addresses; recipients who do not wish to join simply do not act on the invite. We are
> currently blocked by the sandbox verified-recipient restriction because invitees are on
> their own corporate domains.

- **Additional contacts:** the ops/abuse email you want AWS to reach (e.g.
  `nirmit@skilllayer.tech`).
- **Acknowledge** the AUP / no-unsolicited-mail checkbox.
- **Expected sending volume:** low (e.g. ≤ 50/day). Be honest — under-stating is fine, AWS
  raises quotas on request later.

**After approval (~24h):** nothing else to do. Every invited address sends. The code change
(`Company.invite_email_status`) then shows `sent` instead of `failed`.

**Recommended follow-up (not required for approval):** wire SES **bounce + complaint SNS
notifications** to a small handler so hard-bounced/complained addresses are suppressed —
keeps the account reputation healthy once volume grows. Track separately.

---

## 2. `skilllayer.tech` domain verification (sandbox interim)

Verifying the **domain** as an SES identity makes **every** `@skilllayer.tech` address a
valid sandbox recipient — no per-address clicks. (Only helps internal `@skilllayer.tech`
invitees; external company admins still need production access from Section 1.)

### Steps (AWS console, us-east-1)

1. **SES → Identities → Create identity → Domain.** Enter `skilllayer.tech` (the root
   domain — `mail.skilllayer.tech` is a _separate_ already-verified identity; this is a new
   one for the root).
2. **Enable Easy DKIM** (RSA 2048). Leave "Use a custom MAIL FROM domain" off (the sending
   identity already uses `mail.skilllayer.tech`).
3. SES generates **3 DKIM CNAME records**. They look like:

   | Type  | Name (host)                           | Value                         |
   | ----- | ------------------------------------- | ----------------------------- |
   | CNAME | `<token1>._domainkey.skilllayer.tech` | `<token1>.dkim.amazonses.com` |
   | CNAME | `<token2>._domainkey.skilllayer.tech` | `<token2>.dkim.amazonses.com` |
   | CNAME | `<token3>._domainkey.skilllayer.tech` | `<token3>.dkim.amazonses.com` |

   The `<tokenN>` values are issued by SES at creation time (I cannot pre-generate them —
   they are account/domain-specific). Copy the three rows SES shows you.

4. **Add the 3 CNAMEs at the DNS host for `skilllayer.tech`** (your registrar / DNS
   provider — wherever the existing `mail.skilllayer.tech` and app records live). Do **not**
   proxy them (if Cloudflare, set DNS-only / grey-cloud). Keep them forever — removing them
   un-verifies the domain.
5. Wait for SES to flip the identity to **Verified** (minutes to a few hours after DNS
   propagates). SES auto-detects.
6. Done — sandbox sends to any `@skilllayer.tech` address now succeed. Test:
   resend the invite to `cristian@skilllayer.tech` (operator dashboard → Resend, once the
   code change is deployed) and confirm `invite_email_status = sent`.

### Notes / gotchas

- Verifying `skilllayer.tech` does **not** auto-verify subdomains and is **independent** of
  the existing `mail.skilllayer.tech` identity — both coexist.
- This is purely a **recipient** unblock for the sandbox. It is unnecessary once production
  access (Section 1) is granted, but harmless to keep (good for DMARC alignment anyway).
- It does **nothing** for external invitee domains — Section 1 is still required for the
  real product flow.

---

## Reminder: second, unrelated blocker

Even with email delivering, prod `AUTH_ALLOWED_EMAILS` does not list
`cristian@skilllayer.tech` → `verify_email_domain` (`backend/onyx/auth/users.py:336`)
rejects it at sign-up with `EMAIL_NOT_ON_ALLOWLIST`. Add the address (or remove the
allow-list) as a separate config decision: `heroku config:set -a skilllayer-onyx-api
AUTH_ALLOWED_EMAILS="…,cristian@skilllayer.tech"`.
