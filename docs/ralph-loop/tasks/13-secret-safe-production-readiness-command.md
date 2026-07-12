---
status: done
title: Phase 13 Secret-safe production readiness command
phase: 13-secret-safe-production-readiness-command
---

## Objective

Provide a secret-safe command operators can run to check production readiness without leaking credential values into logs, PRs, or artifacts.

## Inputs

- `deployment/heroku/README.md`
- `backend/scripts/`
- `backend/onyx/configs/`
- `backend/tests/unit/`
- Repo guardrail: never commit API keys or secrets.

## Done

- A documented readiness command exists for production operators and returns clear pass/fail output for required Heroku Private Space dependencies.
- The command redacts or avoids printing all secret values, including API keys, Slack/Notion credentials, certificates, private keys, database URLs, Redis URLs, OpenSearch passwords, and S3 secrets.
- The command can run locally or in a Heroku dyno context with explicit instructions for each mode.
- Tests prove redaction behavior and failure reporting for missing or malformed required settings.
- The PR includes focused verification that no secret value is introduced into tracked files or command output fixtures.

## Agile Loop Notes

- 2026-06-02T14:20:49Z [doing] claimed by agile-loop run 20260602-195048 iteration 1

## Agile Loop Notes

- 2026-06-02T15:20:07Z [done] PR merged: https://github.com/parthgupta812/skiLLLayer_onyx/pull/133
