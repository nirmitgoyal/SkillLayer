<!-- refreshed: 2026-05-18 -->
# Architecture

**Analysis Date:** 2026-05-18

## System Overview

```text
+------------------------------------------------------------------+
|                         Client Surfaces                          |
+----------------------+----------------------+--------------------+
| Next.js web app      | Embedded widget      | Desktop / CLI      |
| `web/src/app`        | `widget/src`         | `desktop`, `cli`   |
+----------+-----------+----------+-----------+---------+----------+
           |                      |                     |
           v                      v                     v
+------------------------------------------------------------------+
|                     Web/API Proxy and Routing                    |
| `web/src/app/api/[...path]/route.ts`, `web/src/app/mcp`          |
+------------------------------------------------------------------+
           |
           v
+------------------------------------------------------------------+
|                        FastAPI Backend                           |
| CE app: `backend/onyx/main.py`                                   |
| EE overlay: `backend/ee/onyx/main.py`                            |
+----------+---------------+--------------------+------------------+
           |               |                    |
           v               v                    v
+----------------+ +--------------------+ +------------------------+
| Chat / Tools   | | Search / Indexing  | | Connectors / Workers   |
| `backend/onyx/ | | `backend/onyx/     | | `backend/onyx/         |
| chat`, `tools` | | context`, `indexing`| | connectors`, `background`|
+----------------+ +--------------------+ +------------------------+
           |               |                    |
           v               v                    v
+------------------------------------------------------------------+
|                     Shared Persistence Layer                      |
| Postgres: `backend/onyx/db`                                      |
| Redis/Celery: `backend/onyx/background/celery`                   |
| Vector index: `backend/onyx/document_index`                      |
+------------------------------------------------------------------+
           |
           v
+------------------------------------------------------------------+
|                     External Model and Data APIs                  |
| LLMs: `backend/onyx/llm`, tracing in `backend/onyx/tracing`      |
| Sources: `backend/onyx/connectors`, EE sources in `backend/ee`   |
+------------------------------------------------------------------+
```

## Component Responsibilities

