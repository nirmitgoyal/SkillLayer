---
status: done
title: Phase 14 Private Space process entrypoints and fixed ports
phase: 14-private-space-process-entrypoints-and-fixed-ports
---

## Objective

Harden Private Space process entrypoints and fixed-port behavior so all hosted processes bind predictably and can be reached through Private Space DNS.

## Inputs

- `deployment/heroku/README.md`
- `backend/scripts/heroku_backend_entrypoint.sh`
- `backend/scripts/heroku_model_entrypoint.sh`
- `backend/Dockerfile`
- `backend/Dockerfile.model_server`
- `backend/tests/unit/scripts/test_heroku_entrypoints.py`

## Done

- API, release, background, model, and indexing-model process entrypoints have explicit behavior and fail with clear errors for unsupported process types.
- API and model processes bind to `HEROKU_PRIVATE_IP` when present and use fixed expected ports for Private Space service discovery.
- Port/env precedence is documented and tested so Heroku `PORT` does not silently break internal service discovery expectations.
- Background/release process behavior remains compatible with existing migrations and worker startup.
- Focused unit or shell tests cover process selection, host binding, port selection, and unsupported process-type errors.

## Agile Loop Notes

- 2026-06-02T15:20:07Z [doing] claimed by agile-loop run 20260602-195048 iteration 2

## Agile Loop Notes

- 2026-06-02T16:34:45Z [done] PR merged: https://github.com/parthgupta812/skiLLLayer_onyx/pull/134
