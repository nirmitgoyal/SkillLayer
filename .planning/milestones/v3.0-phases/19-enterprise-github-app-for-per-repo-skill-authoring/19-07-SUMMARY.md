---
phase: 19-enterprise-github-app-for-per-repo-skill-authoring
plan: 07
status: done
---

# Phase 19-07 — Heroku runbook + TP_GITHUB_APP_KEY_INVALID + retired-var fix

Lands the ops + dev runbook for the Enterprise GitHub App and closes the
error-catalog gaps that would misdirect an on-call operator. Closes D-12.

## What landed

### `deployment/heroku/github-app-runbook.md` (NEW, 213 lines)

One-time GitHub App registration packet:

- Cloud App with **minimum repository permissions**: `contents:write`,
  `pull_requests:write`, `metadata:read`. No account/org permissions.
- **Callback URL** → `https://<onyx-frontend-host>/trust-packet/github/callback`
  (the `skilllayer-app` frontend in prod).
- **`.pem` newline-escaping** convention: pack the PEM body onto one
  line with `\n` (an `awk` one-liner is provided); never base64-wrap
  unless documented.
- **Dual-process provisioning gotcha** explicit and named: secrets
  must be `heroku config:set` on BOTH the frontend (`skilllayer-app`)
  AND the worker (`skilllayer-onyx-api`). Setting on the frontend only
  makes the Connect UI show "Connected" while every publish raises
  `TP_GITHUB_PUBLISH_NOT_CONFIGURED` — the #1 silent failure mode for
  this phase (RESEARCH Pitfall 6).
- **Local dev**: same vars in the project-root `.env` /
  `.vscode/.env` (worktrees fall back to the main checkout via the
  launch.json symlink).
- **Local App-loopback testing** section: register a second dev App,
  point its callback at `http://localhost:3000/trust-packet/github/callback`,
  run the web + worker, confirm the row lands in `github_installs`,
  end-to-end through to a draft PR.