| Component | Responsibility | File |
|-----------|----------------|------|
| CE FastAPI app | Creates the base API server, lifespan, middleware, route registration, auth route selection, CORS, metrics, and exception handlers. | `backend/onyx/main.py` |
| EE FastAPI overlay | Enables enterprise mode, wraps the CE app lifespan, seeds EE data, adds tenant/license middleware, and registers EE routers. | `backend/ee/onyx/main.py` |
| Versioned implementation loader | Chooses `ee.<module>` implementations when enterprise mode is active and falls back to CE modules. | `backend/onyx/utils/variable_functionality.py` |
| Web app router | Defines Next.js application routes and layouts. | `web/src/app` |
| Web API proxy | Forwards browser calls through the web server to backend services, preserving headers and streamed bodies. | `web/src/app/api/[...path]/route.ts` |
| MCP proxy | Proxies MCP requests from the web app in development or when explicitly enabled. | `web/src/app/mcp/[[...path]]/route.ts` |
| App provider tree | Composes frontend settings, user, background, modal, sidebar, query-controller, and toast providers. | `web/src/providers/AppProvider.tsx` |
| Main chat surface | Coordinates app-page state, chat/session creation, redirect behavior, document sets, projects, assistants, and query submission. | `web/src/refresh-pages/AppPage.tsx` |
| Chat API backend | Handles chat session CRUD and `send-chat-message` streaming/non-streaming responses. | `backend/onyx/server/query_and_chat/chat_backend.py` |
| Chat processing pipeline | Builds chat turns, runs model/tool execution, streams packets, persists messages, and coordinates short-lived DB sessions. | `backend/onyx/chat/process_message.py` |
| Tool construction | Builds runtime tools such as search tools from DB-backed configs and current search settings. | `backend/onyx/tools/tool_constructor.py` |
| Search tool | Implements the agent search tool stages around query formulation, retrieval, reranking, and answer context. | `backend/onyx/tools/tool_implementations/search/search_tool.py` |
| Search pipeline | Builds filters, applies ACL/filter constraints, retrieves chunks, and merges ranked results. | `backend/onyx/context/search/pipeline.py` |
| Document index factory | Selects Vespa or OpenSearch index pairs for retrieval and write paths. | `backend/onyx/document_index/factory.py` |
| Indexing pipeline | Chunks/enriches documents, embeds chunks, writes vectors, and updates document/indexing state. | `backend/onyx/indexing/indexing_pipeline.py` |
| Indexing adapter | Bridges DB state, document locking, enrichment preparation, vector writes, and post-index state updates. | `backend/onyx/indexing/adapters/document_indexing_adapter.py` |
| Connector interfaces | Defines source connector protocols for load, poll, OAuth, credentialed, event, and permission-sync connectors. | `backend/onyx/connectors/interfaces.py` |
| Celery app base | Supplies tenant-aware task behavior, publish/postrun hooks, logging-context reset, and taskset cleanup. | `backend/onyx/background/celery/apps/app_base.py` |
| Celery primary app | Initializes shared worker dependencies and coordinates system-wide background tasks. | `backend/onyx/background/celery/apps/primary.py` |
| Docfetching worker | Fetches source documents and dispatches batches to docprocessing. | `backend/onyx/background/celery/apps/docfetching.py` |
| Docprocessing worker | Loads stored batches, builds embedders/indices, and runs indexing for document batches. | `backend/onyx/background/celery/apps/docprocessing.py` |
| Beat schedule | Defines periodic Celery tasks and their expiration defaults. | `backend/onyx/background/celery/tasks/beat_schedule.py` |
| SQL engine/session layer | Owns database engine lifecycle, schema translation, tenant-aware sessions, and FastAPI DB dependencies. | `backend/onyx/db/engine/sql_engine.py` |
| ORM models | Defines core SQLAlchemy tables for connectors, credentials, search settings, index attempts, chat sessions, messages, tools, and model configs. | `backend/onyx/db/models.py` |
| Error handling | Defines standard `OnyxError` exception shape and FastAPI exception registration. | `backend/onyx/error_handling/exceptions.py` |
| Error code registry | Defines stable backend error codes for authentication, authorization, validation, upstream, and internal failures. | `backend/onyx/error_handling/error_codes.py` |
| Permission resolution | Maps roles to effective permissions and exposes permission dependency helpers. | `backend/onyx/auth/permissions.py` |
| LLM flow registry | Central registry for generation-span tags used by LLM, embedding, rerank, image, voice, and intent calls. | `backend/onyx/tracing/flows.py` |
| MCP server | Exposes MCP resources/tools as a FastAPI-mounted ASGI app with token verification. | `backend/onyx/mcp_server/api.py` |

## Pattern Overview

**Overall:** Modular monolith with CE/EE overlay, FastAPI service layer, Next.js frontend proxy, Celery background pipeline, SQLAlchemy persistence, and pluggable search/model/source adapters.

**Key Characteristics:**
- Use CE modules in `backend/onyx` as the default implementation and place enterprise-only extensions under `backend/ee/onyx`.
- Register backend routers centrally from `backend/onyx/main.py` or `backend/ee/onyx/main.py`; do not create independent API entry points for product routes.
- Route browser API calls through `web/src/app/api/[...path]/route.ts` so local and production behavior share the same frontend-facing path shape.
- Keep database operations in `backend/onyx/db` or `backend/ee/onyx/db`, with SQLAlchemy models in `backend/onyx/db/models.py`.
- Use Celery task packages under `backend/onyx/background/celery/tasks` and worker apps/configs under `backend/onyx/background/celery/apps` and `backend/onyx/background/celery/configs`.
- Use short-lived DB sessions around long-running chat, indexing, LLM, and vector operations.
- Tag every new LLM, embedding, rerank, image, voice, or intent-classification call with an `LLMFlow` value from `backend/onyx/tracing/flows.py`.

## Layers

