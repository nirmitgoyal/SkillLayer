---
status: done
title: Gemini default prod env provisioning
phase: gemini-default-prod-env
---

## Objective

Finish the Gemini default prod environment wiring started in this checkout: use `GEMINI_DEFAULT_API_KEY` from env to auto-provision Gemini as the default prod LLM provider, without hardcoding or committing the key.

## Inputs

- Current branch: `codex/gemini-default-env`
- Initial implementation already exists in:
  - `backend/onyx/configs/app_configs.py`
  - `backend/ee/onyx/server/tenants/provisioning.py`
  - `backend/onyx/llm/well_known_providers/constants.py`
  - `backend/onyx/llm/well_known_providers/recommended-models.json`
  - `backend/tests/unit/ee/onyx/server/tenants/test_provisioning.py`
  - `deployment/docker_compose/env.template`
  - `deployment/docker_compose/env.prod.template`
- Ignored local secret env already set in `deployment/docker_compose/.env` as `GEMINI_DEFAULT_API_KEY`; do not print, stage, or commit the value.
- Prior focused validation passed:
  - `source .venv/bin/activate && PYTHONPATH=backend pytest -q backend/tests/unit/ee/onyx/server/tenants/test_provisioning.py backend/tests/unit/onyx/llm/test_llm_provider_options.py`
  - `source .venv/bin/activate && ruff check backend/ee/onyx/server/tenants/provisioning.py backend/onyx/configs/app_configs.py backend/tests/unit/ee/onyx/server/tenants/test_provisioning.py`
  - `git diff --check`
- Unrelated local dirty files exist and must stay out of this task unless the user explicitly redirects:
  - `TODOS.md`
  - `web/src/refresh-components/popovers/ModelSelector.tsx`
  - `web/src/refresh-pages/AppPage.tsx`

## Done

- `GEMINI_DEFAULT_API_KEY` is read from runtime env for cloud/prod default-provider provisioning.
- When `GEMINI_DEFAULT_API_KEY` and `AUTO_PROVISION_DEFAULT_LLM_PROVIDERS` are set, tenant provisioning creates a Gemini provider before OpenAI and makes Gemini the first default provider.
- The Gemini provider uses LiteLLM provider slug `gemini`, stores the API key on the provider row, and exposes the Gemini 3.1 Pro / Gemini 3 Flash recommended models.
- Compose env templates document `GEMINI_DEFAULT_API_KEY` without any secret value.
- Tests cover the Gemini auto-provisioning order and the auto-provision disabled path.
- No key value is committed, printed, or copied into tracked files.
- Focused backend tests, formatting checks, and any review/QA validation required by the Ralph stages pass.

## Ralph Loop Notes

- 2026-05-31T09:02:11Z [doing] claimed by ralph-loop run 20260531-143211 iteration 1
- 2026-05-31T12:24:52Z [blocked] 03-coderabbit-pass-1 session reported blocked
- 2026-05-31T12:42:00Z [done] CodeRabbit rerun completed with two doc/template findings, both fixed.
