# Codebase Structure

**Analysis Date:** 2026-05-18

## Directory Layout

```text
skiLLLayer_onyx/
|-- AGENTS.md                 # Project instructions for Codex and agents
|-- CONTRIBUTING.md           # Engineering best practices and contribution workflow
|-- README.md                 # Product and setup overview
|-- pyproject.toml            # Python tooling/dependency root
|-- uv.lock                   # Python dependency lockfile
|-- backend/                  # FastAPI backend, Celery workers, DB, migrations, model server
|-- web/                      # Next.js frontend application
|-- widget/                   # Embeddable widget package
|-- desktop/                  # Desktop app package
|-- cli/                      # CLI implementation
|-- docs/                     # Documentation
|-- deployment/               # Deployment and infrastructure artifacts
|-- examples/                 # Example configuration/usages
|-- extensions/               # Extension packages
|-- profiling/                # Profiling utilities and artifacts
|-- tools/                    # Repository tooling
|-- .planning/                # GSD planning and codebase mapping artifacts
|-- .github/                  # GitHub workflows and repository metadata
|-- .vscode/                  # Local editor/dev environment settings
|-- .devcontainer/            # Devcontainer configuration
|-- .cursor/                  # Cursor-specific repository metadata
`-- .gstack/                  # GStack project metadata
```

## Directory Purposes

**Root:**
- Purpose: Holds workspace-level instructions, contribution docs, Python dependency metadata, and top-level product packages.
- Contains: `AGENTS.md`, `CONTRIBUTING.md`, `README.md`, `pyproject.toml`, `uv.lock`, package directories.
- Key files: `AGENTS.md`, `CONTRIBUTING.md`, `pyproject.toml`, `uv.lock`

**`backend/`:**
- Purpose: Python backend workspace for API services, Celery workers, persistence, connectors, search/indexing, model server, and backend tests.
- Contains: `backend/onyx`, `backend/ee`, `backend/alembic`, `backend/alembic_tenants`, `backend/model_server`, `backend/tests`
- Key files: `backend/onyx/main.py`, `backend/ee/onyx/main.py`, `backend/onyx/db/models.py`, `backend/onyx/db/engine/sql_engine.py`

**`backend/onyx/`:**
- Purpose: Community Edition backend implementation and shared core for the app.
- Contains: API routes, domain logic, auth, chat, connectors, DB operations, document index, background workers, LLM integrations, tracing, MCP server.
- Key files: `backend/onyx/main.py`, `backend/onyx/ce.py`, `backend/onyx/utils/variable_functionality.py`, `backend/onyx/error_handling/exceptions.py`

**`backend/ee/onyx/`:**
- Purpose: Enterprise Edition overlay for APIs, background jobs, DB operations, auth, tenants, licensing, analytics, and EE-only features.
- Contains: `backend/ee/onyx/main.py`, `backend/ee/onyx/server`, `backend/ee/onyx/db`, `backend/ee/onyx/background`
- Key files: `backend/ee/onyx/main.py`, `backend/ee/onyx/server/auth_check.py`, `backend/ee/onyx/db`

**`backend/onyx/server/`:**
- Purpose: FastAPI route modules for backend product surfaces.
- Contains: Chat, manage/admin, documents, connectors, settings, auth, MCP, persona, query, and related routers.
- Key files: `backend/onyx/server/query_and_chat/chat_backend.py`, `backend/onyx/server/auth_check.py`, `backend/onyx/server/manage/main.py`

**`backend/ee/onyx/server/`:**
- Purpose: Enterprise-only FastAPI route modules and auth extensions.
- Contains: EE routers for analytics, query history, user groups, SCIM, enterprise connectors, token limits, licensing, and tenant flows.
- Key files: `backend/ee/onyx/main.py`, `backend/ee/onyx/server/auth_check.py`

**`backend/onyx/db/`:**
- Purpose: Core SQLAlchemy models, engine/session management, and DB operation modules.
- Contains: `backend/onyx/db/models.py`, `backend/onyx/db/engine`, domain DB helper files.
- Key files: `backend/onyx/db/models.py`, `backend/onyx/db/engine/sql_engine.py`

**`backend/ee/onyx/db/`:**
- Purpose: Enterprise-only DB operation modules.
- Contains: Domain files such as `backend/ee/onyx/db/analytics.py`, `backend/ee/onyx/db/license.py`, `backend/ee/onyx/db/scim.py`, `backend/ee/onyx/db/user_group.py`
- Key files: `backend/ee/onyx/db/analytics.py`, `backend/ee/onyx/db/license.py`, `backend/ee/onyx/db/user_group.py`

**`backend/alembic/`:**
- Purpose: Shared/public Postgres schema migrations.
- Contains: Alembic environment and revision files.
- Key files: `backend/alembic`

**`backend/alembic_tenants/`:**
- Purpose: Tenant/private-schema migrations for multi-tenant enterprise deployments.
- Contains: Alembic environment and private-schema revision files.
- Key files: `backend/alembic_tenants`

**`backend/onyx/background/`:**
- Purpose: Background processing implementation for connector sync, indexing, cleanup, monitoring, and user-file processing.
- Contains: Celery apps/configs/tasks, indexing orchestration, task utilities.
- Key files: `backend/onyx/background/celery/apps/app_base.py`, `backend/onyx/background/celery/apps/primary.py`, `backend/onyx/background/celery/tasks/beat_schedule.py`

**`backend/onyx/background/celery/`:**
- Purpose: Celery worker definitions and task modules.
- Contains: `backend/onyx/background/celery/apps`, `backend/onyx/background/celery/configs`, `backend/onyx/background/celery/tasks`
- Key files: `backend/onyx/background/celery/apps/docfetching.py`, `backend/onyx/background/celery/apps/docprocessing.py`, `backend/onyx/background/celery/configs/primary.py`

**`backend/onyx/background/celery/tasks/`:**
- Purpose: Celery task definitions grouped by workload.
- Contains: Beat schedule, connector cleanup, docfetching, docprocessing, monitoring, pruning, user-file processing, Vespa sync tasks.
- Key files: `backend/onyx/background/celery/tasks/beat_schedule.py`, `backend/onyx/background/celery/tasks/docfetching/tasks.py`, `backend/onyx/background/celery/tasks/docprocessing/tasks.py`

**`backend/onyx/chat/`:**
- Purpose: Chat turn processing, model/tool orchestration, streaming packet generation, and chat persistence helpers.
- Contains: Message processing, prompt/model logic, stream handling, README design notes.
- Key files: `backend/onyx/chat/process_message.py`, `backend/onyx/chat/README.md`

**`backend/onyx/tools/`:**
- Purpose: Runtime tool construction and tool implementations used by agents/chat.
- Contains: Tool constructor, tool interface/config models, search tool, custom tools, tool handlers.
- Key files: `backend/onyx/tools/tool_constructor.py`, `backend/onyx/tools/tool_implementations/search/search_tool.py`

**`backend/onyx/context/`:**
- Purpose: Search/retrieval context assembly.
- Contains: Search pipeline, filter construction, ACL-aware retrieval, chunk merging.
- Key files: `backend/onyx/context/search/pipeline.py`

**`backend/onyx/document_index/`:**
- Purpose: Vector/search index abstraction and concrete Vespa/OpenSearch implementations.
- Contains: Interfaces, factory, Vespa adapter, OpenSearch adapter.
- Key files: `backend/onyx/document_index/factory.py`, `backend/onyx/document_index/interfaces_new.py`, `backend/onyx/document_index/vespa/vespa_document_index.py`, `backend/onyx/document_index/opensearch/opensearch_document_index.py`

**`backend/onyx/indexing/`:**
- Purpose: Document indexing pipeline, chunk enrichment, embedding, vector write coordination, and indexing adapters.
- Contains: Pipeline modules, adapters, enrichment helpers, document-preparation logic.
- Key files: `backend/onyx/indexing/indexing_pipeline.py`, `backend/onyx/indexing/adapters/document_indexing_adapter.py`

**`backend/onyx/connectors/`:**
- Purpose: External source connector implementations and connector contracts.
- Contains: Connector interfaces, source-specific connector packages, connector models, credential helpers.
- Key files: `backend/onyx/connectors/interfaces.py`, `backend/onyx/connectors/models.py`

**`backend/onyx/llm/`:**
- Purpose: LLM abstractions, provider integrations, tracing wrappers, streaming/invoke utilities.
- Contains: Provider clients, model config helpers, tracing wrappers.
- Key files: `backend/onyx/llm/tracing_wrap.py`

**`backend/onyx/tracing/`:**
- Purpose: Model-call and operation tracing conventions.
- Contains: Flow registry and tracing span helpers.
- Key files: `backend/onyx/tracing/flows.py`

**`backend/onyx/auth/`:**
- Purpose: Authentication, authorization, permissions, and auth helpers.
- Contains: Permission maps, auth dependencies, provider-specific helpers.
- Key files: `backend/onyx/auth/permissions.py`

**`backend/onyx/error_handling/`:**
- Purpose: Standard backend exception and error-code system.
- Contains: `OnyxError`, error code registry, exception handler registration.
- Key files: `backend/onyx/error_handling/exceptions.py`, `backend/onyx/error_handling/error_codes.py`

**`backend/onyx/mcp_server/`:**
- Purpose: MCP server resources/tools exposed through FastAPI.
- Contains: MCP app setup, resources, tool registration.
- Key files: `backend/onyx/mcp_server/api.py`

**`backend/model_server/`:**
- Purpose: Model-serving sidecar code for embedding/rerank/model operations.
- Contains: Model server application and model utilities.
- Key files: `backend/model_server`

**`backend/tests/`:**
- Purpose: Backend unit, external dependency unit, and integration tests.
- Contains: `backend/tests/unit`, `backend/tests/external_dependency_unit`, `backend/tests/integration`, shared fixtures/utilities.
- Key files: `backend/tests/README.md`, `backend/tests/integration`, `backend/tests/external_dependency_unit`

**`web/`:**
- Purpose: Next.js frontend application and frontend tooling.
- Contains: App routes, providers, hooks, current UI component system, design system, tests, config.
- Key files: `web/AGENTS.md`, `web/next.config.js`, `web/src/app/layout.tsx`, `web/src/app/api/[...path]/route.ts`

**`web/src/app/`:**
- Purpose: Next.js app router pages, layouts, route handlers, and frontend API/MCP proxies.
- Contains: Route folders with `page.tsx`, shared `layout.tsx`, API route handlers, MCP proxy route.
- Key files: `web/src/app/layout.tsx`, `web/src/app/app/page.tsx`, `web/src/app/api/[...path]/route.ts`, `web/src/app/mcp/[[...path]]/route.ts`

**`web/src/refresh-pages/`:**
- Purpose: Current page-level React modules for refreshed app surfaces.
- Contains: Main app page and supporting page implementations.
- Key files: `web/src/refresh-pages/AppPage.tsx`

**`web/src/providers/`:**
- Purpose: React context/provider composition for app-wide frontend state.
- Contains: Settings, user, background, modal, sidebar, query controller, toast, and app provider composition.
- Key files: `web/src/providers/AppProvider.tsx`

**`web/src/hooks/`:**
- Purpose: Shared React hooks, usually one hook per file.
- Contains: SWR hooks, app behavior hooks, UI state hooks.
- Key files: `web/src/hooks`

**`web/src/lib/`:**
- Purpose: Frontend helpers, constants, generated clients, fetchers, utility modules.
- Contains: URL/runtime constants, fetch helpers, generated code, app utilities.
- Key files: `web/src/lib/constants.ts`, `web/src/lib/fetcher.ts`, `web/src/lib/generated`

**`web/lib/opal/src/`:**
- Purpose: Current design-system primitives for new frontend UI.
- Contains: Opal components and related UI primitives.
- Key files: `web/lib/opal/src`

**`web/src/refresh-components/`:**
- Purpose: Current production app-specific components that do not belong in Opal.
- Contains: Feature components for refreshed UI.
- Key files: `web/src/refresh-components`

**`web/src/sections/`:**
- Purpose: Frontend page sections.
- Contains: Section-level React modules.
- Key files: `web/src/sections`

**`web/src/layouts/`:**
- Purpose: Shared layout shells and structural frontend wrappers.
- Contains: Layout components.
- Key files: `web/src/layouts`

**`web/src/components/`:**
- Purpose: Legacy frontend component location.
- Contains: Older components.
- Key files: `web/src/components`

**`web/src/ee/`:**
- Purpose: Enterprise-only frontend modules.
- Contains: EE frontend features and gates.
- Key files: `web/src/ee`

**`web/tests/e2e/`:**
- Purpose: Playwright end-to-end tests against full Onyx services.
- Contains: TypeScript Playwright specs.
- Key files: `web/tests/e2e`

**`widget/`:**
- Purpose: Embeddable widget package.
- Contains: Widget source and package config.
- Key files: `widget/src/index.ts`, `widget/package.json`

**`desktop/`:**
- Purpose: Desktop application package.
- Contains: Desktop app source, package config, desktop runtime assets.
- Key files: `desktop/src/index.html`, `desktop/package.json`

**`cli/`:**
- Purpose: Command-line client package.
- Contains: Go entry point and Python package metadata.
- Key files: `cli/main.go`, `cli/pyproject.toml`

**`deployment/`:**
- Purpose: Deployment manifests and infrastructure support.
- Contains: Deployment configs/scripts.
- Key files: `deployment`

**`docs/`:**
- Purpose: Product, developer, and operational documentation.
- Contains: Markdown documentation and assets.
- Key files: `docs`

**`.planning/`:**
- Purpose: GSD planning state, milestone/phase artifacts, and codebase maps.
- Contains: Planning documents and generated codebase analysis.
- Key files: `.planning/codebase/ARCHITECTURE.md`, `.planning/codebase/STRUCTURE.md`

## Key File Locations

**Entry Points:**
- `backend/onyx/main.py`: CE FastAPI app construction, lifespan, middleware, router registration, ASGI export.
- `backend/ee/onyx/main.py`: EE app overlay, enterprise middleware, EE router registration.
- `web/src/app/layout.tsx`: Global Next.js layout and top-level frontend providers.
- `web/src/app/app/page.tsx`: Main application route.
- `web/src/app/api/[...path]/route.ts`: Browser-to-backend API proxy.
- `web/src/app/mcp/[[...path]]/route.ts`: Browser-to-MCP backend proxy.
- `backend/onyx/mcp_server/api.py`: MCP FastAPI/ASGI app.
- `backend/onyx/background/celery/apps/primary.py`: Primary Celery worker app.
- `backend/onyx/background/celery/apps/docfetching.py`: Docfetching Celery worker app.
- `backend/onyx/background/celery/apps/docprocessing.py`: Docprocessing Celery worker app.
- `widget/src/index.ts`: Widget package entry.
- `desktop/src/index.html`: Desktop app shell entry.
- `cli/main.go`: CLI entry point.

**Configuration:**
- `AGENTS.md`: Repository-wide agent and architecture rules.
- `web/AGENTS.md`: Frontend-specific conventions and component placement rules.
- `pyproject.toml`: Root Python tooling/dependency configuration.
- `uv.lock`: Python dependency lockfile.
- `web/next.config.js`: Next.js output, headers, rewrites, redirects, image config, Sentry config.
- `web/src/lib/constants.ts`: Frontend runtime constants, backend URLs, and EE flags.
- `backend/onyx/background/celery/configs/primary.py`: Primary Celery worker config.
- `backend/onyx/background/celery/configs/docfetching.py`: Docfetching worker config.
- `backend/onyx/background/celery/configs/docprocessing.py`: Docprocessing worker config.
- `backend/onyx/background/celery/tasks/beat_schedule.py`: Periodic Celery task schedule.

**Core Logic:**
- `backend/onyx/server/query_and_chat/chat_backend.py`: Chat API endpoints and streaming response handling.
- `backend/onyx/chat/process_message.py`: Chat turn execution and persistence.
- `backend/onyx/tools/tool_constructor.py`: Runtime tool construction.
- `backend/onyx/tools/tool_implementations/search/search_tool.py`: Search tool implementation.
- `backend/onyx/context/search/pipeline.py`: Search pipeline and result merging.
- `backend/onyx/indexing/indexing_pipeline.py`: Document indexing pipeline.
- `backend/onyx/indexing/adapters/document_indexing_adapter.py`: DB/vector indexing adapter.
- `backend/onyx/document_index/factory.py`: Vector index factory.
- `backend/onyx/document_index/interfaces_new.py`: Document index interface contracts.
- `backend/onyx/connectors/interfaces.py`: Connector interface contracts.
- `backend/onyx/db/models.py`: SQLAlchemy ORM models.
- `backend/onyx/db/engine/sql_engine.py`: SQL engine and session helpers.
- `backend/onyx/error_handling/exceptions.py`: Standard backend exception type.
- `backend/onyx/auth/permissions.py`: Permission resolution.
- `backend/onyx/tracing/flows.py`: LLM/model operation tracing registry.
- `web/src/refresh-pages/AppPage.tsx`: Main frontend application page.
- `web/src/providers/AppProvider.tsx`: Frontend provider composition.
- `web/src/lib/fetcher.ts`: Frontend fetch/error helpers.
- `web/src/ce.tsx`: Frontend CE/EE component gate.

**Testing:**
- `backend/tests/unit`: Backend unit tests with external interactions mocked.
- `backend/tests/external_dependency_unit`: Backend tests that can call external dependencies while invoking functions directly.
- `backend/tests/integration`: Integration tests against a real Onyx deployment.
- `backend/tests/README.md`: Backend test fixture and pattern guidance.
- `web/tests/e2e`: Playwright end-to-end tests.
- `web/jest.setup.js`: Frontend Jest setup.

**Migrations:**
- `backend/alembic`: Shared/public schema migrations.
- `backend/alembic_tenants`: Tenant/private schema migrations.

**Generated Code:**
- `web/src/lib/generated`: Generated frontend clients/types.
- `backend/generated`: Generated backend artifacts.

## Naming Conventions

**Files:**
- Backend Python modules use snake_case: `backend/onyx/chat/process_message.py`, `backend/onyx/background/indexing/run_docfetching.py`.
- Backend route modules commonly use domain names or `api.py`: `backend/onyx/server/query_and_chat/chat_backend.py`, `backend/ee/onyx/server/query_history/api.py`.
- Backend DB operation modules are domain-named: `backend/ee/onyx/db/analytics.py`, `backend/ee/onyx/db/license.py`, `backend/ee/onyx/db/user_group.py`.
- Celery task modules live under a workload folder named `tasks.py`: `backend/onyx/background/celery/tasks/docfetching/tasks.py`.
- Celery worker apps/configs are paired by worker name: `backend/onyx/background/celery/apps/docprocessing.py`, `backend/onyx/background/celery/configs/docprocessing.py`.
- React components use PascalCase `.tsx`: `web/src/refresh-pages/AppPage.tsx`, `web/src/providers/AppProvider.tsx`.
- React hooks use `useX` naming and should live one hook per file under `web/src/hooks`: `web/src/hooks`.
- Next.js routes use app-router filenames: `page.tsx`, `layout.tsx`, `route.ts`.
- Shared frontend types use `interfaces.ts` where they are broader than one component; component props should stay near the component per `web/AGENTS.md`.
- Backend tests use `test_*.py` naming under `backend/tests`.
- Playwright specs live under `web/tests/e2e` and use TypeScript spec naming.

**Directories:**
- CE backend code belongs in `backend/onyx/<domain>`.
- EE backend code mirrors CE domains under `backend/ee/onyx/<domain>`.
- Backend API routes belong under `backend/onyx/server/<area>` or `backend/ee/onyx/server/<area>`.
- Backend DB operations belong under `backend/onyx/db` or `backend/ee/onyx/db`.
- Celery tasks belong under `backend/onyx/background/celery/tasks/<workload>`.
- Connector implementations belong under `backend/onyx/connectors/<source>`.
- Current frontend primitives belong under `web/lib/opal/src`.
- Current product components belong under `web/src/refresh-components`, `web/src/sections`, or `web/src/layouts`.
- Next.js route surfaces belong under `web/src/app/<route>`.

## Where to Add New Code

**New Backend API:**
- Primary code: `backend/onyx/server/<feature>/api.py` or an existing route module under `backend/onyx/server`
- EE code: `backend/ee/onyx/server/<feature>/api.py`
- Registration: `backend/onyx/main.py` for CE/shared routes, `backend/ee/onyx/main.py` for EE-only routes
- DB operations: `backend/onyx/db/<feature>.py` or `backend/ee/onyx/db/<feature>.py`
- Tests: `backend/tests/integration` for deployment-level behavior, `backend/tests/external_dependency_unit` for direct function tests with real dependencies, `backend/tests/unit` for isolated pure logic

**New Backend Model or Migration:**
- Models: `backend/onyx/db/models.py`
- Shared/public migration: `backend/alembic`
- Tenant/private migration: `backend/alembic_tenants`
- DB helpers: `backend/onyx/db/<domain>.py` or `backend/ee/onyx/db/<domain>.py`

**New Celery Task:**
- Task implementation: `backend/onyx/background/celery/tasks/<workload>/tasks.py`
- Worker app/config: `backend/onyx/background/celery/apps/<worker>.py`, `backend/onyx/background/celery/configs/<worker>.py`
- Beat schedule: `backend/onyx/background/celery/tasks/beat_schedule.py`
- EE task implementation: `backend/ee/onyx/background/celery/tasks/<workload>/tasks.py`
- Required pattern: use `@shared_task`, put tasks under the Celery task tree, and supply `expires=` when enqueueing.

**New Connector:**
- Interface implementation: `backend/onyx/connectors/<source>/`
- Shared connector contracts: `backend/onyx/connectors/interfaces.py`
- Shared connector models: `backend/onyx/connectors/models.py`
- Connector DB/config behavior: `backend/onyx/db` and relevant server modules under `backend/onyx/server`

**New Search or Indexing Behavior:**
- Search flow: `backend/onyx/context/search`
- Tool behavior: `backend/onyx/tools/tool_implementations/search`
- Tool construction/config: `backend/onyx/tools/tool_constructor.py`
- Index abstraction: `backend/onyx/document_index/interfaces_new.py`
- Backend-specific index code: `backend/onyx/document_index/vespa` or `backend/onyx/document_index/opensearch`
- Indexing pipeline: `backend/onyx/indexing`

**New Chat, Agent, or Tool Behavior:**
- Chat pipeline: `backend/onyx/chat`
- API surface: `backend/onyx/server/query_and_chat`
- Tool implementation: `backend/onyx/tools/tool_implementations/<tool>`
- Tool construction: `backend/onyx/tools/tool_constructor.py`
- LLM/model tracing: add an enum in `backend/onyx/tracing/flows.py` before instrumenting the operation.

**New Frontend Route/Page:**
- Route entry: `web/src/app/<route>/page.tsx`
- Page implementation: `web/src/refresh-pages` when the page is part of the refreshed app pattern
- Layout shell: `web/src/layouts`
- Data fetching: `web/src/hooks/useX.ts` or feature-specific hook modules using SWR
- API calls: frontend should call `/api/...` so requests pass through `web/src/app/api/[...path]/route.ts`

**New Frontend Component/Module:**
- Design-system primitive: `web/lib/opal/src`
- Product component: `web/src/refresh-components`
- Page section: `web/src/sections`
- Layout wrapper: `web/src/layouts`
- Avoid for new work: `web/src/components`

**New Frontend Utility:**
- Shared helper: `web/src/lib`
- Runtime constant: `web/src/lib/constants.ts`
- Fetch helper: `web/src/lib/fetcher.ts`
- Shared type: feature-local `interfaces.ts` or existing generated types under `web/src/lib/generated`

**New Widget Behavior:**
- Implementation: `widget/src`
- Entry point: `widget/src/index.ts`

**New Desktop Behavior:**
- Implementation: `desktop/src`
- Package config: `desktop/package.json`

**New CLI Behavior:**
- Go entry/commands: `cli/main.go`
- Python CLI/package metadata: `cli/pyproject.toml`

**Utilities:**
- Shared backend helpers: choose the domain package under `backend/onyx/<domain>` rather than creating top-level utility buckets.
- Shared frontend helpers: `web/src/lib`
- Repository tooling: `tools`

## Special Directories

**`.planning/`:**
- Purpose: GSD planning state and generated codebase mapping docs.
- Generated: Yes
- Committed: Project-dependent; do not edit outside assigned planning docs during codebase mapping.

**`backend/generated`:**
- Purpose: Generated backend artifacts.
- Generated: Yes
- Committed: Present in repo.

**`web/src/lib/generated`:**
- Purpose: Generated frontend clients/types.
- Generated: Yes
- Committed: Present in repo.

**`backend/keys`:**
- Purpose: Key/certificate-related backend fixtures or runtime support files.
- Generated: Mixed
- Committed: Present in repo; do not read or quote secret/private key material.

**`web/lib/opal/src`:**
- Purpose: Current frontend design-system source.
- Generated: No
- Committed: Yes

**`web/src/components`:**
- Purpose: Legacy component tree.
- Generated: No
- Committed: Yes; avoid adding new UI here.

**`deployment`:**
- Purpose: Deployment and infrastructure artifacts.
- Generated: Mixed
- Committed: Yes

**`.github`:**
- Purpose: GitHub repository automation and metadata.
- Generated: No
- Committed: Yes

**`.devcontainer`:**
- Purpose: Devcontainer setup.
- Generated: No
- Committed: Yes

**`.vscode`:**
- Purpose: Editor and local development configuration.
- Generated: No
- Committed: Yes

---

*Structure analysis: 2026-05-18*
