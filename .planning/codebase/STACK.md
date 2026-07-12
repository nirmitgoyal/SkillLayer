# Technology Stack

**Analysis Date:** 2026-05-18

## Languages

**Primary:**
- Python >=3.11 - Backend API, Enterprise Edition API, background workers, model server, migrations, ingestion, search, auth, and integration code under `backend/`, with the root Python project declared in `pyproject.toml`.
- TypeScript 5.9.3 - Next.js web app code under `web/src/`, Playwright tests under `web/tests/e2e/`, widget code under `widget/src/`, and desktop shell frontend code under `desktop/src/`.
- JavaScript - Next.js and tooling configuration in `web/next.config.js`, Jest configuration in `web/jest.config.js`, and Vite/widget configuration in `widget/vite.config.ts`.

**Secondary:**
- Rust 2021 edition - Tauri desktop shell backend under `desktop/src-tauri/`, configured by `desktop/src-tauri/Cargo.toml`.
- Go 1.26.1 - CLI tooling under `cli/` and ODS tooling under `tools/ods/`, configured by `cli/go.mod` and `tools/ods/go.mod`.
- SQL - Alembic migrations and database fixtures under `backend/alembic/`, with Alembic configured by `backend/alembic.ini`.
- TOML/YAML/Dockerfile - Python, Rust, Helm, Docker Compose, GitHub Actions, and deployment configuration in `pyproject.toml`, `desktop/src-tauri/Cargo.toml`, `deployment/helm/`, `deployment/docker_compose/`, `.github/workflows/`, and Dockerfiles under `backend/` and `web/`.

## Runtime

**Environment:**
- Backend API runs as a FastAPI/Uvicorn app from `backend/onyx/main.py`; Enterprise Edition wraps the base app in `backend/ee/onyx/main.py`.
- Backend Docker runtime uses `python:3.11-slim` in `backend/Dockerfile`, installs hashed requirements from `backend/requirements/default.txt` and `backend/requirements/ee.txt`, installs Playwright Chromium, and sets `PYTHONPATH=/app`.
- Model server runs as a separate FastAPI/Uvicorn app from `backend/model_server/main.py`, packaged by `backend/Dockerfile.model_server`, with HTTP port configuration in `backend/shared_configs/configs.py`.
- Background processing runs through Celery workers managed by Supervisor in `backend/supervisord.conf`; worker queues and Redis broker helpers live under `backend/onyx/background/celery/`.
- Web app runs as a Next.js standalone server using `node server.js` from `web/Dockerfile`; the Docker base is `node:24-alpine`.
- Widget builds as a Vite library from `widget/src/index.ts` to `widget/dist/onyx-widget.js`, configured by `widget/vite.config.ts`.
- Desktop shell runs through Tauri 2 from `desktop/`, with Rust commands and plugins configured under `desktop/src-tauri/`.
- CLI packages use Go binaries orchestrated by Python packaging in `cli/pyproject.toml`.

**Package Manager:**
- Python: `uv` with unified lockfile `uv.lock`; dependency groups are declared in `pyproject.toml`.
- Backend Docker: exported hashed requirements in `backend/requirements/default.txt`, `backend/requirements/ee.txt`, `backend/requirements/model_server.txt`, and `backend/requirements/combined.txt`.
- Web: `npm` with lockfile `web/package-lock.json`.
- Widget: `npm` with lockfile `widget/package-lock.json`.
- Desktop frontend: `npm` with `desktop/package-lock.json`; desktop backend uses Cargo with `desktop/src-tauri/Cargo.lock`.
- Go: Go modules with `cli/go.mod`, `cli/go.sum`, `tools/ods/go.mod`, and `tools/ods/go.sum`.

## Frameworks

**Core:**
- FastAPI 0.133.1 - Backend API framework in `backend/onyx/main.py`, `backend/ee/onyx/main.py`, and route modules under `backend/onyx/server/`.
- Starlette 0.49.3 - ASGI middleware and responses used by FastAPI routes under `backend/onyx/server/`.
- SQLAlchemy 2.0.15 - ORM and SQL engine layer under `backend/onyx/db/engine/`.
- Alembic 1.18.4 - Database migrations configured by `backend/alembic.ini` and stored under `backend/alembic/`.
- Celery 5.5.1 - Background task runtime under `backend/onyx/background/celery/`, supervised by `backend/supervisord.conf`.
- Redis 5.0.8 Python client - Broker, cache, auth-session, locks, and coordination layer under `backend/onyx/redis/`.
- Next.js 16.2.6 - Web app framework under `web/src/app/`, configured by `web/next.config.js`.
- React 19.2.4 - Web UI runtime for `web/src/components/` and `web/src/app/`.
- Tailwind CSS 4.3.0 - Web styling pipeline declared in `web/package.json` and used by `web/src/`.
- Lit 3.1.0 - Widget web component runtime under `widget/src/`.
- Tauri 2.11 - Desktop app shell under `desktop/src-tauri/`.
- Charmbracelet Bubble Tea/Wish/Cobra - Go CLI/TUI stack declared in `cli/go.mod`.

