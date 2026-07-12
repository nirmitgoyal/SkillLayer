# Heroku Private Space Deployment

This is the selected full-production deployment path for `app.skilllayer.tech`.
It runs SkillLayer's frontend, API, background workers, model server, and
indexing model server inside a Heroku Private Space, with full vector/search and
file-storage dependencies available through managed services.

OpenSearch-only vector/search and S3 are selected for the production path.
No-vector rollback is not acceptable for the selected full-production workflow.
When the Private Space app is unavailable, `skilllayer-onyx-api` may be used as
a temporary legacy unblock with managed Redis and OpenSearch; that legacy path
does not replace the Private Space topology below.

## Selected Private Space Production Path

Use the Heroku Private Space app `skilllayer-onyx-prod-20260531` for the full
hosted app path. Operators should treat this section as the production contract.
No-vector rollback is not acceptable for this selected full-production path.

The full Private Space workflow uses explicit Heroku Container Registry process
images so the frontend, API, release phase, background workers, model server,
and indexing model server can each be built from the correct Dockerfile and
released as named Heroku process types.

Do not use or recreate the legacy Common Runtime split-app deployment for this
workflow. The legacy app names are retained below only for retirement and
rollback-window tracking.

The repository root `heroku.yml` is the live deploy source for the legacy
`skilllayer-onyx-api` backend app: Heroku's GitHub integration builds it as a
container deploy on every push to `main`. It must define the full backend
process set (`web`, `release`, `beat`, `primary`, `docfetching`,
`docprocessing`, `light`) built from `backend/Dockerfile`. Never reduce it to
a frontend-only `web/Dockerfile` build; that ships a Node-only image to the
backend app and drops every worker from the formation (v359 incident).

## Common Runtime Model-Server Fallback

When Private Space DNS is unavailable, keep `skilllayer-onyx-api` on Common
Runtime and run model servers as two public Heroku web apps:

- `skilllayer-onyx-model`
- `skilllayer-onyx-indexing-model`

Both apps must use `backend/Dockerfile.model_server`, set
`MODEL_SERVER_PUBLIC_WEB=true`, and set the same `MODEL_SERVER_AUTH_TOKEN` as the
backend app. The indexing app must also set `HEROKU_PROCESS_TYPE=indexing-model`.
Public mode binds to Heroku `$PORT`; do not set `MODEL_SERVER_PORT=9000` or
`INDEXING_MODEL_SERVER_PORT=9000` for HTTPS fallback hosts.

```bash
heroku config:set \
  DISABLE_MODEL_SERVER=false \
  MODEL_SERVER_AUTH_TOKEN=<shared-model-server-token> \
  MODEL_SERVER_HOST=https://skilllayer-onyx-model-f1f78892aa80.herokuapp.com \
  INDEXING_MODEL_SERVER_HOST=https://skilllayer-onyx-indexing-model-d7120bf38199.herokuapp.com \
  --app skilllayer-onyx-api

heroku config:set \
  MODEL_SERVER_PUBLIC_WEB=true \
  HEROKU_PROCESS_TYPE=model \
  MODEL_SERVER_AUTH_TOKEN=<shared-model-server-token> \
  --app skilllayer-onyx-model

heroku config:set \
  MODEL_SERVER_PUBLIC_WEB=true \
  HEROKU_PROCESS_TYPE=indexing-model \
  MODEL_SERVER_AUTH_TOKEN=<shared-model-server-token> \
  --app skilllayer-onyx-indexing-model
```

## Process Topology

