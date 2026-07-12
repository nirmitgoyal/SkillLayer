---
status: done
title: Phase 12 Full-production validation schema and startup guardrails
phase: 12-full-production-validation-schema-and-startup-guardrails
---

## Objective

Add a full-production validation schema and startup guardrails that fail closed when required hosted dependencies or production-only configuration are missing.

## Inputs

- `deployment/heroku/README.md`
- `backend/scripts/heroku_backend_entrypoint.sh`
- `backend/scripts/heroku_model_entrypoint.sh`
- `backend/onyx/configs/`
- `backend/tests/unit/`
- `TODOS.md`

## Done

- Full-production readiness has a typed or structured validation contract covering vector/search backend, S3/file storage, Postgres, Redis, model credentials, Slack/Notion prerequisites, domain/internal URL settings, and Private Space process hosts.
- Startup guardrails distinguish selected full-production mode from no-vector/Common Runtime fallback mode.
- Missing required full-production settings produce operator-readable failures before the app presents a misleading ready state.
- Tests cover valid full-production config, missing critical dependency config, and allowed non-production/no-vector cases.
- No API keys, tokens, certificates, private keys, or credential values are printed, committed, or embedded in fixtures.

## Ralph Loop Notes

- 2026-06-02T08:11:06Z [doing] claimed by ralph-loop run 20260602-113848 iteration 2
- 2026-06-02T10:41:12Z [blocked] 05-gstack-review session reported blocked or needs context
- 2026-06-02T12:26:47Z [todo] requeued after operator decision: keep Phase 12 scoped to validation and fail readiness when Heroku PORT conflicts with the selected Private Space API port 8080; leave entrypoint fixed-port behavior for Phase 14.

## Agile Loop Notes

- 2026-06-02T12:27:47Z [doing] claimed by agile-loop run 20260602-175747 iteration 1
- 2026-06-02T13:41:50Z [blocked] failed to sync main with origin/main using git pull --rebase
- 2026-06-02T14:19:24Z [done] PR merged: https://github.com/parthgupta812/skiLLLayer_onyx/pull/132. Local main sync recovered by preserving old main at `codex/backup-main-before-agile-sync-20260602`, aborting the interrupted rebase, and aligning `main` to `origin/main`.