**Testing:**
- Pytest 9.0.3 - Python test runner configured by `backend/pytest.ini`, with tests under `backend/tests/`.
- pytest-xdist 3.8.0 - Parallel Python test execution from `pyproject.toml`.
- Jest 29.7.0 - Web unit and integration test runner configured by `web/jest.config.js`.
- ts-jest 29.3.2 - TypeScript transform for Jest projects in `web/jest.config.js`.
- Playwright 1.58.0 - E2E runner configured by `web/playwright.config.ts`, with tests under `web/tests/e2e/`.
- Storybook 8.6.14 - Component development and visual surfaces configured from `web/package.json`.

**Build/Dev:**
- uv - Python dependency resolution and lock management, with generated requirement exports documented in `backend/requirements/README.md`.
- Ruff 0.12.0 - Python lint/format tooling declared in `pyproject.toml`.
- ty 0.0.31 - Python type checking declared in `pyproject.toml`.
- pre-commit 4.4.0 - Local hook runner declared in `pyproject.toml`; project guidance is in `AGENTS.md` and `CONTRIBUTING.md`.
- oxlint 1.30.1 and oxfmt 0.20.0 - Web TypeScript lint/format scripts declared in `web/package.json`.
- TypeScript native preview - Web type-check command `tsgo --noEmit` declared in `web/package.json`.
- Vite 7.3.2 - Widget library build configured in `widget/vite.config.ts`.
- Docker and Docker Compose - Local and production service topology in `deployment/docker_compose/`, `backend/Dockerfile`, `backend/Dockerfile.model_server`, and `web/Dockerfile`.
- Helm - Kubernetes chart under `deployment/helm/charts/onyx/Chart.yaml`.

## Key Dependencies

**Critical:**
- `fastapi-users==15.0.4` - User/session auth integration in `backend/onyx/auth/users.py`.
- `pydantic==2.11.7` and `pydantic-settings==2.10.1` - Typed API/config models across `backend/onyx/`.
- `psycopg2-binary`, `asyncpg`, and SQLAlchemy - PostgreSQL access from `backend/onyx/db/engine/sql_engine.py` and `backend/onyx/db/engine/async_sql_engine.py`.
- `redis==5.0.8` - Redis pools, locks, cache, Celery broker, and tenant-aware clients under `backend/onyx/redis/`.
- `opensearch-py==3.0.0` - Optional OpenSearch indexing/retrieval path configured by `backend/onyx/configs/app_configs.py` and selected by `backend/onyx/document_index/factory.py`.
- Vespa Python client dependencies from `pyproject.toml` - Primary vector index integration under `backend/onyx/document_index/vespa/`.
- `litellm[google]==1.83.14` - LLM provider abstraction configured in `backend/onyx/llm/litellm_singleton/config.py` and used by `backend/onyx/llm/factory.py`.
- `openai==2.14.0`, `anthropic`, `cohere==5.6.1`, `voyageai==0.2.3`, and `google-genai==1.52.0` - LLM, embedding, rerank, image, and voice provider clients referenced under `backend/onyx/llm/`, `backend/onyx/natural_language_processing/`, `backend/onyx/image_gen/`, and `backend/onyx/voice/`.
- `torch==2.9.1`, `transformers==5.5.4`, and `sentence-transformers==5.4.1` - ML/model-server dependencies declared in the `model_server` group in `pyproject.toml`.
- `@sentry/nextjs`, `sentry-sdk`, `prometheus_client`, and `prometheus_fastapi_instrumentator` - Observability stack wired in `backend/onyx/main.py`, `backend/model_server/main.py`, and `web/sentry.server.config.ts`.
- `stripe==10.12.0` and `@stripe/stripe-js` - Billing and checkout integration under `backend/ee/onyx/server/billing/` and `web/src/`.

**Infrastructure:**
- `boto3` and `aioboto3==15.1.0` - AWS/S3-compatible object storage, Bedrock, and infrastructure clients under `backend/onyx/file_store/` and LLM provider code under `backend/onyx/llm/`.
- `google-api-python-client`, `google-auth`, `google-auth-oauthlib`, and `google-cloud-storage` - Google connectors, OAuth, Vertex AI, and GCS storage under `backend/onyx/connectors/`, `backend/onyx/file_store/`, and `backend/onyx/natural_language_processing/`.
- `msal`, `Office365-REST-Python-Client`, and Microsoft Graph-oriented connector dependencies - SharePoint, Teams, OneDrive, and Outlook-style integrations under `backend/onyx/connectors/` and `backend/ee/onyx/external_permissions/`.
- `slack-sdk==3.20.2` and `slack-bolt==1.23.0` - Slack connector and bot integrations under `backend/onyx/connectors/slack/` and `backend/onyx/server/manage/slack_bot.py`.
- `discord-py` - Discord bot service configured by `backend/onyx/server/manage/discord_bot/api.py` and supervised by `backend/supervisord.conf`.
- `mcp[cli]==1.27.0` and `fastmcp==3.2.0` - MCP client/server integration under `backend/onyx/server/features/mcp/` and `backend/onyx/mcp_server/`.
- `kubernetes` - Cluster/API client support declared in `pyproject.toml` and used by service orchestration paths.
- `playwright==1.58.0` - Backend web connector fallback and browser-based tests under `backend/onyx/connectors/web/` and `web/tests/e2e/`.

