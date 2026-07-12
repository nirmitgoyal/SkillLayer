# GitHub App — Ops and Dev Runbook (Phase 19)

This runbook is the one-time setup and ongoing-operations packet for the
**Enterprise GitHub App** that the trust-packet authoring path uses to
open per-tenant draft PRs against the customer's repository. Use it for
new-tenant onboarding, prod incident response, and local development.

Do **not** paste the private key body, the App ID, installation IDs,
short-lived installation tokens, or any other secret value into this
file, PRs, Slack, incident notes, shell history, or deploy logs. The
runbook and the error catalog name env vars by NAME only.

## Scope And Owners

| Action                                                            | Primary owner      | Backup owner      | Required evidence                                                  |
| ----------------------------------------------------------------- | ------------------ | ----------------- | ------------------------------------------------------------------ |
| One-time App registration on GitHub                               | Release owner      | Application owner | Screenshot of the App settings page; permissions diff in PR review |
| `.pem` generation and rotation                                    | Application owner  | Release owner     | New `key_id` recorded; old key revoked after cutover               |
| `heroku config:set` of `GITHUB_APP_ID` / `GITHUB_APP_PRIVATE_KEY` | Release owner      | Application owner | `heroku config -a <app>` redacted output for BOTH apps             |
| Per-tenant install + callback verification                        | Application owner  | Release owner     | `github_installs` row created; Connect UI shows "Connected"        |
| Rollback to the legacy PAT path during the transition             | Incident commander | Release owner     | Explicit decision note plus `TRUST_PACKET_GITHUB_TOKEN` left wired |

## 1. One-Time GitHub App Registration

Register a **Cloud GitHub App** in the customer-facing GitHub
organization. The App is **per-deployment**, not per-tenant — one App
serves all tenants on a given Onyx deployment; per-tenant isolation
happens through per-install short-lived tokens.

Minimum-scope **repository permissions** (no other permissions; no
account / org permissions):

- `contents:write` — to push the draft trust-packet branch.
- `pull_requests:write` — to open and update the draft PR.
- `metadata:read` — required for any read of repo metadata
  (default-included).

**Callback / setup URL** points at the Onyx web process:

```
https://<onyx-frontend-host>/api/trust-packet/github/callback
```

For the SkillLayer prod topology (Heroku Common Runtime) that is the
`skilllayer-app` frontend host. For local development see §4 below.

Webhook subscriptions are **not required** for Phase 19 — the publisher
mints installation tokens on demand and polls PR / check state when
needed. Leave webhooks disabled; the App reviewer surface stays a pull
model.

Record on the App settings page:

- `App ID` (numeric, not secret per se but treat as deployment config).
- `Client ID` (only if OAuth user-to-server is later wired; not required
  for Phase 19).
- The fingerprint of the generated private key.

## 2. Private Key (`.pem`) Handling

Generate a new private key from the App settings page. GitHub returns a
PEM file named like `<app-slug>.<date>.private-key.pem` that begins with
a header line and contains base64-encoded body lines.

**Newlines must be REAL line breaks, not `\n` escapes.** The publisher
passes the env-var value **verbatim** to `PyGithub.Auth.AppAuth` — there
is **no unescape step** in the code path (`github_auth.py` reads the env
var and hands it straight to `AppAuth`). If you pack the PEM with literal
`\n` escape sequences, the key body is malformed and every authoring run
raises `TP_GITHUB_APP_KEY_INVALID`. The PEM **must** be stored with its
real (multi-line) newlines intact.

`heroku config:set` preserves real newlines when the value comes from a
shell command-substitution. Pass the raw file through `$(cat ...)` inside
double quotes (run against a local copy, never commit the output, scrub
the shell history after):

```bash
heroku config:set GITHUB_APP_PRIVATE_KEY="$(cat /tmp/<app>.private-key.pem)" -a <app>
```

Never base64-wrap the PEM unless the wrapper format is also documented
here. The current code path expects an unwrapped PEM with its original
multi-line newlines.

## 3. Dual-Process Provisioning (the `web` vs `worker` gotcha)

The SkillLayer prod topology runs the **frontend** (`skilllayer-app`)
and the **backend/worker** (`skilllayer-onyx-api`, which carries the
Celery `primary` / `docfetching` / `docprocessing` / `beat` process
types) as **two separate Heroku apps**. Heroku config vars are scoped
**per-app**. Setting the App ID and private key on one app does NOT
propagate them to the other.

The publisher runs on the **PRIMARY worker** (`skilllayer-onyx-api`,
`primary` queue). The Connect UI and OAuth callback run on the **web**
process. Both halves need the same two env vars.

> **High-priority operator gotcha.** If `GITHUB_APP_ID` /
> `GITHUB_APP_PRIVATE_KEY` are set on the **frontend** but **not** on
> the **worker**, the Connect UI happily shows "Connected" and the
> install callback completes — but every authoring run on the worker
> raises `TP_GITHUB_PUBLISH_NOT_CONFIGURED` and **no PR appears**. This
> is the #1 silent failure mode for this phase (see
> `19-RESEARCH.md` Pitfall 6). Always set on BOTH apps.

Set the secrets on **both** apps and restart both:

```bash
# Frontend (web): renders Connect UI, handles OAuth callback.
heroku config:set \
  GITHUB_APP_ID=<numeric-app-id> \
  GITHUB_APP_PRIVATE_KEY="$(cat /tmp/<app>.private-key.pem)" \
  -a skilllayer-app

# Backend (worker): mints installation tokens + opens the draft PR.
heroku config:set \
  GITHUB_APP_ID=<numeric-app-id> \
  GITHUB_APP_PRIVATE_KEY="$(cat /tmp/<app>.private-key.pem)" \
  -a skilllayer-onyx-api

# Both apps have preboot enabled, but restart explicitly to take effect.
heroku ps:restart -a skilllayer-app
heroku ps:restart -a skilllayer-onyx-api
```

Verify (redacted) on each:

```bash
heroku config:get GITHUB_APP_ID -a skilllayer-app
heroku config:get GITHUB_APP_ID -a skilllayer-onyx-api
# Both must return the same numeric value.
```

Do NOT echo the private key. Do not `heroku config -a ... | tee ...`
the full output.

## 4. Local Development

Add the same two env vars to the
project-root `.env` for docker-compose and to `.vscode/.env` for the
from-source / debugger flow. Worktrees fall back to the main checkout's
`.vscode/.env` via the launch.json symlink (see the `worktree-vscode-env`
memo) so a single edit covers all worktrees.

```bash
# .vscode/.env or project-root .env (python-dotenv preserves real
# newlines inside a double-quoted multi-line value):
GITHUB_APP_ID=<numeric-app-id>
GITHUB_APP_PRIVATE_KEY="<paste full PEM here, preserving all real newlines>"
```

The same dual-process rule applies in docker-compose:
`docker_compose/.env` is read by every container (api_server, web,
celery workers, beat), so a single entry covers both processes there.

### Local App-Loopback Testing

To validate the install + callback path without a public tunnel:

1. Register a **second** GitHub App for development (same minimum
   permissions, separate `.pem`).
2. Set its **callback URL** to `http://localhost:3000/api/trust-packet/github/callback`.
3. Run the web (3000) and api_server (8080) and Celery worker via
   `preview_start` (the from-source path) or `docker compose up`.
4. From a browser logged into a GitHub org admin account, click the
   Connect button in `/admin/skills/github`. GitHub will redirect to
   the localhost callback with a real signed `installation_id`.
5. Verify the row landed in the `github_installs` table
   (`docker exec -it onyx-relational_db-1 psql -U postgres -c "SELECT id,
installation_id, account_login, target_owner, target_repo FROM github_installs;"`).
6. Trigger an authoring run end-to-end and confirm a draft PR opens
   against the test repository.

## 5. Storage Migration Note (Pitfall 5)

The `github_installs` table is created by a migration in the **DEFAULT**
Alembic tree (`backend/alembic/versions/`) — NOT the tenant-scoped
`backend/alembic_tenants/versions/` tree. Single-tenant prod releases
only run the default tree, so a tenant-tree migration would silently
no-op (see the `alembic-two-tree-deploy-trap` memo and the
`candidate_skills` incident #197). There is intentionally **NO
`tenant_id` column** on `github_installs`; tenant isolation comes from
the Postgres **schema search-path** (each tenant has its own schema and
its own copy of the table), not a row-level tenant discriminator.

If `alembic heads` shows two heads, fix the fake-hex revision-id
collision before deploying.

## 6. Rollback / Transition Note

The legacy PAT env vars (`TRUST_PACKET_GITHUB_TOKEN` / `GITHUB_TOKEN` /
`GH_TOKEN`) **stay wired** on both the frontend and the worker during
the App rollout. The publisher still falls back to the PAT if the App
credentials are absent or invalid, so rollback is a one-step
`heroku config:unset GITHUB_APP_ID GITHUB_APP_PRIVATE_KEY` on both apps.

Only remove the PAT after the App path has been confirmed working in
prod for at least one full authoring round-trip per tenant.

## 7. Common Failure Modes And Fixes

| Symptom                                             | Likely cause                                                                               | Fix                                                                                                                                |
| --------------------------------------------------- | ------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------- |
| Connect UI shows "Connected" but no PR appears      | Secrets set on frontend only                                                               | Set BOTH `GITHUB_APP_ID` and `GITHUB_APP_PRIVATE_KEY` on the **worker** app too, restart it                                        |
| Publisher raises `TP_GITHUB_APP_KEY_INVALID`        | `.pem` packed with literal `\n` escapes instead of real newlines, or wrong key body pasted | Re-set with `"$(cat <app>.private-key.pem)"` so real newlines are preserved (the code does NOT unescape `\n`); re-set on both apps |
| Publisher raises `TP_GITHUB_PUBLISH_NOT_CONFIGURED` | Env var unset on the worker                                                                | Set on the worker; restart `primary`                                                                                               |
| 401 on App-JWT exchange                             | Server clock drift or App ID / key mismatch                                                | Verify App ID matches the key fingerprint; check NTP drift                                                                         |
| Install callback fails CSRF                         | Stale link from a previous Connect attempt                                                 | Start Connect again from the Onyx UI so a fresh signed state is issued                                                             |

## 8. Related Files

- `backend/onyx/skills/trust_packet/errors.py` — `TP_GITHUB_PUBLISH_NOT_CONFIGURED`,
  `TP_GITHUB_APP_KEY_INVALID`, and the `TP_GITHUB_INSTALL_*` codes.
- `backend/onyx/skills/trust_packet/github_auth.py` — env-var lookup
  surface (still reads the legacy PAT env names during the transition).
- `deployment/heroku/operations-runbook.md` — broader release / DNS /
  rollback runbook for the SkillLayer Heroku Private Space target.
- `.env.example` — documents the two GitHub-App env vars for local dev.
