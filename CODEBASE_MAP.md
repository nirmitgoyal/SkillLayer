# Codebase Map

Find where a feature lives before exploring. Each line is one directory + one
sentence on what it holds. Detailed conventions live in the area's local
`CLAUDE.md` — Claude loads those automatically as it walks into the directory.

## Top level

| Dir | What it holds |
|---|---|
| `backend/` | Python FastAPI + 9-worker Celery fleet. Onyx OSS under `backend/onyx/`, Enterprise overlay under `backend/ee/onyx/`. Has its own `CLAUDE.md`. |
| `web/` | Next.js 15 / React 18 web app. Opal design system in `web/lib/opal/`, in-progress refresh components in `web/src/refresh-components/`. Has its own `CLAUDE.md` (frontend standards). |
| `desktop/` | Electron desktop wrapper. Same Opal/frontend standards apply — sees `web/CLAUDE.md`-equivalent content. |
| `widget/` | Embeddable chat widget for third-party sites. |
| `cli/` | The `onyx` command-line tool. |
| `extensions/` | Browser extensions (Chrome, etc.) that surface Onyx in the browser. |
| `examples/` | Reference integrations — `assistants-api/`, `widget/`. |
| `deployment/` | Deploy targets: `docker_compose/` (17+ variants), `helm/`, `aws_ecs_fargate/`, `terraform/`, `heroku/`. |
| `profiling/` | Prometheus / Grafana stack for local profiling runs. |
| `tools/` | Utility scripts (e.g. `ods`) that operate on the repo. |
| `docs/` | Public-facing project docs. |
| `plans/` | Implementation plans (the format is described at the bottom of this file). |

## `backend/onyx/` — service modules

Listed grouped by responsibility, not alphabetically. Each has a sentence on
what it does; deeper conventions live in `backend/CLAUDE.md` or the
sub-`CLAUDE.md` for that area.

**Entry & infrastructure**

- `main.py` — FastAPI `get_application()`; mounts all routers; lifespan hooks.
- `setup.py` — One-time process bootstrap (file store init, connection warmup).
- `mcp_server/`, `mcp_server_main.py` — Onyx-as-an-MCP-server (lets external agents call Onyx tools).

**Server / API**

- `server/` — FastAPI routers, one folder per feature (`server/<feature>/api.py`). See `backend/onyx/server/CLAUDE.md`.
- `auth/` — OAuth, SAML, API keys, fastapi-users integration.
- `access/` — Document-level access control checks.
- `error_handling/` — `OnyxError` + `OnyxErrorCode`. Always raise these, never `HTTPException` directly.

**Data layer**

- `db/` — SQLAlchemy ORM (`models.py` is huge — navigate by symbol). Sessions, multi-tenancy. See `backend/onyx/db/CLAUDE.md`.
- `key_value_store/` — Generic KV store for state, checkpoints.
- `redis/` — Per-process Redis connection pools.
- `cache/` — Redis-backed cache.
- `file_store/` — Local / cloud file storage. `file_processing/` — file parsing.

**Background work**

- `background/` — Celery workers (primary, light, heavy, docprocessing, docfetching, monitoring, user_file_processing, scheduled_tasks, beat). See `backend/onyx/background/CLAUDE.md`.

**Search & indexing**

- `connectors/` — 60+ pluggable data sources. `BaseConnector` in `interfaces.py`, registered in `factory.py` / `registry.py`. See `backend/onyx/connectors/CLAUDE.md`.
- `federated_connectors/` — External search connectors (query-time, no indexing).
- `indexing/` — Document chunking + index pipeline.
- `document_index/` — Vespa adapter, query building, index abstraction.

**LLM & AI**

- `llm/` — Provider wrappers (OpenAI, Anthropic, Bedrock), LiteLLM singleton, prompt caching. Every LLM call must open a tagged `LLMFlow` span — see `tracing/`.
- `tracing/` — `LLMFlow` registry, `llm_generation_span` / `traced_llm_call` helpers. Untagged calls show up as `UNTAGGED_INVOKE` in dashboards.
- `chat/` — Chat engine, message orchestration, prompt assembly.
- `prompts/` — Prompt templates.
- `secondary_llm_flows/` — Non-chat LLM uses (rephrasing, intent classification, etc.).
- `natural_language_processing/` — Tokenisers, embedding helpers.
- `tools/` — LLM tool implementations.
- `coding_agent/`, `deep_research/` — Agentic subsystems.

**Specialized features**

- `kg/` — Knowledge graph.
- `skills/` — SkiLLLayer / Trust-Packet authoring. Guardrails on Trust-Packet surfaces and `/app/skills` live in `backend/CLAUDE.md`.
- `onyxbot/` — Slack bot.
- `voice/`, `image_gen/` — Voice (STT/TTS) and image generation.
- `evals/` — Evaluation framework.
- `feature_flags/`, `hooks/` — Feature flag + hook system.
- `seeding/` — Bootstrap data.
- `configs/` — Runtime config.

## `backend/ee/onyx/` — Enterprise overlay

Mirrors a subset of `onyx/`. Loaded via `fetch_versioned_implementation()` —
when `ONYX_IS_EE_ENVIRONMENT=true` it imports from `ee/onyx/<module>` instead
of `onyx/<module>`, falling back to OSS if no EE variant exists. See
`backend/ee/CLAUDE.md`. Mirrored areas: `access/`, `auth/`, `background/`,
`configs/`, `connectors/`, `db/`, `document_index/`, `external_permissions/`,
`feature_flags/`, `hooks/`, `onyxbot/`, `prompts/`, `search/`,
`secondary_llm_flows/`, `server/`, `utils/`.

## Migrations & tests

- `backend/alembic/versions/` — 370 migration files. In `.agentignore` — read `backend/onyx/db/models.py` for schema, not the migrations.
- `backend/alembic_tenants/versions/` — Per-tenant migrations (multi-tenant deployments).
- `backend/tests/{unit,external_dependency_unit,integration,daily,regression,api}/` — Four real flavours of tests; commands differ. See `backend/CLAUDE.md` and the `scoped-tests` skill.

## Plan format

When writing into `plans/`, follow the four-section template:
**Issues to Address**, **Important Notes**, **Implementation Strategy**, **Tests**.
Skip _Timeline_ and _Rollback plan_ — they bit-rot fast and add noise.