## Configuration

**Environment:**
- Backend configuration is read from environment variables in `backend/onyx/configs/app_configs.py`, `backend/shared_configs/configs.py`, `backend/onyx/configs/model_configs.py`, `backend/onyx/configs/llm_configs.py`, and `backend/ee/onyx/configs/app_configs.py`.
- Web runtime/build configuration uses `web/next.config.js`, `web/src/lib/constants.ts`, and environment variables such as `INTERNAL_URL`, `MCP_INTERNAL_URL`, `NEXT_PUBLIC_CLOUD_ENABLED`, `NEXT_PUBLIC_POSTHOG_KEY`, `NEXT_PUBLIC_SENTRY_DSN`, and `NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY`.
- Widget configuration uses element attributes and Vite environment variables in `widget/src/config/config.ts`, including `VITE_WIDGET_BACKEND_URL` and `VITE_WIDGET_API_KEY`.
- Playwright E2E configuration loads `.vscode/.env` through `web/playwright.config.ts`; secret files are configuration inputs and their contents must not be read or committed.
- Example env files are present at `widget/.env.example` and `examples/widget/.env.example`; actual `.env` contents must remain unread.
- Use `AGENTS.md` as the repository-local source for contribution constraints, including strict typing, backend-call routing through the frontend, Celery expiration requirements, LLM tracing requirements, and `OnyxError` error handling.

**Build:**
- Python project and dependency groups: `pyproject.toml`.
- Python lockfile: `uv.lock`.
- Exported backend requirements: `backend/requirements/README.md` and `backend/requirements/*.txt`.
- Web package manifest and lockfile: `web/package.json` and `web/package-lock.json`.
- Web compiler/runtime config: `web/next.config.js`, `web/tsconfig.json`, `web/jest.config.js`, and `web/playwright.config.ts`.
- Widget manifest/build config: `widget/package.json`, `widget/package-lock.json`, `widget/vite.config.ts`, and `widget/tsconfig.json`.
- Desktop manifest/build config: `desktop/package.json`, `desktop/package-lock.json`, `desktop/src-tauri/Cargo.toml`, and `desktop/src-tauri/Cargo.lock`.
- CLI/tooling manifests: `cli/pyproject.toml`, `cli/go.mod`, `cli/go.sum`, `tools/ods/go.mod`, and `tools/ods/go.sum`.
- Container build files: `backend/Dockerfile`, `backend/Dockerfile.model_server`, and `web/Dockerfile`.
- Deployment config: `deployment/docker_compose/`, `deployment/helm/charts/onyx/`, `deployment/terraform/modules/aws/`, and `deployment/aws_ecs_fargate/`.

## Platform Requirements

**Development:**
- Use `source .venv/bin/activate` before Python commands when local dependencies are required, per `AGENTS.md`.
- Use `uv` as the Python dependency source of truth; do not hand-edit `backend/requirements/*.txt` without regenerating from `pyproject.toml` as documented in `backend/requirements/README.md`.
- Use `npm` inside `web/`, `widget/`, and `desktop/` for JavaScript dependencies; lockfiles are committed next to each package manifest.
- Use Go modules from `cli/` and `tools/ods/` for Go tooling.
- Use Cargo from `desktop/src-tauri/` for the Tauri Rust backend.
- Assume Onyx services can run locally through Docker Compose under `deployment/docker_compose/`; backend logs are written under `backend/log/` according to `AGENTS.md`.
- Route manual backend API calls through the web server at `http://localhost:3000/api/...` instead of direct `http://localhost:8080/...`, per `AGENTS.md`.

**Production:**
- Docker images are built from `backend/Dockerfile`, `backend/Dockerfile.model_server`, and `web/Dockerfile`.
- Compose-based deployment uses service definitions under `deployment/docker_compose/`.
- Kubernetes deployment uses the Helm chart under `deployment/helm/charts/onyx/`; chart dependencies include PostgreSQL operator, Vespa, OpenSearch, ingress-nginx, Redis, MinIO, and code-interpreter subcharts declared in `deployment/helm/charts/onyx/Chart.yaml`.
- AWS deployment assets live under `deployment/terraform/modules/aws/` and `deployment/aws_ecs_fargate/`.
- GitHub Actions build, test, release, Helm, and deployment pipelines live under `.github/workflows/`.

---

*Stack analysis: 2026-05-18*