| Component             | Heroku process or dependency | Image or service source                                                                    | Host and port contract                                                                                                                                                                                                       | Required dependencies                                                                       | Operator contract                                                                                                                                                                                                                                             |
| --------------------- | ---------------------------- | ------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Frontend              | `web`                        | `web/Dockerfile`                                                                           | Public route `https://app.skilllayer.tech`; Heroku assigns `$PORT`; proxies API calls to `INTERNAL_URL=http://api.skilllayer-onyx-prod-20260531.app.localspace:8080`                                                         | API process, DNS, `WEB_DOMAIN`, `OVERRIDE_API_PRODUCTION=true`                              | User-facing Next.js app. This is the only public browser surface.                                                                                                                                                                                             |
| API                   | `api`                        | `backend/Dockerfile` with `HEROKU_PROCESS_TYPE=api`                                        | Operator target route `http://api.skilllayer-onyx-prod-20260531.app.localspace:8080`; `API_PORT=8080`; entrypoint binds to `HEROKU_PRIVATE_IP` when present                                                                  | Postgres, Redis, OpenSearch, S3, model server, indexing model server, auth/model secrets    | FastAPI backend for frontend proxy calls, admin actions, connector setup, trust-packet authoring, and health checks. The entrypoint ignores Heroku `$PORT`, uses `API_PORT`, and defaults to `8080`.                                                          |
| Release               | `release`                    | `backend/Dockerfile` with `HEROKU_PROCESS_TYPE=release`                                    | One-off Heroku release phase; no routable host                                                                                                                                                                               | Postgres and migration credentials                                                          | Runs `alembic upgrade head` before the new API/worker formation is used.                                                                                                                                                                                      |
| Primary worker        | `primary`                    | `backend/Dockerfile` with `HEROKU_PROCESS_TYPE=primary`                                    | No public route; consumes the Celery `celery` queue through Redis                                                                                                                                                            | Postgres, Redis, OpenSearch, S3, model server, indexing model server                        | Runs `onyx.background.celery.versioned_apps.primary` directly as one Heroku process. Keep `CELERY_WORKER_PRIMARY_CONCURRENCY=1` unless production load testing justifies a higher value.                                                                      |
| Docfetching worker    | `docfetching`                | `backend/Dockerfile` with `HEROKU_PROCESS_TYPE=docfetching`                                | No public route; consumes the Celery `connector_doc_fetching` queue through Redis                                                                                                                                            | Postgres, Redis, OpenSearch, S3, model server, indexing model server, connector credentials | Runs `onyx.background.celery.versioned_apps.docfetching` directly as one Heroku process. Keep `CELERY_WORKER_DOCFETCHING_CONCURRENCY=1` unless production load testing justifies a higher value.                                                              |
| Docprocessing worker  | `docprocessing`              | `backend/Dockerfile` with `HEROKU_PROCESS_TYPE=docprocessing`                              | No public route; consumes the Celery `docprocessing` queue through Redis                                                                                                                                                     | Postgres, Redis, OpenSearch, S3, indexing model server                                      | Runs `onyx.background.celery.versioned_apps.docprocessing` directly as one Heroku process so memory-heavy indexing work can be sized independently. Keep `CELERY_WORKER_DOCPROCESSING_CONCURRENCY=1` unless production load testing justifies a higher value. |
| Beat scheduler        | `beat`                       | `backend/Dockerfile` with `HEROKU_PROCESS_TYPE=beat`                                       | No public route; writes periodic Celery tasks through Redis                                                                                                                                                                  | Postgres and Redis                                                                          | Runs `onyx.background.celery.versioned_apps.beat` directly as a singleton Heroku process. Do not scale above `beat=1`.                                                                                                                                        |
| Model server          | `model`                      | `backend/Dockerfile.model_server` with `HEROKU_PROCESS_TYPE=model`                         | Operator target route `http://model.skilllayer-onyx-prod-20260531.app.localspace:9000`; `MODEL_SERVER_HOST=model.skilllayer-onyx-prod-20260531.app.localspace`; `MODEL_SERVER_PORT=9000`                                     | Model artifacts/provider settings                                                           | Serves non-indexing inference requests for search, reranking, and model-server-backed flows. The entrypoint ignores Heroku `$PORT`, uses `MODEL_SERVER_PORT`, and defaults to `9000`.                                                                         |
| Indexing model server | `indexing-model`             | `backend/Dockerfile.model_server` with `HEROKU_PROCESS_TYPE=indexing-model`                | Operator target route `http://indexing-model.skilllayer-onyx-prod-20260531.app.localspace:9000`; `INDEXING_MODEL_SERVER_HOST=indexing-model.skilllayer-onyx-prod-20260531.app.localspace`; `INDEXING_MODEL_SERVER_PORT=9000` | Model artifacts/provider settings                                                           | Starts the model server with `INDEXING_ONLY=True` for indexing embeddings and document-processing work. The entrypoint ignores Heroku `$PORT`, uses `INDEXING_MODEL_SERVER_PORT`, defaults to `9000`, and sets `INDEXING_ONLY=True`.                          |
| Postgres              | Managed Heroku Postgres      | Heroku add-on or managed Postgres reachable from the Private Space                         | `DATABASE_URL` is read automatically; explicit `POSTGRES_*` vars override it                                                                                                                                                 | API, release, workers, beat                                                                 | Stores auth state, app data, connector state, generated skill metadata, and migrations.                                                                                                                                                                       |
| Redis                 | Managed Heroku Redis         | Heroku add-on or managed Redis reachable from the Private Space                            | `REDIS_TLS_URL` or `REDIS_URL` is read automatically; explicit `REDIS_*` vars override it                                                                                                                                    | API, Celery workers, beat                                                                   | Provides Celery broker/result backend, cache, locks, and runtime coordination.                                                                                                                                                                                |
| OpenSearch            | Managed OpenSearch           | AWS OpenSearch, Stackhero OpenSearch, or another managed OpenSearch reachable from the app | `OPENSEARCH_HOST`, valid `OPENSEARCH_REST_API_PORT`, `OPENSEARCH_USE_SSL=true`, `ONYX_DISABLE_VESPA=true`                                                                                                                    | API, workers, document indexing/search                                                      | Selected vector/search backend. `ENABLE_OPENSEARCH_INDEXING_FOR_ONYX=true` must be set for this path.                                                                                                                                                         |
| S3                    | Managed S3 bucket            | AWS S3 or compatible bucket reachable from the Private Space                               | `FILE_STORE_BACKEND=s3`, `S3_FILE_STORE_BUCKET_NAME`, optional endpoint/prefix settings                                                                                                                                      | API and workers                                                                             | Selected file-store backend for uploaded and generated files.                                                                                                                                                                                                 |

