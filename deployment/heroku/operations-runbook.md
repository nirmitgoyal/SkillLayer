# Heroku Private Space Operations Runbook

This runbook is the production operations packet for the selected
full-production SkillLayer Heroku Private Space workflow boundary. It applies
to app `skilllayer-onyx-prod-20260531` only.

Selected full-production workflow boundary:

- release the Private Space app, process types, and managed dependencies listed
  in this runbook
- verify the public frontend proxy, private-space service endpoints, and
  authenticated browser-backed endpoints before DNS cutover
- keep full-production vector/search, storage, model, auth, and connector
  dependencies intact throughout release, smoke, cutover, rollback, and
  recovery

No-vector rollback is not acceptable for this selected full-production
workflow. Keep OpenSearch, S3, Redis, Postgres, model servers, and
OpenSearch-only vector dependencies required unless the incident commander
explicitly declares an emergency degraded mode outside the selected
full-production workflow boundary.

Do not paste credential values, database URLs, Redis URLs, API keys, tokens,
passwords, private keys, certificates, or live session cookies into this file,
incident notes, PRs, shell history, or smoke artifacts.

## Scope And Owners

| Action                                                              | Primary owner                | Backup owner                 | Required evidence                                                         |
| ------------------------------------------------------------------- | ---------------------------- | ---------------------------- | ------------------------------------------------------------------------- |
| Incident command and go/no-go decisions                             | Incident commander           | Release owner                | Written decision in the incident or release note                          |
| Container release and Heroku process formation                      | Release owner                | Application owner            | `heroku releases`, `heroku ps`, readiness command output                  |
| API, frontend proxy, model, indexing-model, worker, and beat health | Application owner            | Release owner                | Health endpoint output and redacted Heroku logs                           |
| Cloudflare CNAME and DNS cutover                                    | Infrastructure and DNS owner | Incident commander           | Cloudflare change note and public `app.skilllayer.tech` smoke             |
| Slack, Notion, connector, and trust-packet smoke                    | Connector owner              | Application owner            | Redacted hosted smoke output and blocker notes                            |
| Legacy Common Runtime app retirement                                | Release owner                | Incident commander           | Domain removal, scale-to-zero, 24-hour stability note, and final backup   |
| Rollback or emergency degraded-mode declaration                     | Incident commander           | Infrastructure and DNS owner | Explicit rollback decision, target release, and preserved dependency mode |

## Temporary Legacy Auto-Deploy

Until the selected Private Space app is available for automated releases,
`.github/workflows/heroku-main-deploy.yml` deploys every `origin/main` commit to
the current live legacy apps:

- frontend: `skilllayer-app`
- backend: `skilllayer-onyx-api`

The workflow builds `linux/amd64` container images, pushes them to Heroku
Container Registry, releases backend `web`, `release`, `primary`,
`docfetching`, `docprocessing`, and `beat` images first, scales backend
`web=1 primary=1 docfetching=1 docprocessing=1 beat=1` so connector indexing
workers stay online, scales any retired `background` process to zero, then
releases the frontend `web` image. It verifies `heroku releases`, `heroku ps`,
direct backend health, frontend-proxied `/api/health`, and the app root.

This legacy auto-deploy exists only to keep the current traffic-serving
resources up to date while Private Space access is unavailable. It does not
change the final target, DNS cutover order, no-vector rule, or retirement
requirements for `skilllayer-app` and `skilllayer-onyx-api`.

## Release Order And Smoke Checks

Run these checks in order. A failed required check blocks DNS cutover until
the incident commander records an explicit exception.

```bash
heroku teams --json
heroku spaces --json

APP=skilllayer-onyx-prod-20260531

heroku container:release web release api primary docfetching docprocessing beat model indexing-model --app $APP

heroku ps:scale \
  web=1 \
  api=1 \
  primary=1 \
  docfetching=1 \
  docprocessing=1 \
  beat=1 \
  model=1 \
  indexing-model=1 \
  --app $APP

heroku releases --app $APP --num 3
heroku ps --app $APP
heroku run --app $APP --type=api 'python /app/scripts/check_production_readiness.py --json'
```

Public frontend proxy smoke:

```bash
curl -fsS -o /dev/null -w 'frontend proxy health %{http_code} %{time_total}\n' \
  https://app.skilllayer.tech/api/health
```

Private Space service smoke from an API dyno:

```bash
heroku run --app $APP --type=api 'python -c "import urllib.request; print(urllib.request.urlopen(\"http://api.skilllayer-onyx-prod-20260531.app.localspace:8080/health\", timeout=5).status)"'
heroku run --app $APP --type=api 'python -c "import urllib.request; print(urllib.request.urlopen(\"http://model.skilllayer-onyx-prod-20260531.app.localspace:9000/api/health\", timeout=5).status)"'
heroku run --app $APP --type=api 'python -c "import urllib.request; print(urllib.request.urlopen(\"http://indexing-model.skilllayer-onyx-prod-20260531.app.localspace:9000/api/health\", timeout=5).status)"'
```

