---
status: done
title: Phase 15 Operations rollback alerts and performance gates
phase: 15-operations-rollback-alerts-and-performance-gates
---

## Objective

Define and implement the production operations packet for Heroku Private Space: rollback, alerts, runbooks, and performance gates needed before DNS cutover.

## Inputs

- `deployment/heroku/README.md`
- `TODOS.md`
- Existing logging/health endpoints under `backend/onyx/server/`
- Existing frontend/backend deployment and QA artifacts.

## Done

- Operator runbook covers release order, smoke checks, DNS cutover, rollback, incident triage, and who owns each action.
- Alert expectations are documented for backend boot/H12/503, API health, frontend proxy failures, model server health, OpenSearch/Vespa availability, S3/file storage, Redis/Postgres connectivity, and connector/auth failures.
- Performance gates include minimum acceptable startup time, API health latency, frontend proxy latency, trust-packet authoring responsiveness, and connector smoke timing.
- Rollback instructions preserve the no-vector prohibition for the selected full-production workflow unless explicitly declared as an emergency degraded mode.
- Verification artifacts or tests prove the runbook links to real commands/endpoints and does not require secret values in tracked docs.

## Agile Loop Notes

- 2026-06-02T16:34:45Z [doing] claimed by agile-loop run 20260602-195048 iteration 3

## Agile Loop Notes

- 2026-06-02T17:04:54Z [blocked] 05-gstack-review session reported blocked or needs context

## Agile Loop Notes

- 2026-06-03T05:59:15Z [todo] requeued after moving the existing Phase 15 dirty work from `main` to `codex/phase-15-operations-gates`; previous block was the `/review` base-branch gate, not missing product context.

## Agile Loop Notes

- 2026-06-03T06:00:01Z [blocked] restart preflight blocked because `gh auth status` reports invalid GitHub keyring tokens for both configured accounts; reauthenticate GitHub before launching the runner.

## Agile Loop Notes

- 2026-06-03T06:03:27Z [todo] GitHub auth rechecked successfully outside the sandbox for `parthgupta812`; requeued for Agile Loop restart.

## Agile Loop Notes

- 2026-06-03T06:04:09Z [doing] claimed by agile-loop run 20260603-113409 iteration 1

## Agile Loop Notes

- 2026-06-03T07:15:49Z [done] PR merged: https://github.com/parthgupta812/skiLLLayer_onyx/pull/135