## Private Space DNS And Service Discovery

Heroku Private Space process-to-process calls use `*.app.localspace` DNS. The
selected app/process host expectations are the operator target endpoints for the
full-production topology:

- API: `http://api.skilllayer-onyx-prod-20260531.app.localspace:8080`
- Model server: `http://model.skilllayer-onyx-prod-20260531.app.localspace:9000`
- Indexing model server: `http://indexing-model.skilllayer-onyx-prod-20260531.app.localspace:9000`

Set these config vars so the frontend and backend agree on the private service
addresses:

```bash
heroku config:set \
  WEB_DOMAIN=https://app.skilllayer.tech \
  INTERNAL_URL=http://api.skilllayer-onyx-prod-20260531.app.localspace:8080 \
  OVERRIDE_API_PRODUCTION=true \
  API_PORT=8080 \
  API_SERVER_PROTOCOL=http \
  API_SERVER_HOST=api.skilllayer-onyx-prod-20260531.app.localspace \
  API_SERVER_URL_OVERRIDE_FOR_HTTP_REQUESTS=http://api.skilllayer-onyx-prod-20260531.app.localspace:8080 \
  MODEL_SERVER_HOST=model.skilllayer-onyx-prod-20260531.app.localspace \
  INDEXING_MODEL_SERVER_HOST=indexing-model.skilllayer-onyx-prod-20260531.app.localspace \
  MODEL_SERVER_PORT=9000 \
  INDEXING_MODEL_SERVER_PORT=9000 \
  --app skilllayer-onyx-prod-20260531
```