**Frontend Application Layer:**
- Purpose: Render the user experience, manage client-side app state, and call backend APIs through frontend routes.
- Location: `web/src/app`, `web/src/refresh-pages`, `web/src/providers`, `web/src/hooks`, `web/src/lib`
- Contains: Next.js routes, layouts, providers, SWR hooks, page modules, fetch helpers, and frontend constants.
- Depends on: Opal components in `web/lib/opal/src`, generated clients/types in `web/src/lib/generated`, API proxy routes in `web/src/app/api/[...path]/route.ts`.
- Used by: Browser users, Playwright tests in `web/tests/e2e`, embedded/product flows.

**Frontend Component System:**
- Purpose: Provide reusable UI primitives and production feature components.
- Location: `web/lib/opal/src`, `web/src/refresh-components`, `web/src/sections`, `web/src/layouts`
- Contains: Opal design-system components, app-specific components, sections, and layout shells.
- Depends on: Tailwind, TypeScript, React, and icons/components allowed by `web/AGENTS.md`.
- Used by: `web/src/app`, `web/src/refresh-pages`, `web/src/ee`.

**Frontend Proxy Layer:**
- Purpose: Forward frontend-originating requests to backend services while preserving auth headers, cookies, and streamed responses.
- Location: `web/src/app/api/[...path]/route.ts`, `web/src/app/mcp/[[...path]]/route.ts`
- Contains: HTTP method exports, request forwarding, backend URL builders, cookie forwarding, and proxy error handling.
- Depends on: `INTERNAL_URL` and `MCP_INTERNAL_URL` from `web/src/lib/constants.ts`.
- Used by: Frontend fetchers and browser clients.

**FastAPI Composition Layer:**
- Purpose: Construct CE and EE backend ASGI apps, initialize runtime dependencies, add middleware, and include routers.
- Location: `backend/onyx/main.py`, `backend/ee/onyx/main.py`
- Contains: Lifespan functions, middleware setup, Sentry/tracing initialization, route registration, auth mode branching, and operation-ID generation.
- Depends on: Router modules under `backend/onyx/server`, EE routers under `backend/ee/onyx/server`, SQL engine, Redis/index checks, auth configuration, tracing, and error handlers.
- Used by: Uvicorn, deployment services, integration tests, and local backend server processes.

**API / Server Layer:**
- Purpose: Expose backend product capabilities as authenticated FastAPI endpoints.
- Location: `backend/onyx/server`, `backend/ee/onyx/server`
- Contains: Routers for chat, documents, personas, manage/admin flows, auth, connectors, settings, MCP, and EE-only APIs.
- Depends on: DB operation modules, permission dependencies, Pydantic contracts, service modules, background task dispatchers, and error handling.
- Used by: Web proxy, CLI/desktop clients, integration tests, internal services.

**Domain / Service Layer:**
- Purpose: Implement chat, search, indexing, connectors, LLM operations, permissions, and model/tool orchestration.
- Location: `backend/onyx/chat`, `backend/onyx/context`, `backend/onyx/tools`, `backend/onyx/indexing`, `backend/onyx/connectors`, `backend/onyx/llm`, `backend/onyx/auth`
- Contains: Pipelines, adapters, domain helpers, provider clients, business rules, and tool implementations.
- Depends on: SQLAlchemy sessions, document index abstractions, Redis/cache utilities, tracing, model configs, and connector credentials.
- Used by: API routes, Celery tasks, MCP server tools, EE overlays.

**Persistence Layer:**
- Purpose: Own relational schema, tenant-aware sessions, migration targets, and DB operation boundaries.
- Location: `backend/onyx/db`, `backend/ee/onyx/db`, `backend/alembic`, `backend/alembic_tenants`
- Contains: SQLAlchemy models, DB helper modules, SQL engine/session factories, migrations, and EE data operations.
- Depends on: Postgres, SQLAlchemy, tenant context, Alembic, encrypted column helpers.
- Used by: API routes, services, Celery workers, auth, indexing, chat, connectors.

**Vector Index Layer:**
- Purpose: Abstract retrieval/write operations over Vespa or OpenSearch.
- Location: `backend/onyx/document_index`
- Contains: Document index interfaces, factory selection, Vespa implementation, OpenSearch implementation, deletion/update/indexing methods, and index-pair abstractions.
- Depends on: Search backend configuration, tenant state, index metadata, and document/chunk models.
- Used by: Search pipeline, indexing pipeline, tool construction, startup health checks.

