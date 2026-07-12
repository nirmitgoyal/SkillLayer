---
status: done
title: Phase 19-07 — Heroku runbook + TP_GITHUB_APP_KEY_INVALID + fix retired-var fix-text + .env.example
phase: 19-enterprise-github-app-for-per-repo-skill-authoring
---

## Objective

Land the ops + dev runbook for the Enterprise GitHub App and close the
error-catalog gaps that would misdirect an on-call operator. Two
coordinated artifacts:

1. `deployment/heroku/github-app-runbook.md` — one-time App registration
   (Cloud App; permissions `contents:write`, `pull_requests:write`,
   `metadata:read`; callback URL → the Onyx
   `/trust-packet/github/callback` route); private-key handling (generate
   the `.pem`, newline-escape `\n` for env-var packing — never base64
   unless documented); the dual-process gotcha (`heroku config:set
GITHUB_APP_ID=... GITHUB_APP_PRIVATE_KEY=... -a <frontend>` AND
   `-a <worker>`; the web shows "Connected" but no PRs if the worker
   lacks the key — RESEARCH Pitfall 6); the frontend/backend(worker) app
   mapping from the `heroku-prod-topology` memo; local dev with the
   same vars in the project-root `.env` / `.vscode/.env` (worktrees fall
   back to the main checkout per the `worktree-vscode-env` memo); a
   local App-loopback section for callback testing; a note that the
   install-storage migration lives in the DEFAULT alembic tree (Pitfall
   5 / incident #197); a rollback note that the legacy PAT env var stays
   wired during transition.
2. `backend/onyx/skills/trust_packet/errors.py` — correct the
   `TP_GITHUB_PUBLISH_NOT_CONFIGURED` cause/fix copy so it names the
   LIVE env vars `GITHUB_APP_ID` and `GITHUB_APP_PRIVATE_KEY` "on the
   worker, not just web" (drop every reference to the RETIRED
   `TRUST_PACKET_GITHUB_TOKEN`); add `TP_GITHUB_APP_KEY_INVALID` as a
   new `TrustPacketErrorSpec` (problem: cannot parse the `.pem`; cause
   names the env var; fix: re-set with `\n`-escaped newlines and the
   runbook reference; `retryable=False`; `owner=OPERATOR`); the error
   copy logs the env-var NAME only — NEVER the key value (no
   `-----BEGIN`, no value interpolation). Repoint `DOCS_URL` (or add a
   per-spec `docs_url`) to the new runbook. Add `GITHUB_APP_ID` and
   `GITHUB_APP_PRIVATE_KEY` (with short comments) to `.env.example`
   following the existing format; if any deploy artifact enumerates
   secrets (search `deployment/` for an existing secret env-var name),
   add them there too.

## Inputs

- Plan: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-07-PLAN.md`
  (two `<task>` blocks, both `type="auto"`; follow each `<read_first>` /
  `<action>` / `<acceptance_criteria>` verbatim).
- Phase context: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-CONTEXT.md`
  (D-12 runbook + corrected fix-text + DOCS_URL repoint + secrets in
  deploy artifacts).
- Patterns: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-PATTERNS.md`
  (errors.py section — exact updated cause/fix copy + the
  `TP_GITHUB_APP_KEY_INVALID` spec).
- Research: `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-RESEARCH.md`
  (Pitfall 5 wrong-tree migration, Pitfall 6 two-process secret gap;
  Environment Availability; Assumptions A3 frontend/worker app mapping;
  errors.py anchors; T11 deliverables).
- Code anchors:
  - `backend/onyx/skills/trust_packet/errors.py` —
    `TP_GITHUB_PUBLISH_NOT_CONFIGURED` (~`:487-500`; current cause/fix
    naming the retired `TRUST_PACKET_GITHUB_TOKEN`); `DOCS_URL` (~`:11`);
    `TrustPacketErrorSpec` dataclass (~`:21-38`); `TrustPacketErrorOwner`
    enum. Plan-05 also touches this file (adds `TP_GITHUB_INSTALL_*`
    codes); this plan depends on 19-05 and runs after it, so the edits
    do not collide.
  - `deployment/heroku/operations-runbook.md` — Markdown heading shape
    to mirror.
  - `.env.example` — existing env-var documentation format.
- Topology memo: `heroku-prod-topology` — frontend (web) / backend
  (worker) Heroku apps; the actual hashed app names; Redis-OOM /
  preboot context (informational).
- Worktree env memo: `worktree-vscode-env` — `.vscode/.env` falls back to
  the main checkout, so a local dev pointer is still actionable from a
  worktree.
- Constraint: never log raw credentials (root `CLAUDE.md` security
  baseline + `backend/CLAUDE.md` Trust-Packet guardrails). The runbook
  and error copy may name env vars but MUST NOT contain a real key body.

## Done

- `deployment/heroku/github-app-runbook.md` exists (≥40 lines) and
  documents:
  - the three minimal App permissions (`contents:write`,
    `pull_requests:write`, `metadata:read`);
  - the callback URL pointing at the `/trust-packet/github/callback`
    route;
  - `.pem` newline-escaping (`grep -qi "newline"`);
  - dual-process provisioning via `heroku config:set ... -a <frontend>`
    AND `-a <worker>` with the explicit two-process gotcha
    (`grep -qi "worker"` and `grep -q "frontend"` and
    `grep -q "config:set"`);
  - local dev `.env` / `.vscode/.env` setup + a local App-loopback
    testing section;
  - the default-tree migration note (Pitfall 5 / #197) and the rollback
    note that the legacy PAT env var stays during transition.
  - `grep -c "BEGIN RSA PRIVATE KEY"` returns 0 (no real key body in
    the runbook).
- `backend/onyx/skills/trust_packet/errors.py` —
  `TP_GITHUB_PUBLISH_NOT_CONFIGURED` cause/fix names `GITHUB_APP_ID` and
  `GITHUB_APP_PRIVATE_KEY` "on the worker, not just web", references
  `deployment/heroku/github-app-runbook.md`, and contains zero
  references to `TRUST_PACKET_GITHUB_TOKEN` (`grep -c
"TRUST_PACKET_GITHUB_TOKEN"` returns 0). `TP_GITHUB_APP_KEY_INVALID`
  exists as a `TrustPacketErrorSpec` with `retryable=False`,
  `owner=OPERATOR`, the env-var NAME only in cause/fix copy (no PEM
  value), and a `docs_url` pointing at the runbook
  (`grep -q "github-app-runbook"`). The plan-05 install error codes are
  preserved unchanged.
- `.env.example` documents `GITHUB_APP_ID` and `GITHUB_APP_PRIVATE_KEY`
  with short comments (`grep -q "GITHUB_APP_ID" .env.example && grep -q
"GITHUB_APP_PRIVATE_KEY" .env.example`). If deploy manifests enumerate
  secrets, the same two vars are added there.
- `uv run pytest backend/tests/unit/onyx/skills/trust_packet/ -x -k "error" --tb=short`
  exits 0; `uv run ty check backend/onyx/skills/trust_packet/errors.py`
  exits 0.
- A summary at
  `.planning/phases/19-enterprise-github-app-for-per-repo-skill-authoring/19-07-SUMMARY.md`
  records what landed.