The backend and model entrypoint scripts bind to `HEROKU_PRIVATE_IP` when
Heroku provides it. The API entrypoint ignores Heroku `$PORT` and uses `API_PORT`, defaulting to `8080`. The model entrypoint ignores Heroku `$PORT` and uses `MODEL_SERVER_PORT`, defaulting to `9000`. The `indexing-model` entrypoint uses `INDEXING_MODEL_SERVER_PORT`, defaulting to `9000`, and sets `INDEXING_ONLY=True`. Heroku `$PORT` remains relevant for the public frontend `web` process. Keep the process host names and internal URLs in this section in sync with the Heroku process names released for the app.

## Operator Prerequisites

Complete these prerequisites before release:

- Private Space entitlement: the Heroku account/team can create and operate `skilllayer-onyx-prod-20260531` in a Private Space. `heroku teams --json` and `heroku spaces --json` must show the expected team/space before any app creation, data migration, DNS cutover, or legacy app retirement.
- Heroku app/process formation: `web`, `api`, `release`, `primary`, `docfetching`, `docprocessing`, `beat`, `model`, and `indexing-model` process images can be pushed and released.
- Heroku Postgres: provision and attach managed Postgres so `DATABASE_URL` is available to the app.
- Heroku Redis: provision and attach managed Redis so `REDIS_TLS_URL` or `REDIS_URL` is available to the app.
- managed OpenSearch: provision a reachable OpenSearch endpoint, admin user, password, valid REST API port, SSL expectation, `ONYX_DISABLE_VESPA=true`, and `ENABLE_OPENSEARCH_INDEXING_FOR_ONYX=true`.
- S3 bucket: provision the production bucket, access policy, prefix, optional HTTPS endpoint, and credentials.
- Cloudflare and DNS: keep `skilllayer.tech` delegated to Cloudflare and prepare the `app.skilllayer.tech` CNAME cutover to the new Heroku DNS target.
- Full-production selector: set `SKILLLAYER_FULL_PRODUCTION=true` for the selected Private Space workflow so API, worker, and beat startup guardrails run in full-production mode.
- Auth secrets: set `AUTH_TYPE` and `ENCRYPTION_KEY_SECRET` in Heroku config. Signup is invite-only (DB users + operator invite); keep `ALLOW_SELF_SERVE_TENANT_CREATION` unset or `false`.
- Model credentials: set `GEMINI_DEFAULT_API_KEY`, `AUTO_PROVISION_DEFAULT_LLM_PROVIDERS=true`, and any other provider keys required by the hosted workflow.
- Model-server auth: set the same `MODEL_SERVER_AUTH_TOKEN` shared secret on the model app, the indexing-model app, and the backend app so public model-server endpoints (`/encoder/*`, `/metrics`, `/api/gpu-status`) require a bearer token and backend clients authenticate; `/api/health` stays reachable without auth for smoke checks.
- Slack credentials: set scoped Slack credentials, including `SLACK_BOT_TOKEN`, before Slack connector or trust-packet source smoke checks.
- Notion credentials: set scoped Notion credentials, including `NOTION_INTEGRATION_TOKEN`, before Notion connector smoke checks.
- Verification order: release migrations, API health, model health, indexing model health, worker and beat startup, frontend proxy health, connector setup smoke, then trust-packet authoring smoke.

Store credential values only in Heroku config or the managed service console.
Do not put API keys, tokens, passwords, certificates, private keys, or database
URLs in tracked repository files.

## Create App And Migrate State

Use the existing production Space when it is already visible to the Heroku CLI.
If no production Space exists, create the Space and app once the team is visible:

```bash
heroku teams --json
heroku spaces --json
heroku spaces:create --space skilllayer-prod --team <team-name> --region virginia
heroku apps:create skilllayer-onyx-prod-20260531 \
  --space skilllayer-prod \
  --team <team-name> \
  --no-remote
```

Provision Private Space-compatible data services on the new app. Do not reuse
the old `heroku-postgresql:essential-0` database from `skilllayer-onyx-api`;
that plan is not installable inside Private Space.

```bash
heroku addons:create heroku-postgresql:private-0 \
  --app skilllayer-onyx-prod-20260531 \
  --wait
heroku addons:create heroku-redis:private-3 \
  --app skilllayer-onyx-prod-20260531 \
  --wait
```