**Background Processing Layer:**
- Purpose: Run asynchronous source sync, indexing, pruning, monitoring, cleanup, and periodic tasks.
- Location: `backend/onyx/background`, `backend/ee/onyx/background`
- Contains: Celery apps, configs, task modules, beat schedules, indexing coordination, user-file processing, monitoring, and cleanup tasks.
- Depends on: Redis broker/state, Postgres, document index, connector implementations, tenant-aware task context.
- Used by: API-triggered background jobs, beat scheduler, connector syncs, indexing jobs, monitoring.

**External Integration Layer:**
- Purpose: Connect to external data sources, LLM providers, model server, file storage, observability, and auth providers.
- Location: `backend/onyx/connectors`, `backend/onyx/llm`, `backend/model_server`, `backend/onyx/file_store`, `backend/onyx/server/auth`, `backend/ee/onyx/server/saml`, `backend/onyx/tracing`
- Contains: Provider clients, connector clients, LiteLLM/model abstractions, file-store adapters, auth/OAuth/SAML flows, tracing wrappers.
- Depends on: Environment configuration, encrypted credentials, provider SDKs, HTTP clients, storage backends.
- Used by: Domain layer, API layer, Celery workers.

## Data Flow

### Primary Chat Request Path

1. Browser renders the main app route from `web/src/app/app/page.tsx:1` and `web/src/refresh-pages/AppPage.tsx:112`.
2. App providers establish settings, user, modal, sidebar, query controller, and toast state in `web/src/providers/AppProvider.tsx:38`.
3. Client fetches backend data through SWR/fetch helpers in `web/src/lib/fetcher.ts:45`.
4. API requests go through the Next proxy in `web/src/app/api/[...path]/route.ts:63`, which targets `INTERNAL_URL` from `web/src/lib/constants.ts:1`.
5. FastAPI dispatches to registered chat routes from `backend/onyx/main.py:467` and the chat router prefix in `backend/onyx/server/query_and_chat/chat_backend.py:110`.
6. `/send-chat-message` validates session and request state in `backend/onyx/server/query_and_chat/chat_backend.py:523`.
7. Streaming requests return a `StreamingResponse` from `backend/onyx/server/query_and_chat/chat_backend.py:656`.
8. Chat processing builds/runs the turn in `backend/onyx/chat/process_message.py:1426` and dispatches models/tools through `_run_models` in `backend/onyx/chat/process_message.py:1449`.
9. Tool construction pulls current search settings and document index state in `backend/onyx/tools/tool_constructor.py:178`.
10. Search requests run through `backend/onyx/context/search/pipeline.py:269` and index implementations from `backend/onyx/document_index/factory.py:96`.
11. Completed chat turns are persisted with a short-lived session in `backend/onyx/chat/process_message.py:1662`.

### Connector Indexing Path

1. Beat periodically triggers indexing checks from `backend/onyx/background/celery/tasks/beat_schedule.py:66`.
2. `check_for_indexing` enters docprocessing task logic in `backend/onyx/background/celery/tasks/docprocessing/tasks.py:838`.
3. Docfetching tasks use `docfetching_proxy_task` in `backend/onyx/background/celery/tasks/docfetching/tasks.py:311`.
4. Source batches are stored and dispatched to docprocessing from `backend/onyx/background/indexing/run_docfetching.py:755`.
5. Docprocessing loads stored batches in `backend/onyx/background/celery/tasks/docprocessing/tasks.py:1565`.
6. Docprocessing builds embedders and document-index handles in `backend/onyx/background/celery/tasks/docprocessing/tasks.py:1622`.
7. The indexing pipeline chunks, enriches, embeds, and writes to the vector DB in `backend/onyx/indexing/indexing_pipeline.py:1294`.
8. The document indexing adapter updates relational state before and after vector writes in `backend/onyx/indexing/adapters/document_indexing_adapter.py:55`.
9. Vespa writes are implemented by `backend/onyx/document_index/vespa/vespa_document_index.py:639`; OpenSearch writes are implemented by `backend/onyx/document_index/opensearch/opensearch_document_index.py:377`.