Authenticated API smoke through the frontend proxy. Use a live admin session
cookie from the browser or a secret manager. Keep the placeholder as-is in
tracked docs and shared examples. Do not paste the real cookie value.

```bash
curl -fsS -H 'Cookie: fastapiusersauth=<admin-session-cookie>' \
  https://app.skilllayer.tech/api/settings
curl -fsS -H 'Cookie: fastapiusersauth=<admin-session-cookie>' \
  https://app.skilllayer.tech/api/manage/connector-status
curl -fsS -H 'Cookie: fastapiusersauth=<admin-session-cookie>' \
  https://app.skilllayer.tech/api/trust-packet/skills
```

Repo anchors for these commands and endpoints:

- `backend/scripts/check_production_readiness.py`
- `backend/onyx/server/manage/get_state.py`
- `backend/model_server/management_endpoints.py`
- `web/src/app/api/[...path]/route.ts`
- `backend/onyx/server/settings/api.py`
- `backend/onyx/server/documents/connector.py`
- `backend/onyx/server/features/trust_packet/api.py`

## Alert Expectations

| Surface                | Alert condition                                                                                                  | First check                                                                                                                                                                                                                 | Owner                        |
| ---------------------- | ---------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------- |
| backend boot, H12, 503 | API dyno restart loop, router H12 timeout, or sustained 503 after release                                        | `heroku logs --tail --dyno api --app $APP`; then `python /app/scripts/check_production_readiness.py --json` in an API dyno                                                                                                  | Application owner            |
| API health             | Public `GET /api/health` non-200 for two consecutive minutes or p95 above the gate                               | Public frontend proxy smoke plus `http://api.skilllayer-onyx-prod-20260531.app.localspace:8080/health` from an API dyno                                                                                                     | Application owner            |
| frontend proxy         | `https://app.skilllayer.tech/api/health` returns 502, 503, 504, or times out while internal API health is OK     | `heroku logs --tail --dyno web --app $APP`; check `INTERNAL_URL` in Heroku config without printing values                                                                                                                   | Infrastructure and DNS owner |
| model server health    | Model or indexing-model `/api/health` non-200, timeout, or process restart loop                                  | `heroku logs --tail --dyno model --app $APP`; `heroku logs --tail --dyno indexing-model --app $APP`                                                                                                                         | Application owner            |
| OpenSearch             | Readiness command reports OpenSearch config failure or search/index logs show OpenSearch connection failures     | API and worker logs plus managed OpenSearch console health                                                                                                                                                                  | Application owner            |
| S3 and file storage    | Upload, generated artifact, or file retrieval path fails with storage errors                                     | API and worker logs plus managed S3 bucket health; do not print S3 keys                                                                                                                                                     | Infrastructure and DNS owner |
| Redis                  | Celery broker/cache errors, worker queue stalls, or Redis connection failures                                    | `heroku logs --tail --dyno primary --app $APP`; `heroku logs --tail --dyno docfetching --app $APP`; `heroku logs --tail --dyno docprocessing --app $APP`; `heroku logs --tail --dyno beat --app $APP`; managed Redis health | Application owner            |
| Postgres               | Migration failure, connection pool exhaustion, auth/session DB errors, or API 500s tied to SQL                   | Release/API logs and managed Postgres health                                                                                                                                                                                | Application owner            |
| connector and auth     | Slack/Notion connector credential failures, OAuth callback failures, 401/403 loops, or vector-gate 501 responses | Connector setup smoke, `/api/settings` `vector_db_enabled`, and redacted connector logs                                                                                                                                     | Connector owner              |

## Performance Gates

For latency gates, measure at least five consecutive requests. Required
non-request gates still pass or fail by the explicit checks below. Block DNS
cutover if any required gate fails.

| Gate                                  | Measurement                                                                            | Minimum acceptable result                                                                                                            | Failure action                                                           |
| ------------------------------------- | -------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------ |
| Startup time                          | Time from `heroku container:release` completion to `heroku ps` showing each process up | web, api, model, and indexing-model ready within 180 seconds; primary, docfetching, docprocessing, and beat ready within 300 seconds | Block DNS cutover and inspect process logs                               |
| API health latency                    | Public `https://app.skilllayer.tech/api/health` after frontend proxy is released       | GET /api/health p95 <= 750 ms                                                                                                        | Block DNS cutover and compare internal API health                        |
| Frontend proxy latency                | Public frontend proxy route to backend health                                          | frontend proxy GET /api/health p95 <= 1500 ms                                                                                        | Block DNS cutover and inspect `web` dyno logs plus `INTERNAL_URL` config |
| Trust-packet authoring responsiveness | Hosted trust-packet authoring or dry-run authoring request with approved sources       | trust-packet authoring first response <= 30 seconds; trust-packet reviewer-visible state <= 120 seconds                              | Block production acceptance and record a trust-packet authoring blocker  |
| Connector smoke timing                | Slack/Notion credential and source-discovery smoke                                     | connector credential/source smoke <= 60 seconds; connector indexing readiness smoke <= 120 seconds                                   | Block production acceptance and record connector/auth blocker            |