Migrate the old backend database into the new Private Space app with a Heroku
backup/restore. Capture the backup ID from Heroku output; do not print database
URLs or credentials.

```bash
heroku pg:backups:capture --app skilllayer-onyx-api
heroku pg:backups:restore skilllayer-onyx-api::<backup-id> DATABASE_URL \
  --app skilllayer-onyx-prod-20260531 \
  --confirm skilllayer-onyx-prod-20260531
```

## Build And Release Process Images

Build and push process-specific container images with the Docker CLI. This keeps
the frontend, backend, and model-server Dockerfile paths explicit while still
pushing to Heroku's process image registry names.

```bash
APP=skilllayer-onyx-prod-20260531

heroku container:login

docker build \
  -t registry.heroku.com/$APP/web \
  -f web/Dockerfile \
  web

docker build \
  -t registry.heroku.com/$APP/api \
  --build-arg HEROKU_PROCESS_TYPE=api \
  -f backend/Dockerfile \
  backend

docker build \
  -t registry.heroku.com/$APP/release \
  --build-arg HEROKU_PROCESS_TYPE=release \
  -f backend/Dockerfile \
  backend

docker build \
  -t registry.heroku.com/$APP/primary \
  --build-arg HEROKU_PROCESS_TYPE=primary \
  -f backend/Dockerfile \
  backend

docker build \
  -t registry.heroku.com/$APP/docfetching \
  --build-arg HEROKU_PROCESS_TYPE=docfetching \
  -f backend/Dockerfile \
  backend

docker build \
  -t registry.heroku.com/$APP/docprocessing \
  --build-arg HEROKU_PROCESS_TYPE=docprocessing \
  -f backend/Dockerfile \
  backend

docker build \
  -t registry.heroku.com/$APP/beat \
  --build-arg HEROKU_PROCESS_TYPE=beat \
  -f backend/Dockerfile \
  backend

docker build \
  -t registry.heroku.com/$APP/model \
  --build-arg HEROKU_PROCESS_TYPE=model \
  -f backend/Dockerfile.model_server \
  backend

docker build \
  -t registry.heroku.com/$APP/indexing-model \
  --build-arg HEROKU_PROCESS_TYPE=indexing-model \
  -f backend/Dockerfile.model_server \
  backend

docker push registry.heroku.com/$APP/web
docker push registry.heroku.com/$APP/api
docker push registry.heroku.com/$APP/release
docker push registry.heroku.com/$APP/primary
docker push registry.heroku.com/$APP/docfetching
docker push registry.heroku.com/$APP/docprocessing
docker push registry.heroku.com/$APP/beat
docker push registry.heroku.com/$APP/model
docker push registry.heroku.com/$APP/indexing-model

heroku container:release web release api primary docfetching docprocessing beat model indexing-model --app $APP
```

Scale only long-running process types after the release succeeds:

```bash
heroku ps:scale \
  web=1 \
  api=1 \
  primary=1 \
  docfetching=1 \
  docprocessing=1 \
  beat=1 \
  model=1 \
  indexing-model=1 \
  --app skilllayer-onyx-prod-20260531
```

## Required Full-Production Config

Set these before releasing the selected Private Space app. Every sensitive value
below is a placeholder; replace it only in Heroku config.