### Backend Startup Path

1. `backend/onyx/main.py:433` creates the FastAPI application.
2. The CE lifespan validates cache/vector dependencies and initializes SQL engines in `backend/onyx/main.py:312`.
3. Error handlers and request middleware are registered in `backend/onyx/main.py:443` and `backend/onyx/main.py:660`.
4. CE routers are included in `backend/onyx/main.py:467`.
5. Auth-specific routers are included based on `AUTH_TYPE` in `backend/onyx/main.py:539`.
6. When EE is enabled, `backend/ee/onyx/main.py:79` switches to enterprise mode and wraps the base app.
7. EE routers and middleware are added in `backend/ee/onyx/main.py:88` and `backend/ee/onyx/main.py:130`.
8. The final ASGI app is exported from `backend/onyx/main.py:707`.

### MCP Request Path

1. Frontend MCP requests enter `web/src/app/mcp/[[...path]]/route.ts:10`.
2. The frontend proxy only permits MCP proxying in development or when enabled by override in `web/src/app/mcp/[[...path]]/route.ts:57`.
3. The backend MCP app is created with a FastMCP server and token verifier in `backend/onyx/mcp_server/api.py:26`.
4. Resources and tools are registered through import side effects in `backend/onyx/mcp_server/api.py:38`.
5. The MCP ASGI app is mounted into FastAPI in `backend/onyx/mcp_server/api.py:46`.

**State Management:**
- Frontend request/cache state uses SWR and React providers, with provider composition centralized in `web/src/providers/AppProvider.tsx`.
- Backend request state uses FastAPI dependencies, SQLAlchemy sessions from `backend/onyx/db/engine/sql_engine.py`, context variables for tenant/task state, Redis for Celery coordination, and Postgres for durable state.
- Long-running chat/indexing flows avoid holding one DB session across external calls by reopening scoped sessions near persistence boundaries.
- Celery tasks carry tenant context through `TenantAwareTask` in `backend/onyx/background/celery/apps/app_base.py`.

## Key Abstractions

**CE/EE Versioned Modules:**
- Purpose: Allow enterprise implementations to override or extend community behavior without forking every call site.
- Examples: `backend/onyx/utils/variable_functionality.py`, `backend/ee/onyx/main.py`, `backend/onyx/ce.py`, `web/src/ce.tsx`
- Pattern: Runtime enterprise flag plus dynamic imports from `ee.<module>` with CE fallback.

**FastAPI Routers:**
- Purpose: Group HTTP endpoints by product area and register them through central app composition.
- Examples: `backend/onyx/server/query_and_chat/chat_backend.py`, `backend/onyx/server/manage/main.py`, `backend/ee/onyx/server/query_history/api.py`
- Pattern: Define `APIRouter`, attach dependencies for private endpoints, include from app entry point.

**OnyxError:**
- Purpose: Standardize backend error responses as `{"error_code": "...", "detail": "..."}`.
- Examples: `backend/onyx/error_handling/exceptions.py`, `backend/onyx/error_handling/error_codes.py`
- Pattern: Raise `OnyxError(OnyxErrorCode.X, ...)` from new business logic instead of creating ad hoc HTTP errors.

**SQL Engine and Tenant Sessions:**
- Purpose: Centralize SQLAlchemy engine creation, session construction, and tenant schema translation.
- Examples: `backend/onyx/db/engine/sql_engine.py`, `backend/onyx/db/models.py`, `backend/ee/onyx/db`
- Pattern: Use session helpers/dependencies; put DB operation functions in DB modules.

**Connector Interfaces:**
- Purpose: Normalize source integrations around load, poll, credential, OAuth, event, and permission-sync capabilities.
- Examples: `backend/onyx/connectors/interfaces.py`, `backend/onyx/connectors/models.py`, `backend/onyx/connectors/google_drive`
- Pattern: Implement the narrow connector interface required by the source type and keep credentials behind connector credential models/providers.