## Incident Triage

1. Incident commander assigns severity and one current owner.
2. Release owner records the current Heroku release from
   `heroku releases --app $APP --num 3`.
3. Application owner checks API, model, indexing-model, primary, docfetching,
   docprocessing, beat, and
   frontend proxy health in that order.
4. Infrastructure and DNS owner checks Cloudflare CNAME, Heroku DNS target,
   Postgres, Redis, OpenSearch, and S3 managed-service health.
5. Connector owner checks Slack, Notion, connector credential status, auth
   callbacks, and trust-packet projection state.
6. Every captured log or artifact must be redacted before it is attached to an
   incident or PR.
7. If the incident blocks a required gate, keep DNS on the previous stable
   target or roll back the Heroku release before retrying cutover.
8. Never repoint the root `heroku.yml` at a frontend-only `skilllayer-app`
   web-dyno source build; it is the live GitHub-integration deploy source for
   `skilllayer-onyx-api` and must keep the full backend process set.

## DNS Cutover

The Infrastructure and DNS owner performs cutover only after the release
order, smoke checks, alert readiness, and performance gates pass.

1. Confirm `heroku run --app $APP --type=api 'python /app/scripts/check_production_readiness.py --json'` exits `0`.
2. Confirm public `https://app.skilllayer.tech/api/health` returns `200`.
3. Confirm authenticated `https://app.skilllayer.tech/api/settings` reports
   vector DB enabled through the frontend proxy.
4. Update the Cloudflare CNAME for `app.skilllayer.tech` to the Heroku DNS target for `skilllayer-onyx-prod-20260531`.
5. Re-run public health, login, settings, connector-status, and trust-packet
   list smoke checks against `https://app.skilllayer.tech`.
6. Keep the previous DNS target documented until the incident commander
   declares the cutover stable.

## Legacy App Retirement

Retire only the legacy Common Runtime SkillLayer apps after the Private Space
release, public DNS cutover, authenticated smoke, and hosted acceptance smoke
all pass. Do not touch `cryptic-inlet-49772`.

```bash
heroku domains:remove app.skilllayer.tech --app skilllayer-app
heroku domains:add app.skilllayer.tech --app skilllayer-onyx-prod-20260531 --wait
heroku ps:scale web=0 --app skilllayer-app
heroku ps:scale web=0 primary=0 docfetching=0 docprocessing=0 beat=0 background=0 --app skilllayer-onyx-api
```

Keep `skilllayer-app` and `skilllayer-onyx-api` scaled to zero for 24 stable
hours as the rollback window. After that window, capture a fresh backup on the
Private Space app, confirm production is still healthy, then destroy only those
two retired apps:

```bash
heroku pg:backups:capture --app skilllayer-onyx-prod-20260531
heroku run --app skilllayer-onyx-prod-20260531 --type=api 'python /app/scripts/check_production_readiness.py --json'
heroku apps:destroy --app skilllayer-app --confirm skilllayer-app
heroku apps:destroy --app skilllayer-onyx-api --confirm skilllayer-onyx-api
```

## Rollback And Recovery

Normal rollback means returning to the previous Heroku release or previous DNS
target while preserving the selected full-production dependency contract.
Because the `release` process runs `alembic upgrade head` before the new
formation is used, confirm the target release is schema-compatible with the
current database before using `heroku rollback`. If schema compatibility is in
doubt, keep DNS on the previous stable target or restore service with a forward
fix instead of blindly rolling code back onto a newer schema.

```bash
APP=skilllayer-onyx-prod-20260531
heroku releases --app $APP --num 5
heroku rollback --app $APP
heroku ps --app $APP
heroku run --app $APP --type=api 'python /app/scripts/check_production_readiness.py --json'
```

No-vector rollback is not acceptable for the selected full-production
workflow. Keep `DISABLE_VECTOR_DB=false` and `ONYX_DISABLE_VESPA=true`; do not
disable vector, OpenSearch, S3, Redis, Postgres, model server, Slack, or Notion
prerequisites to make a broken release appear healthy.

Use emergency degraded mode only when the incident commander explicitly records that the system is leaving the selected full-production workflow.
Emergency degraded mode blocks DNS cutover or requires DNS rollback to the last stable target until a full-production release passes this runbook again.