- **Default-tree migration note** (Pitfall 5 / incident #197): the
  `github_installs` table lives in the **DEFAULT** Alembic tree
  (`backend/alembic/versions/`), not the tenant tree.
- **Rollback note**: the legacy PAT env vars
  (`TRUST_PACKET_GITHUB_TOKEN` / `GITHUB_TOKEN` / `GH_TOKEN`) stay
  wired during the transition; rollback is a single
  `heroku config:unset` of the two new App vars on both apps.
- **Common-failure table** mapping symptoms to fixes — Connect-shows-
  Connected-but-no-PR, key-invalid, 401 on App-JWT, install-callback
  CSRF.
- Contains **zero real key body** (no `-----BEGIN RSA PRIVATE KEY-----`).

### `backend/onyx/skills/trust_packet/errors.py`

- `TP_GITHUB_PUBLISH_NOT_CONFIGURED` updated:
  - `cause`: `"GITHUB_APP_ID or GITHUB_APP_PRIVATE_KEY env var is unset on this worker."`
  - `fix`: instructs setting `GITHUB_APP_ID` and `GITHUB_APP_PRIVATE_KEY`
    on BOTH the web process AND the PRIMARY Celery worker, restart
    both, then references `deployment/heroku/github-app-runbook.md`.
  - `ui_copy` rewritten to name the live env vars on web and worker.
  - `docs_url` repointed to a new `GITHUB_APP_RUNBOOK_URL` constant.
  - **Zero references to the retired `TRUST_PACKET_GITHUB_TOKEN`.**
- `TP_GITHUB_APP_KEY_INVALID` added as a new `TrustPacketErrorSpec`:
  - `problem`: cannot parse the `.pem`.
  - `cause` names `GITHUB_APP_PRIVATE_KEY` (NAME only, never the value).
  - `fix` instructs re-setting with `\n`-escaped newlines and points at
    the runbook.
  - `retryable=False`, `owner=TrustPacketErrorOwner.OPERATOR`,
    `docs_url=GITHUB_APP_RUNBOOK_URL`.
  - `ui_copy` references `GITHUB_APP_PRIVATE_KEY` — never the key body.
- Plan-05 install codes (`TP_GITHUB_INSTALL_WRONG_ORG`,
  `TP_GITHUB_INSTALL_NO_ADMIN_RIGHTS`,
  `TP_GITHUB_INSTALL_NO_REPOS_GRANTED`,
  `TP_GITHUB_INSTALL_OAUTH_STATE_MISMATCH`) **preserved unchanged**.
- Global `DOCS_URL` left intact so the
  `test_error_catalog_defines_required_developer_fields` assertion on
  the developer codes' docs_url prefix continues to hold; the
  two new GitHub-App specs override `docs_url` per-spec.

### `.env.example` (NEW) + `deployment/docker_compose/env.template`

- Repo-root `.env.example` documents `GITHUB_APP_ID` and
  `GITHUB_APP_PRIVATE_KEY` with short comments pointing at the runbook.
- `deployment/docker_compose/env.template` — the tracked
  secret-enumerating deploy artifact — gets the same two vars with the
  same comments, mirroring the existing commented-template format.
- Both files name env vars only (no key body).

## Out of scope (intentional)

- `backend/onyx/skills/trust_packet/authoring_service.py` still has
  hardcoded `TRUST_PACKET_GITHUB_TOKEN` strings in the
  `human_message` / `next_action` for the PUBLISH_NOT_CONFIGURED
  authoring projection (lines 813-820, 928-933). The 19-07 plan and
  acceptance criteria scoped the retired-var purge to `errors.py`;
  matching authoring-service tests (test_authoring.py:1183, 1211)
  continue to assert on those strings. Updating these belongs in
  a follow-up plan that also lifts the test assertions.
- The legacy PAT env-var lookup surface in
  `backend/onyx/skills/trust_packet/github_auth.py` stays untouched
  per the rollback transition rule.

## Verification

```
$ wc -l deployment/heroku/github-app-runbook.md
     213 deployment/heroku/github-app-runbook.md

$ grep -qi "newline" deployment/heroku/github-app-runbook.md && echo OK
OK
$ grep -qi "worker" deployment/heroku/github-app-runbook.md && echo OK
OK
$ grep -q "frontend" deployment/heroku/github-app-runbook.md && echo OK
OK
$ grep -q "config:set" deployment/heroku/github-app-runbook.md && echo OK
OK
$ grep -q "contents:write" deployment/heroku/github-app-runbook.md && \
    grep -q "pull_requests:write" deployment/heroku/github-app-runbook.md && \
    grep -q "metadata:read" deployment/heroku/github-app-runbook.md && echo OK
OK
$ grep -q "/trust-packet/github/callback" deployment/heroku/github-app-runbook.md && echo OK
OK
$ grep -c "BEGIN RSA PRIVATE KEY" deployment/heroku/github-app-runbook.md
0

$ grep -c "TRUST_PACKET_GITHUB_TOKEN" backend/onyx/skills/trust_packet/errors.py
0
$ grep -q "github-app-runbook" backend/onyx/skills/trust_packet/errors.py && echo OK
OK
$ grep -q "TP_GITHUB_APP_KEY_INVALID" backend/onyx/skills/trust_packet/errors.py && echo OK
OK
$ grep -q "GITHUB_APP_PRIVATE_KEY" backend/onyx/skills/trust_packet/errors.py && \
    grep -q "GITHUB_APP_ID" backend/onyx/skills/trust_packet/errors.py && echo OK
OK
$ grep -c "BEGIN RSA PRIVATE KEY" backend/onyx/skills/trust_packet/errors.py
0

$ grep -q "GITHUB_APP_ID" .env.example && grep -q "GITHUB_APP_PRIVATE_KEY" .env.example && echo OK
OK

$ uv run pytest backend/tests/unit/onyx/skills/trust_packet/ -x -k "error" --tb=short
=========== 34 passed, 488 deselected, 1 xfailed, 1 xpassed in 0.72s ===========

$ uv run ty check backend/onyx/skills/trust_packet/errors.py
All checks passed!
```

## Commits

- `feat(trust-packet): live env vars + TP_GITHUB_APP_KEY_INVALID in errors catalog (Phase 19-07)`
- `docs(heroku): add GitHub App ops + dev runbook (Phase 19-07)`
- `chore(env): document GITHUB_APP_ID / GITHUB_APP_PRIVATE_KEY (Phase 19-07)`

## Threat-model coverage

- T-19-22 (two-process secret gap → silent DoS) — mitigated:
  runbook documents dual-process provisioning explicitly with the
  Connect-shows-Connected-but-no-PR gotcha called out as the #1
  silent failure mode.
- T-19-23 (private key in error copy / docs) — mitigated:
  `TP_GITHUB_APP_KEY_INVALID` logs the env-var NAME only;
  runbook and `.env.example` carry no real key body
  (`grep -c "BEGIN RSA PRIVATE KEY"` returns 0 across all three).
- T-19-24 (stale retired-var fix-text → operator misdirection) —
  mitigated: `TP_GITHUB_PUBLISH_NOT_CONFIGURED` cause/fix/ui_copy now
  name the live env vars on web AND worker; zero references to
  `TRUST_PACKET_GITHUB_TOKEN` remain in `errors.py`.