**DocumentIndex Interface:**
- Purpose: Hide Vespa/OpenSearch backend differences from search and indexing flows.
- Examples: `backend/onyx/document_index/interfaces_new.py`, `backend/onyx/document_index/factory.py`, `backend/onyx/document_index/vespa/vespa_document_index.py`, `backend/onyx/document_index/opensearch/opensearch_document_index.py`
- Pattern: Use factory functions for retrieval/write pairs; do not bind feature code directly to a concrete index backend unless implementing the backend itself.

**Search Tool:**
- Purpose: Expose enterprise-search retrieval as an agent/tool capability with generated queries, filters, reranking, and answer context.
- Examples: `backend/onyx/tools/tool_implementations/search/search_tool.py`, `backend/onyx/tools/tool_constructor.py`, `backend/onyx/context/search/pipeline.py`
- Pattern: Construct tools from DB-backed configs and current search settings, then run the shared search pipeline.

**Celery Worker Apps:**
- Purpose: Separate background workloads into task-specific worker processes while sharing tenant-aware task behavior.
- Examples: `backend/onyx/background/celery/apps/primary.py`, `backend/onyx/background/celery/apps/docfetching.py`, `backend/onyx/background/celery/apps/docprocessing.py`, `backend/onyx/background/celery/configs`
- Pattern: Worker app imports shared config, registers task packages, initializes shared dependencies in worker lifecycle signals.

**LLMFlow:**
- Purpose: Provide stable operation-level tracing tags for LLM/model invocations.
- Examples: `backend/onyx/tracing/flows.py`, `backend/onyx/llm/tracing_wrap.py`
- Pattern: Add an enum value for a new operation and wrap provider calls with `llm_generation_span` or `traced_llm_call`.

**Opal and Refresh Components:**
- Purpose: Provide the current frontend design-system and production component locations.
- Examples: `web/lib/opal/src`, `web/src/refresh-components`, `web/src/sections`, `web/src/layouts`, `web/AGENTS.md`
- Pattern: Add new UI to Opal or refresh component locations; avoid new code in legacy `web/src/components`.

## Entry Points

**Backend API Server:**
- Location: `backend/onyx/main.py`
- Triggers: Uvicorn/import of the ASGI `app`, local backend runs, deployment services.
- Responsibilities: Initialize services, register routers, add middleware and exception handlers, export ASGI app.

**Enterprise Backend Overlay:**
- Location: `backend/ee/onyx/main.py`
- Triggers: Versioned implementation selection when enterprise mode is enabled.
- Responsibilities: Enable EE, seed enterprise state, add tenant/license middleware, register EE routers.

**Web Application:**
- Location: `web/src/app/layout.tsx`, `web/src/app/app/page.tsx`
- Triggers: Next.js app router requests.
- Responsibilities: Global document layout, provider composition, page rendering, frontend navigation.

**Web API Proxy:**
- Location: `web/src/app/api/[...path]/route.ts`
- Triggers: Browser requests under `/api/*`.
- Responsibilities: Forward backend requests, copy headers/cookies, stream responses, normalize proxy errors.

**MCP Server:**
- Location: `backend/onyx/mcp_server/api.py`
- Triggers: MCP HTTP/SSE requests and backend app mounting.
- Responsibilities: Register MCP resources/tools, verify tokens, expose health endpoint.

**Primary Celery Worker:**
- Location: `backend/onyx/background/celery/apps/primary.py`
- Triggers: Celery worker process for primary queue.
- Responsibilities: Initialize shared dependencies, coordinate system-wide tasks, cleanup/reset task state.

**Docfetching Worker:**
- Location: `backend/onyx/background/celery/apps/docfetching.py`
- Triggers: Celery worker process for docfetching queue.
- Responsibilities: Fetch source documents and dispatch stored batches to docprocessing.

**Docprocessing Worker:**
- Location: `backend/onyx/background/celery/apps/docprocessing.py`
- Triggers: Celery worker process for docprocessing queue.
- Responsibilities: Load document batches, embed/enrich chunks, write vector data, update DB state.

**Beat Scheduler:**
- Location: `backend/onyx/background/celery/tasks/beat_schedule.py`
- Triggers: Celery Beat.
- Responsibilities: Schedule indexing, connector deletion, Vespa sync, monitoring, cleanup, and EE periodic tasks.

