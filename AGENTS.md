# Agent Instructions

The authoritative agent guidance for this repo lives in the **`CLAUDE.md`
hierarchy** — a lean root `CLAUDE.md` plus area-local files under
`backend/`, `backend/onyx/<module>/`, `web/`, and `desktop/`. Tools that load
`CLAUDE.md` walk the directory tree and pick up local context automatically.

This file exists so that agents which look for `AGENTS.md` (e.g. OpenAI Codex)
still find a real pointer. **Read `CLAUDE.md` and `CODEBASE_MAP.md` first** —
both are at the repo root.

## Where the per-area conventions live

- Repo-wide gotchas + commands → root `CLAUDE.md`
- Directory map of the whole repo → `CODEBASE_MAP.md`
- Backend Python tooling, tests, error handling, LLM tracing → `backend/CLAUDE.md`
- Adding a connector → `backend/onyx/connectors/CLAUDE.md` + the `add-connector` skill
- Celery workers, queues, beat schedule → `backend/onyx/background/CLAUDE.md`
- DB sessions, multi-tenancy, migrations → `backend/onyx/db/CLAUDE.md` + the `db-migration` skill
- FastAPI routes, OnyxError handling → `backend/onyx/server/CLAUDE.md`
- Enterprise overlay (`fetch_versioned_implementation()`) → `backend/ee/CLAUDE.md`
- Frontend / Opal design system → `web/CLAUDE.md`

## Subagents and skills

Spawn subagents when parallelism or scoped exploration is useful — but the
`explorer` subagent at `.claude/agents/explorer.md` is preferred for mapping
an unfamiliar subsystem before editing (it's read-only by design).

The `scoped-tests`, `add-connector`, and `db-migration` skills auto-load when
your edits touch their `paths:` glob — let them. The `onyx-search` MCP exposes
`find_connector`, `find_route`, `find_task`, and `find_model` for AST-precise
navigation.