```bash
heroku config:set \
  SKILLLAYER_FULL_PRODUCTION=true \
  WEB_DOMAIN=https://app.skilllayer.tech \
  AUTH_TYPE=basic \
  ENCRYPTION_KEY_SECRET=<encryption-key-secret> \
  GEMINI_DEFAULT_API_KEY=<gemini-api-key> \
  AUTO_PROVISION_DEFAULT_LLM_PROVIDERS=true \
  MODEL_SERVER_AUTH_TOKEN=<shared-model-server-token> \
  DISABLE_VECTOR_DB=false \
  DISABLE_MODEL_SERVER=false \
  CACHE_BACKEND=redis \
  INTERNAL_URL=http://api.skilllayer-onyx-prod-20260531.app.localspace:8080 \
  OVERRIDE_API_PRODUCTION=true \
  API_PORT=8080 \
  API_SERVER_PROTOCOL=http \
  API_SERVER_HOST=api.skilllayer-onyx-prod-20260531.app.localspace \
  API_SERVER_URL_OVERRIDE_FOR_HTTP_REQUESTS=http://api.skilllayer-onyx-prod-20260531.app.localspace:8080 \
  MODEL_SERVER_HOST=model.skilllayer-onyx-prod-20260531.app.localspace \
  INDEXING_MODEL_SERVER_HOST=indexing-model.skilllayer-onyx-prod-20260531.app.localspace \
  MODEL_SERVER_PORT=9000 \
  INDEXING_MODEL_SERVER_PORT=9000 \
  FILE_STORE_BACKEND=s3 \
  S3_FILE_STORE_BUCKET_NAME=skilllayer-onyx-prod-files \
  S3_FILE_STORE_PREFIX=onyx-files \
  S3_AWS_ACCESS_KEY_ID=<aws-access-key-id> \
  S3_AWS_SECRET_ACCESS_KEY=<aws-secret-access-key> \
  ONYX_DISABLE_VESPA=true \
  OPENSEARCH_HOST=<managed-opensearch-host> \
  OPENSEARCH_REST_API_PORT=<managed-opensearch-port> \
  OPENSEARCH_ADMIN_USERNAME=<admin-user> \
  OPENSEARCH_ADMIN_PASSWORD=<admin-password> \
  OPENSEARCH_USE_SSL=true \
  ENABLE_OPENSEARCH_INDEXING_FOR_ONYX=true \
  SLACK_BOT_TOKEN=<slack-bot-token> \
  NOTION_INTEGRATION_TOKEN=<notion-integration-token> \
  --app skilllayer-onyx-prod-20260531
```

Full-production startup guardrails fail closed when `SKILLLAYER_FULL_PRODUCTION=true`.
The API, worker, and beat processes validate required Heroku Private Space config
before presenting a ready state. Failure output names missing or invalid env vars
only; credential values, database URLs, Redis URLs, certificates, private keys,
tokens, and passwords are intentionally omitted.

If Heroku injects `PORT` for API/model/indexing-model, the entrypoints ignore it for Private Space binding.

Full-production readiness still fails when `API_PORT`, `INTERNAL_URL`, or `API_SERVER_URL_OVERRIDE_FOR_HTTP_REQUESTS` conflicts with `8080`.

Heroku-managed Postgres and Redis URLs are read from `DATABASE_URL`,
`REDIS_TLS_URL`, or `REDIS_URL`. Explicit `POSTGRES_*` and `REDIS_*` variables
still override those URLs.

For AWS S3, leave `S3_ENDPOINT_URL` unset. For S3-compatible storage, set
`S3_ENDPOINT_URL` to a non-local HTTPS endpoint and set `S3_VERIFY_SSL=true`.

In the hosted EE workflow, `GEMINI_DEFAULT_API_KEY` is the input used for
default-provider provisioning when `AUTO_PROVISION_DEFAULT_LLM_PROVIDERS` is
enabled. Keep the key in Heroku config rather than the repository.

OpenSearch-only readiness accepts `ONYX_DISABLE_VESPA=true` and does not require
`MANAGED_VESPA`, `VESPA_CLOUD_*`, or `VESPA_HOST` settings. Use the actual
managed OpenSearch REST API port from the provider; for HTTPS URLs without an
explicit port, set `OPENSEARCH_REST_API_PORT=443`.

OpenSearch cluster settings and search pipelines remain enabled by default. If
the managed provider rejects those APIs, set
`OPENSEARCH_CLUSTER_SETTINGS_ENABLED=false` and
`OPENSEARCH_SEARCH_PIPELINES_ENABLED=false` before indexing documents.

## Secret-Safe Production Readiness Command