**Widget Entry:**
- Location: `widget/src/index.ts`
- Triggers: Embedded widget bundle loading.
- Responsibilities: Initialize the embeddable client surface.

**Desktop Entry:**
- Location: `desktop/src/index.html`
- Triggers: Desktop app runtime.
- Responsibilities: Host the desktop frontend shell.

**CLI Entry:**
- Location: `cli/main.go`
- Triggers: CLI binary execution.
- Responsibilities: Provide command-line access to selected Onyx functions.

## Architectural Constraints

- **Threading:** Celery worker configs use thread pools rather than process pools; examples include `backend/onyx/background/celery/configs/primary.py`, `backend/onyx/background/celery/configs/docfetching.py`, and `backend/onyx/background/celery/configs/docprocessing.py`.
- **Task expiration:** New Celery enqueues must include an expiration. Beat templates centralize default expiration in `backend/onyx/background/celery/tasks/beat_schedule.py:22`.
- **Tenant state:** Worker task state is tenant-aware through `backend/onyx/background/celery/apps/app_base.py`; database sessions use tenant schema translation through `backend/onyx/db/engine/sql_engine.py`.
- **Global state:** Backend startup and worker initialization rely on module-level app/engine/version state in `backend/onyx/main.py`, `backend/ee/onyx/main.py`, `backend/onyx/db/engine/sql_engine.py`, and `backend/onyx/utils/variable_functionality.py`.
- **CE/EE boundaries:** Shared behavior belongs in `backend/onyx` and enterprise-only behavior belongs in `backend/ee/onyx`; dynamic imports are centralized in `backend/onyx/utils/variable_functionality.py`.
- **DB ownership:** Database models and operations belong under `backend/onyx/db` or `backend/ee/onyx/db`; do not scatter SQL/query helpers in server route modules or frontend code.
- **API auth:** Private routes need auth dependencies; router checks are implemented in `backend/onyx/server/auth_check.py` and extended in `backend/ee/onyx/server/auth_check.py`.
- **FastAPI response models:** New FastAPI APIs should type their function returns and should not use `response_model`.
- **LLM tracing:** New model invocations need explicit `LLMFlow` tagging from `backend/onyx/tracing/flows.py`.
- **Frontend UI locations:** New production UI should go in `web/lib/opal/src`, `web/src/refresh-components`, `web/src/sections`, or `web/src/layouts`; avoid adding new components to legacy `web/src/components`.
- **Circular imports:** Not detected in this focused architecture pass. The CE/EE loader uses dynamic imports intentionally; avoid introducing direct cross-imports from CE modules into `backend/ee/onyx`.

## Anti-Patterns

### Route Registration Outside App Composition

**What happens:** A new backend router is created but not included from `backend/onyx/main.py` or `backend/ee/onyx/main.py`, or it bypasses the existing auth route checks.
**Why it's wrong:** The route can be unreachable, unaudited, or missing shared middleware/auth behavior.
**Do this instead:** Define an `APIRouter` under `backend/onyx/server` or `backend/ee/onyx/server`, add dependencies for private routes, and include it through `include_router_with_global_prefix_prepended` in `backend/onyx/main.py:234` or the EE include block in `backend/ee/onyx/main.py:130`.

### Database Logic in Server Routes

**What happens:** Route modules directly accumulate complex SQLAlchemy query/update logic.
**Why it's wrong:** It bypasses the repo's DB ownership boundary and makes reuse/testing across API, Celery, and services harder.
**Do this instead:** Put DB operations in `backend/onyx/db/<domain>.py` or `backend/ee/onyx/db/<domain>.py`, use models from `backend/onyx/db/models.py`, and pass sessions from `backend/onyx/db/engine/sql_engine.py`.

### Holding Long-Lived Sessions Across External Work

**What happens:** A chat, indexing, or connector flow opens one DB session and keeps it while calling LLMs, embedding models, connectors, or vector stores.
**Why it's wrong:** It increases lock duration, stale state risk, and connection pressure.
**Do this instead:** Follow short-session patterns in `backend/onyx/chat/process_message.py:1662`, `backend/onyx/background/celery/tasks/docprocessing/tasks.py:1622`, and `backend/onyx/indexing/adapters/document_indexing_adapter.py:55`.

