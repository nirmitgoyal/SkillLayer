# Phase 19 — G1 + G2 Sign-off

Gate record for D-15 (customer scope sign-off) and D-16 (engineering
first-proof). Both must clear before any T2 token-minting code starts.

## G1 — Customer security sign-off (D-15)

- **Target repo:** customer-org / (any repo in org — customer reserves
  exact repo selection until install time; admin will choose at click-Install)
- **Who can install:** GitHub admin of the chosen repo (customer policy:
  name + handle withheld; role-level approval recorded instead)
- **Scope reviewed:** `contents:write`, `pull_requests:write`, `metadata:read`
- **Security-team verdict:** approved
- **Conditions:** none stated by customer
- **Date signed:** 2026-06-12
- **Signer:** GitHub admin of target repo (name withheld per customer policy)
- **Evidence:** out-of-band — see Nirmit's records (email/Slack thread,
  date 2026-06-12)

### Open follow-ups (non-blocking for T2)

- Exact `owner/name` to be captured at install time and persisted to the
  `github_install` row (server-asserted trust target — D-04).
- Installer handle to be recorded post-install from the GitHub installation
  payload (`account.login`) for audit.

## G2 — Engineering first-proof (D-16)

**STATUS: PASS — T2 mint mechanics proven; two non-blocking caveats below.**

- **Dev App ID:** 3124955 (slug `skill-layer-tech`, owner `nirmitgoyal`)
- **Throwaway repo:** `nirmitgoyal/g2-spike-phase19-202606140554` (private;
  scheduled for deletion post-record)
- **Draft PR URL:** https://github.com/nirmitgoyal/g2-spike-phase19-202606140554/pull/1
- **PR author (proves install-token authored, not user):** `app/skill-layer-tech`
  (bot account)
- **Installation token TTL observed:** 60 min (minted 2026-06-14T05:55:10Z,
  expires 2026-06-14T06:55:10Z — matches GitHub spec)
- **Clock-skew handling:** `iat = now - 60` worked first try; no
  RESEARCH Pitfall 4 clock-skew error encountered.
- **Ran by:** Nirmit Goyal
- **Date:** 2026-06-14

### Scope surprises (P1 follow-ups — must resolve before T2 production code)

1. **App scope wider than D-15 spec.** Current App permissions:
   `actions:write, contents:write, copilot_messages:read, issues:read,
metadata:read, pull_requests:write`. Plan spec: `contents:write,
pull_requests:write, metadata:read` only. Extras (`actions:write`,
   `copilot_messages:read`, `issues:read`) violate scope-minimization
   (D-05 will assert exact minimal set). **Trim before any customer install
   and before `test_installation_scope_minimization` runs green.**

2. **Spike install used `repository_selection: all`.** The nirmitgoyal
   installation (id 117345703, the one used for this proof) has
   `repository_selection: all`. Production install model is `selected`
   (single repo per customer, per D-15 + D-04 trust target). The proof
   still validates the mint → install-token → draft-PR dance because the
   token derives access from the install row, not from how many repos
   are selected. **Reconfigure dev install (or use a fresh `selected`
   install) before code that mimics the production install path.**

### Hard rule

Do NOT paste any `.pem` body, raw GitHub installation token, or App JWT
into this file. Only the draft PR URL + descriptive outcome. The acceptance
grep enforces this — see `19-01-PLAN.md` task 1 acceptance criteria.