Run this command before release promotion, DNS cutover, or a production smoke
run. It evaluates the current process environment and prints environment variable names only.

The command does not print API keys, tokens, passwords, certificates, private
keys, database URLs, Redis URLs, OpenSearch passwords, or S3 secrets. Failures
name missing or malformed settings without copying secret values into logs, PRs,
or artifacts.

Do not run with shell tracing enabled because tracing can echo commands or
exported values before the command starts.

From a local checkout:

```bash
source .venv/bin/activate
PYTHONPATH=backend python backend/scripts/check_production_readiness.py
PYTHONPATH=backend python backend/scripts/check_production_readiness.py --json
```

From a Heroku API dyno:

```bash
heroku run --app skilllayer-onyx-prod-20260531 --type=api 'python /app/scripts/check_production_readiness.py --json'
```

Exit code `0` means ready. Exit code `1` means one or more readiness checks failed.

## Verification Order

Use this order for deployment verification. This document covers the readiness
command and Phase 15 operations packet.

1. Confirm the release phase completed successfully.
2. Confirm the API process is up and reachable through Private Space DNS.
3. Confirm the model and indexing-model processes are up on port `9000`.
4. Confirm `primary`, `docfetching`, `docprocessing`, and `beat` are up.
5. Confirm the frontend proxies `/api/*` through `INTERNAL_URL`.
6. Confirm the settings endpoint reports vector DB enabled.
7. Confirm Slack and Notion credential presence before connector smoke tests.
8. Confirm trust-packet authoring uses the selected default model provider.

## Operations Packet

The day-of-operations runbook lives at
`deployment/heroku/operations-runbook.md` and is required before DNS cutover.
It covers release order, smoke checks, DNS cutover, rollback and recovery,
incident triage, alert expectations, performance gates, and owner handoffs for
the selected Heroku Private Space app.

The operations packet inherits the selected full-production contract above.
No-vector rollback is not acceptable for this selected full-production path.

## Retired Common Runtime Apps

The initial Heroku deployment used two Common Runtime apps because Private
Space access was not yet available:

- `skilllayer-app`: legacy frontend app that owned `app.skilllayer.tech`
- `skilllayer-onyx-api`: legacy backend API app that owned the old Heroku
  Postgres Essential database

The root `heroku.yml` is the live GitHub-integration deploy source for
`skilllayer-onyx-api` and must keep the full backend process set built from
`backend/Dockerfile`. Never reduce it to a frontend-only `web/Dockerfile`
manifest; that breaks the backend app's web dyno and drops the worker
formation (v359 incident).

Do not deploy, configure, or recreate this split-app path. It is incompatible
with the selected full-production Private Space workflow because it separates
the public frontend from the API, worker, beat, model processes, and
Private Space-only managed services.

After the Private Space app passes readiness, internal service smoke, public
smoke, authenticated smoke, and the hosted acceptance smoke, retire the legacy
apps in this order:

```bash
heroku domains:remove app.skilllayer.tech --app skilllayer-app
heroku domains:add app.skilllayer.tech --app skilllayer-onyx-prod-20260531 --wait
heroku ps:scale web=0 --app skilllayer-app
heroku ps:scale web=0 primary=0 docfetching=0 docprocessing=0 beat=0 background=0 --app skilllayer-onyx-api
```

Keep both legacy apps for a 24-hour rollback window after stable cutover. After
that window and a fresh backup on `skilllayer-onyx-prod-20260531`, destroy only
the two retired SkillLayer apps:

```bash
heroku apps:destroy --app skilllayer-app --confirm skilllayer-app
heroku apps:destroy --app skilllayer-onyx-api --confirm skilllayer-onyx-api
```

Do not touch `cryptic-inlet-49772`; it is outside this monolith migration.

## DNS Cutover

`skilllayer.tech` is delegated to Cloudflare nameservers. After the Private
Space app passes smoke checks, remove `app.skilllayer.tech` from the retired
`skilllayer-app`, add it to `skilllayer-onyx-prod-20260531`, then update the
Cloudflare CNAME to the new Heroku DNS target.