### Direct Concrete Vector Backend Coupling

**What happens:** Feature code calls Vespa/OpenSearch classes directly when it only needs retrieval or indexing behavior.
**Why it's wrong:** It bypasses the `DocumentIndex` abstraction and makes backend selection/configuration brittle.
**Do this instead:** Use `backend/onyx/document_index/factory.py` to obtain retrieval/write index pairs and depend on interfaces from `backend/onyx/document_index/interfaces_new.py`.

### Untagged Model Calls

**What happens:** New LLM, embedding, rerank, image, voice, or intent calls invoke provider SDKs without explicit tracing spans.
**Why it's wrong:** Calls appear as untagged sentinels or disappear from operation-level observability.
**Do this instead:** Add an operation enum to `backend/onyx/tracing/flows.py` and wrap the call with `llm_generation_span` or `traced_llm_call`.

### New UI in Legacy Component Directory

**What happens:** New frontend feature work adds components under `web/src/components`.
**Why it's wrong:** Project guidance marks this directory as legacy/phased out, so new UI drifts away from the current design system.
**Do this instead:** Add primitives to `web/lib/opal/src`, app components to `web/src/refresh-components`, page sections to `web/src/sections`, and shells/layouts to `web/src/layouts`.

## Error Handling

**Strategy:** Use standard `OnyxError` exceptions for backend business errors, centralized FastAPI handlers for JSON error conversion, and proxy-level error wrapping for frontend-to-backend forwarding failures.

**Patterns:**
- Raise `OnyxError` from `backend/onyx/error_handling/exceptions.py` with codes from `backend/onyx/error_handling/error_codes.py`.
- Register backend exception handlers during app creation in `backend/onyx/main.py:443`.
- Use `status_code_override` on `OnyxError` when forwarding dynamic upstream status codes.
- Let the web proxy return a normalized JSON proxy error for forwarding failures in `web/src/app/api/[...path]/route.ts:157`.
- Client fetchers throw typed `FetchError` or `RedirectError` from `web/src/lib/fetcher.ts:1`.

## Cross-Cutting Concerns

**Logging:** Backend logging is initialized in app/worker startup paths such as `backend/onyx/main.py` and `backend/onyx/background/celery/apps/primary.py`; Celery hooks reset logging context in `backend/onyx/background/celery/apps/app_base.py`.

**Validation:** Backend request contracts use typed FastAPI/Pydantic models near route modules under `backend/onyx/server`; connector/indexing domain models live in files such as `backend/onyx/connectors/models.py` and `backend/onyx/document_index/interfaces_new.py`.

**Authentication:** Backend auth routes are selected in `backend/onyx/main.py` based on `AUTH_TYPE`; private route coverage is checked by `backend/onyx/server/auth_check.py` and `backend/ee/onyx/server/auth_check.py`; permission checks use `backend/onyx/auth/permissions.py`.

**Authorization:** Role and permission resolution belongs in `backend/onyx/auth/permissions.py`; EE tenant/license constraints are enforced by middleware in `backend/ee/onyx/main.py`.

**Tenancy:** Tenant-aware Celery tasks use `backend/onyx/background/celery/apps/app_base.py`; tenant-aware SQL sessions use `backend/onyx/db/engine/sql_engine.py`; EE middleware can add tenant tracking from `backend/ee/onyx/main.py`.

**Observability:** Sentry and tracing setup happen in `backend/onyx/main.py`; model-call operation names come from `backend/onyx/tracing/flows.py`; Celery metrics and signals are connected in worker app modules.

**Configuration:** Backend runtime uses environment-backed config modules and constants; frontend environment/URL constants are centralized in `web/src/lib/constants.ts`; Next.js headers, rewrites, redirects, and Sentry settings live in `web/next.config.js`.

**Security:** Encrypted credential fields are modeled in `backend/onyx/db/models.py`; frontend API proxy preserves cookies carefully in `web/src/app/api/[...path]/route.ts`; route auth checks are centralized in `backend/onyx/server/auth_check.py`.

---

*Architecture analysis: 2026-05-18*
