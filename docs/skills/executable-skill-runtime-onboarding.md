# Executable Skill Runtime — Customer Onboarding Precondition

**Status:** Required precondition before running any executable skill  
**Spec reference:** HR-RUNTIME (executable-skill-scripts design, §7 hard-requirement table)  
**Applies to:** Any customer runtime that executes a merged skill script from a skiLLLayer-generated PR

---

## Overview

skiLLLayer **authors, reviews, and ships** executable skill scripts inside the GitHub PR it produces. skiLLLayer **never executes** these scripts and **never holds customer credentials**. The script runs in the customer's own environment, post-merge, with the customer's own credentials.

Before running any executable skill script, your runtime **must** satisfy the three preconditions described below. These are not advisory hardening guidance — they are the runtime controls that make the feature safe to operate. Static analysis of dynamic values is undecidable; the customer egress sandbox is the real runtime boundary.

The capability manifest (`scripts/manifest.json`) and its integrity sidecar (`scripts/manifest.sha256`) are the authoritative source of the declarations your runtime must enforce. Read them before each invocation.

---

## Precondition 1 — Egress Allowlist

Your runtime must place the script process behind an egress proxy that:

- **Resolves and connects only to hosts declared in `allowed_hosts`** (from `scripts/manifest.json`). DNS resolution must be pinned to those hostnames; connections to any host not in `allowed_hosts` must be blocked before the TCP handshake.
- **Does not follow HTTP redirects to off-allowlist hosts.** Any `3xx` response whose `Location` header resolves outside `allowed_hosts` must be treated as a hard error, not silently followed. Redirect-chaining to an off-allowlist host is an exfiltration vector; blocking it is not optional.

The `allowed_hosts` field is server-derived from the trusted per-action API context card and is verified by the server-side scan before the PR is opened. It is not self-attested by the generated script.

---

## Precondition 2 — Credential-Scrubbed Process Environment

Your runtime must inject **only** the environment variables declared in `required_env_vars` (from `scripts/manifest.json`) into the script's process environment. No other variables from the host environment must be present.

Specifically:

- Strip the entire host environment before launching the script process.
- Re-inject only the names listed in `required_env_vars`, bound to the values your secrets manager holds for those names.
- skiLLLayer ships **names only** — `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, and so on as declared in the manifest. The literal values are yours; they never appear in the repository.

This prevents the script from reading ambient host credentials (cloud metadata tokens, other service keys, CI secrets) that may be present in the parent environment but are not required for the declared action.

---

## Precondition 3 — Least-Privilege Token

The credential values you supply for `required_env_vars` must be scoped to the minimum permissions required to perform the declared action.

Where the service supports OAuth or fine-grained API tokens, scope the token to `required_scopes` (from `scripts/manifest.json`). For key-based APIs (such as Razorpay) that do not use OAuth scope strings, issue a key with the narrowest permission tier the service offers.

Never supply a broad admin or owner credential. If your secrets manager holds a single high-privilege key, create a restricted sub-key or role for skill script execution before onboarding.

---

## Manifest and Integrity Sidecar

The two files shipped in `scripts/` are your runtime's source of truth:

| File                      | Purpose                                                                                                                                                                                                                      |
| ------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `scripts/manifest.json`   | Declares `allowed_hosts`, `required_env_vars`, `required_scopes`, `entrypoint`, `reversible`, and `action`. Your egress proxy and process-env scrubber must read this file at launch time, not from memory or a cached copy. |
| `scripts/manifest.sha256` | SHA-256 digest of `manifest.json`. Verify this before reading manifest fields; a mismatch means the manifest was modified after the server wrote it.                                                                         |

**Advisory note on CI corroboration:** The CI workflow skiLLLayer adds to the PR (`skilllayer-trust-packet-validate.yml`) recomputes the manifest hash and runs ASCII/size checks as a corroborating signal for reviewers. This is advisory — it runs in the customer's repository CI and can be bypassed. The customer egress sandbox (Precondition 1) is the authoritative runtime control, not the CI check.

---

## Codegen Gate

Phase B of the executable-skill feature ships codegen dormant behind the server-side flag `TRUST_PACKET_ACTION_CODEGEN_ENABLED` (default `False`). No action script is LLM-generated until that flag is explicitly enabled per deployment. Phase A scripts (inert placeholder) are not affected by the flag.

---

## Summary Checklist

Before your runtime executes a merged skill script:

- [ ] Egress proxy configured; DNS-pinned to `manifest.allowed_hosts`; redirect-blocking enabled.
- [ ] Process environment scrubbed; only `manifest.required_env_vars` names injected with your values.
- [ ] Credentials scoped to `manifest.required_scopes` (or narrowest available tier for key-based APIs).
- [ ] `scripts/manifest.sha256` verified against `scripts/manifest.json` before reading manifest fields.

This checklist satisfies spec requirement **HR-RUNTIME** as a documented customer onboarding precondition.
