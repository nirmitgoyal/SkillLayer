---
status: done
title: Phase 11 Heroku Private Space topology and operator contract
phase: 11-heroku-private-space-topology-and-operator-contract
---

## Objective

Define and implement the Heroku Private Space production topology and operator contract for the full SkillLayer hosted app path, without falling back to no-vector mode.

## Inputs

- `deployment/heroku/README.md`
- `backend/scripts/heroku_backend_entrypoint.sh`
- `backend/scripts/heroku_model_entrypoint.sh`
- `TODOS.md`
- Current production decision: Heroku Private Space full stack is selected; OpenSearch and S3 are selected; no-vector rollback is not acceptable.

## Done

- The Private Space process topology is explicit: frontend, API, release, background workers, model server, indexing model server, Postgres, Redis, OpenSearch, S3, and Vespa/vector dependencies.
- Internal DNS/service-discovery assumptions are documented with app/process names, ports, and `*.app.localspace` host expectations.
- Operator-facing prerequisites are documented before deployment: Private Space, managed services, DNS, secrets, model credentials, Slack/Notion credentials, and verification order.
- Retired Common Runtime app instructions are clearly separated from the selected Private Space path so operators do not accidentally recreate the split-app workflow.
- Focused validation covers the changed docs/scripts/configs and proves there are no committed secret values.

## Ralph Loop Notes

- 2026-06-02T06:08:48Z [doing] claimed by ralph-loop run 20260602-113848 iteration 1
- 2026-06-02T08:11:06Z [done] PR merged: https://github.com/parthgupta812/skiLLLayer_onyx/pull/131
