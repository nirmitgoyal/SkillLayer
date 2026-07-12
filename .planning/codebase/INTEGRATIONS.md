# External Integrations

**Analysis Date:** 2026-05-18

## APIs & External Services

**LLM Providers:**
- OpenAI, Anthropic, Azure OpenAI, Vertex AI, Bedrock, OpenRouter, Ollama, LM Studio, LiteLLM proxy, Bifrost, and OpenAI-compatible endpoints - Chat, search answer generation, tool reasoning, agent flows, and provider management.
  - SDK/Client: `litellm[google]`, `openai`, `anthropic`, `boto3`, `google-genai`
  - Auth: `OPENAI_DEFAULT_API_KEY`, `ANTHROPIC_DEFAULT_API_KEY`, `OPENROUTER_DEFAULT_API_KEY`, `VERTEXAI_DEFAULT_CREDENTIALS`, provider credentials stored in PostgreSQL
  - Implementation: `backend/onyx/llm/factory.py`, `backend/onyx/llm/well_known_providers/constants.py`, `backend/onyx/llm/litellm_singleton/config.py`, `web/src/interfaces/llm.ts`

**Embedding and Reranking Providers:**
- Local model server, OpenAI, Cohere, Voyage, Google Vertex AI, Azure, LiteLLM proxy, Bedrock, and model-server-hosted sentence-transformer models - Document indexing, query embedding, reranking, and NLP tasks.
  - SDK/Client: `torch`, `transformers`, `sentence-transformers`, `openai`, `cohere`, `voyageai`, `google-genai`, `litellm`, `boto3`
  - Auth: `OPENAI_DEFAULT_API_KEY`, `COHERE_DEFAULT_API_KEY`, `VERTEXAI_DEFAULT_CREDENTIALS`, provider credentials stored in PostgreSQL
  - Implementation: `backend/onyx/natural_language_processing/search_nlp_models.py`, `backend/onyx/natural_language_processing/constants.py`, `backend/onyx/configs/model_configs.py`, `backend/model_server/main.py`

**Image and Voice Providers:**
- OpenAI, Azure, Vertex AI, and ElevenLabs - Image generation, image analysis/extraction paths, speech-to-text, and text-to-speech.
  - SDK/Client: `openai`, `litellm`, `google-genai`, Azure voice/image clients
  - Auth: provider credentials stored in PostgreSQL; deprecated image env names are configured in `backend/onyx/configs/app_configs.py`
  - Implementation: `backend/onyx/image_gen/factory.py`, `backend/onyx/voice/factory.py`, `backend/onyx/server/manage/voice/api.py`, `backend/onyx/configs/llm_configs.py`, `backend/onyx/configs/tool_configs.py`

**Document Connectors:**
- Slack, GitHub, Gmail, GitLab, GitBook, Google Drive, Confluence, Jira, Notion, SharePoint, Teams, Salesforce, Zendesk, Dropbox, S3/R2/GCS/OCI object stores, Linear, HubSpot, Gong, Discord, Freshdesk, Fireflies, Egnyte, Airtable, Bitbucket, TestRail, IMAP, and other source connectors - External document ingestion and permissions.
  - SDK/Client: connector-specific dependencies from `pyproject.toml`, including `slack-sdk`, `PyGithub`, `python-gitlab`, Google API clients, `atlassian-python-api`, `msal`, `Office365-REST-Python-Client`, `boto3`, `google-cloud-storage`, `simple-salesforce`, and `jira`
  - Auth: connector credentials stored in PostgreSQL through credential flows; OAuth envs include `OAUTH_SLACK_CLIENT_ID`, `OAUTH_SLACK_CLIENT_SECRET`, `OAUTH_CONFLUENCE_CLOUD_CLIENT_ID`, `OAUTH_CONFLUENCE_CLOUD_CLIENT_SECRET`, `OAUTH_GOOGLE_DRIVE_CLIENT_ID`, and `OAUTH_GOOGLE_DRIVE_CLIENT_SECRET`
  - Implementation: `backend/onyx/connectors/registry.py`, `backend/onyx/connectors/factory.py`, `backend/onyx/server/documents/standard_oauth.py`, `backend/ee/onyx/external_permissions/`

**Web Search and Web Content Providers:**
- Exa, Brave, Serper, Google Programmable Search Engine, SearXNG, Firecrawl, and Onyx web crawler - Web search, page fetch, and content extraction tools.
  - SDK/Client: `exa_py`, `requests`, `httpx`, Playwright, provider HTTP APIs
  - Auth: provider API keys stored in PostgreSQL; env names include `EXA_API_KEY`, `FIRECRAWL_API_KEY`, `GOOGLE_PSE_API_KEY`, plus provider records managed by admin APIs
  - Implementation: `backend/onyx/tools/tool_implementations/web_search/providers.py`, `backend/onyx/tools/tool_implementations/open_url/firecrawl.py`, `backend/onyx/server/manage/web_search/api.py`

**Messaging Bots:**
- Slack bot and Discord bot - Chat assistant surfaces in Slack and Discord workspaces.
  - SDK/Client: `slack-bolt`, `slack-sdk`, `discord-py`
  - Auth: Slack bot/app/user tokens stored in app configuration or PostgreSQL; Discord bot token and service API key from env or database settings
  - Implementation: `backend/onyx/server/manage/slack_bot.py`, `backend/onyx/server/manage/discord_bot/api.py`, `backend/onyx/configs/onyxbot_configs.py`, `backend/supervisord.conf`

**MCP:**
- MCP client and server integration - User-connected MCP servers, tool discovery, OAuth, and optional standalone MCP server.
  - SDK/Client: `mcp[cli]`, `fastmcp`
  - Auth: OAuth state in Redis, user credentials in PostgreSQL, MCP server envs in `backend/onyx/mcp_server_main.py`
  - Implementation: `backend/onyx/server/features/mcp/api.py`, `backend/onyx/mcp_server/api.py`, `backend/onyx/mcp_server_main.py`, `web/src/app/mcp/[[...path]]/route.ts`

**Billing and Cloud Control Plane:**
- Stripe and Onyx cloud control-plane APIs - Billing, checkout, subscription data, publishable-key retrieval, and license/cloud coordination.
  - SDK/Client: `stripe`, `@stripe/stripe-js`, `httpx`
  - Auth: `STRIPE_SECRET_KEY`, `NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY`, `STRIPE_PUBLISHABLE_KEY_OVERRIDE`, `DATA_PLANE_SECRET`, `EXPECTED_API_KEY`, `CONTROL_PLANE_API_BASE_URL`, `CLOUD_DATA_PLANE_URL`
  - Implementation: `backend/ee/onyx/server/billing/api.py`, `backend/ee/onyx/server/billing/`, `backend/ee/onyx/configs/app_configs.py`, `web/package.json`

**Email Delivery:**
- SMTP and SendGrid - Email verification, invitations, notifications, and account flows.
  - SDK/Client: `sendgrid`, SMTP client libraries
  - Auth: `SMTP_SERVER`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `EMAIL_FROM`, `SENDGRID_API_KEY`
  - Implementation: `backend/onyx/configs/app_configs.py`, email helpers under `backend/onyx/`

**Telemetry and Product Analytics:**
- Sentry, Prometheus, PostHog, Braintrust, Langfuse, and optional Onyx telemetry - Error tracking, metrics, traces, product analytics, and LLM evaluation/tracing.
  - SDK/Client: `sentry-sdk`, `@sentry/nextjs`, `prometheus_client`, `prometheus_fastapi_instrumentator`, `posthog`, `posthog-js`, `braintrust`, `langfuse`
  - Auth: `SENTRY_DSN`, `NEXT_PUBLIC_SENTRY_DSN`, `POSTHOG_API_KEY`, `POSTHOG_HOST`, `NEXT_PUBLIC_POSTHOG_KEY`, `NEXT_PUBLIC_POSTHOG_HOST`, `BRAINTRUST_API_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_HOST`
  - Implementation: `backend/onyx/main.py`, `backend/model_server/main.py`, `backend/ee/onyx/configs/app_configs.py`, `web/src/app/providers.tsx`, `web/sentry.server.config.ts`, `web/sentry.edge.config.ts`, `web/sentry.client.config.ts`

## Data Storage

**Databases:**
- PostgreSQL - Primary relational store for users, documents, connectors, credentials, settings, tasks, file-store metadata, billing state, and multi-tenant schemas.
  - Connection: `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_HOSTS`, `POSTGRES_READONLY_USER`, `POSTGRES_READONLY_PASSWORD`, `USE_IAM_AUTH`, `AWS_REGION_NAME`
  - Client: SQLAlchemy, psycopg2, asyncpg
  - Implementation: `backend/onyx/db/engine/sql_engine.py`, `backend/onyx/db/engine/async_sql_engine.py`, `backend/alembic.ini`, `backend/alembic/`
- Vespa - Primary vector/document index for search and retrieval.
  - Connection: `VESPA_HOST`, `VESPA_CONFIG_SERVER_HOST`, `VESPA_PORT`, `VESPA_TENANT_PORT`, `VESPA_CLOUD_URL`, `VESPA_CLOUD_CERT_PATH`, `VESPA_CLOUD_KEY_PATH`, `MANAGED_VESPA`
  - Client: Vespa document index implementation
  - Implementation: `backend/onyx/document_index/factory.py`, `backend/onyx/document_index/vespa/`, `deployment/helm/charts/onyx/Chart.yaml`
- OpenSearch - Optional keyword/vector search index and retrieval backend.
  - Connection: `OPENSEARCH_HOST`, `OPENSEARCH_REST_API_PORT`, `OPENSEARCH_ADMIN_USERNAME`, `OPENSEARCH_ADMIN_PASSWORD`, `OPENSEARCH_USE_SSL`, `USING_AWS_MANAGED_OPENSEARCH`, `ENABLE_OPENSEARCH_INDEXING_FOR_ONYX`, `ENABLE_OPENSEARCH_RETRIEVAL_FOR_ONYX`
  - Client: `opensearch-py`
  - Implementation: `backend/onyx/document_index/factory.py`, `backend/onyx/configs/app_configs.py`, `deployment/docker_compose/`, `deployment/helm/charts/onyx/Chart.yaml`

**File Storage:**
- S3-compatible storage - Default object/file store, with MinIO support for local/self-hosted deployments.
  - Connection: `FILE_STORE_BACKEND`, `S3_FILE_STORE_BUCKET_NAME`, `S3_FILE_STORE_PREFIX`, `S3_ENDPOINT_URL`, `S3_VERIFY_SSL`, `S3_AWS_ACCESS_KEY_ID`, `S3_AWS_SECRET_ACCESS_KEY`
  - Client: `boto3`, `aioboto3`
  - Implementation: `backend/onyx/file_store/file_store.py`, `backend/onyx/file_store/s3_file_store.py`, `deployment/docker_compose/`, `deployment/helm/charts/onyx/Chart.yaml`
- Google Cloud Storage - Optional file-store backend.
  - Connection: `GCS_FILE_STORE_BUCKET_NAME`, `GCS_FILE_STORE_PREFIX`, `GCS_PROJECT_ID`, `GCS_SERVICE_ACCOUNT_KEY_PATH`, `GCS_SERVICE_ACCOUNT_KEY_JSON`
  - Client: `google-cloud-storage`
  - Implementation: `backend/onyx/file_store/file_store.py`, `backend/onyx/file_store/gcs_file_store.py`
- PostgreSQL file store - Optional database-backed file storage.
  - Connection: PostgreSQL envs from `backend/onyx/configs/app_configs.py`
  - Client: SQLAlchemy
  - Implementation: `backend/onyx/file_store/file_store.py`, `backend/onyx/file_store/postgres_file_store.py`

**Caching:**
- Redis - Cache, Celery broker/result coordination, locks, OAuth state, auth sessions, rate limiting, and tenant-aware state.
  - Connection: `REDIS_HOST`, `REDIS_PORT`, `REDIS_PASSWORD`, `REDIS_REPLICA_HOST`, `REDIS_SSL`, `USE_REDIS_IAM_AUTH`, `REDIS_DB_NUMBER`, `REDIS_CELERY_DB_NUMBER`
  - Client: `redis`
  - Implementation: `backend/onyx/redis/redis_pool.py`, `backend/onyx/background/celery/celery_redis.py`, `backend/onyx/cache/factory.py`
- PostgreSQL cache backend - Optional cache storage selected by `CACHE_BACKEND`.
  - Connection: PostgreSQL envs from `backend/onyx/configs/app_configs.py`
  - Client: SQLAlchemy
  - Implementation: `backend/onyx/cache/interface.py`, `backend/onyx/cache/factory.py`

## Authentication & Identity

**Auth Provider:**
- Custom FastAPI Users auth with basic auth, cookie sessions, OAuth accounts, API keys, PATs, JWT mode, and tenant-aware access-token modes.
  - Implementation: `backend/onyx/auth/users.py`, `backend/onyx/auth/schemas.py`, `backend/onyx/server/manage/api_key.py`, `backend/onyx/server/manage/pat/`
  - Env: `AUTH_TYPE`, `AUTH_BACKEND`, `USER_AUTH_SECRET`, `FASTAPI_USERS_AUTH_COOKIE_NAME`, `SESSION_EXPIRE_TIME_SECONDS`, `AUTH_COOKIE_EXPIRE_TIME_SECONDS`, `VALID_EMAIL_DOMAIN`, `VALID_EMAIL_DOMAINS`
- Google OAuth, generic OpenID Connect, and SAML - Browser login and enterprise identity provider support.
  - Implementation: `backend/onyx/auth/users.py`, `backend/onyx/server/saml.py`, `backend/ee/onyx/main.py`
  - Env: `OAUTH_CLIENT_ID`, `OAUTH_CLIENT_SECRET`, `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, `OPENID_CONFIG_URL`, `OIDC_SCOPE_OVERRIDE`, `OIDC_PKCE_ENABLED`, `SAML_CONF_DIR`, `JWT_PUBLIC_KEY_URL`
- SCIM - Enterprise user/group provisioning API.
  - Implementation: `backend/ee/onyx/server/scim/api.py`
  - Auth: SCIM credentials/configuration stored in PostgreSQL and EE settings
- Connector OAuth - Source-specific OAuth for external document and MCP integrations.
  - Implementation: `backend/onyx/server/documents/standard_oauth.py`, `backend/onyx/server/features/oauth_config/api.py`, `backend/onyx/server/features/mcp/api.py`
  - State storage: Redis through `backend/onyx/redis/redis_pool.py`

## Monitoring & Observability

**Error Tracking:**
- Sentry - Backend, Celery/model-server, and Next.js error tracking.
  - Configuration: `SENTRY_DSN`, `SENTRY_TRACES_SAMPLE_RATE`, `SENTRY_CELERY_TRACES_SAMPLE_RATE`, `NEXT_PUBLIC_SENTRY_DSN`
  - Implementation: `backend/onyx/main.py`, `backend/model_server/main.py`, `web/sentry.server.config.ts`, `web/sentry.edge.config.ts`, `web/sentry.client.config.ts`

**Logs:**
- Backend service logs are written under `backend/log/` by local services according to `AGENTS.md`.
- Supervisor-managed background services write process logs from `backend/supervisord.conf`.
- Python logging configuration is centralized through `backend/onyx/utils/logger.py` and imported by backend services.

**Metrics and Tracing:**
- Prometheus metrics are exposed for FastAPI/model-server apps through `prometheus_fastapi_instrumentator` in `backend/onyx/main.py` and `backend/model_server/main.py`.
- Product analytics and event capture use PostHog from `backend/ee/onyx/configs/app_configs.py` and `web/src/app/providers.tsx`.
- LLM tracing uses Braintrust, Langfuse, and internal tracing helpers; every LLM invocation must tag an `LLMFlow` from `backend/onyx/tracing/flows.py` per `AGENTS.md`.

## CI/CD & Deployment

**Hosting:**
- Docker Compose deployment uses service definitions under `deployment/docker_compose/` for API, web, background workers, PostgreSQL, Redis, Vespa, OpenSearch, MinIO, model servers, nginx, and code-interpreter.
- Kubernetes deployment uses Helm chart `deployment/helm/charts/onyx/Chart.yaml`, with subcharts for cloudnative-pg, Vespa, OpenSearch, ingress-nginx, Redis, MinIO, and code-interpreter.
- AWS deployment assets live under `deployment/terraform/modules/aws/` and `deployment/aws_ecs_fargate/`.

**CI Pipeline:**
- GitHub Actions run Python checks, Jest tests, Playwright tests, database tests, deployment builds, Helm releases, and CLI releases from `.github/workflows/`.
- Deployment workflow builds Docker images from `backend/Dockerfile`, `backend/Dockerfile.model_server`, and `web/Dockerfile`, uses AWS Secrets Manager inputs, pushes images, runs Trivy scans, and sends Slack notifications from `.github/workflows/deployment.yml`.
- Helm chart publishing uses GitHub Pages automation from `.github/workflows/helm-chart-releases.yml`.

## Environment Configuration

**Required env vars:**
- Core API/web: `APP_HOST`, `APP_PORT`, `API_PREFIX`, `API_SERVER_PROTOCOL`, `API_SERVER_HOST`, `WEB_DOMAIN`, `INTERNAL_URL`, `MCP_INTERNAL_URL`, `HOST_URL`
- PostgreSQL: `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`
- Redis: `REDIS_HOST`, `REDIS_PORT`, `REDIS_PASSWORD`, `REDIS_DB_NUMBER`, `REDIS_CELERY_DB_NUMBER`
- Vector/search: `VESPA_HOST`, `VESPA_CONFIG_SERVER_HOST`, `VESPA_PORT`, `OPENSEARCH_HOST`, `OPENSEARCH_REST_API_PORT`
- File storage: `FILE_STORE_BACKEND`, `S3_FILE_STORE_BUCKET_NAME`, `S3_ENDPOINT_URL`, `GCS_FILE_STORE_BUCKET_NAME`, `GCS_PROJECT_ID`
- Auth: `AUTH_TYPE`, `AUTH_BACKEND`, `USER_AUTH_SECRET`, `ENCRYPTION_KEY_SECRET`, `OAUTH_CLIENT_ID`, `OAUTH_CLIENT_SECRET`, `SAML_CONF_DIR`
- LLM/AI: `OPENAI_DEFAULT_API_KEY`, `ANTHROPIC_DEFAULT_API_KEY`, `COHERE_DEFAULT_API_KEY`, `VERTEXAI_DEFAULT_CREDENTIALS`, `OPENROUTER_DEFAULT_API_KEY`, `GEN_AI_API_KEY`
- Connectors/OAuth: `OAUTH_SLACK_CLIENT_ID`, `OAUTH_SLACK_CLIENT_SECRET`, `OAUTH_CONFLUENCE_CLOUD_CLIENT_ID`, `OAUTH_CONFLUENCE_CLOUD_CLIENT_SECRET`, `OAUTH_GOOGLE_DRIVE_CLIENT_ID`, `OAUTH_GOOGLE_DRIVE_CLIENT_SECRET`
- Observability: `SENTRY_DSN`, `NEXT_PUBLIC_SENTRY_DSN`, `POSTHOG_API_KEY`, `NEXT_PUBLIC_POSTHOG_KEY`, `BRAINTRUST_API_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_PUBLIC_KEY`
- Billing/cloud: `STRIPE_SECRET_KEY`, `NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY`, `DATA_PLANE_SECRET`, `EXPECTED_API_KEY`, `CONTROL_PLANE_API_BASE_URL`, `CLOUD_DATA_PLANE_URL`
- Email: `SMTP_SERVER`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `EMAIL_FROM`, `SENDGRID_API_KEY`

**Secrets location:**
- Local secret files must remain unread; `web/playwright.config.ts` can load `.vscode/.env`, and `AGENTS.md` references a root `.env` for local testing.
- CI secret material is consumed by GitHub Actions workflows under `.github/workflows/`, including `.github/workflows/deployment.yml` and `.github/workflows/pr-playwright-tests.yml`.
- Runtime secrets for deployed services are supplied through environment variables referenced by `backend/onyx/configs/app_configs.py`, `backend/shared_configs/configs.py`, `backend/ee/onyx/configs/app_configs.py`, `web/next.config.js`, and Docker/Helm deployment manifests.
- Connector, LLM provider, voice provider, billing, and MCP user credentials are stored in PostgreSQL through backend management APIs under `backend/onyx/server/` and `backend/ee/onyx/server/`.

## Webhooks & Callbacks

**Incoming:**
- SAML browser callbacks: `/auth/saml/authorize`, `/auth/saml/callback`, and `/auth/saml/logout` implemented in `backend/onyx/server/saml.py`.
- Connector OAuth callbacks: `/connector/oauth/authorize/{source}`, `/connector/oauth/callback/{source}`, and `/connector/oauth/details/{source}` implemented in `backend/onyx/server/documents/standard_oauth.py`.
- General OAuth config callbacks: routes under `backend/onyx/server/features/oauth_config/api.py`.
- MCP OAuth callbacks and management routes: routes under `backend/onyx/server/features/mcp/api.py`, proxied by `web/src/app/mcp/[[...path]]/route.ts`.
- Public ingestion API: `/onyx-api/ingestion` routes implemented in `backend/onyx/server/onyx_api/ingestion.py`.
- SCIM provisioning API: `/scim/v2` routes implemented in `backend/ee/onyx/server/scim/api.py`.
- Federated search callbacks/status routes: `backend/onyx/server/federated/api.py`.
- Web app API proxy: catch-all frontend API route in `web/src/app/api/[...path]/route.ts` forwards browser-facing API calls to `INTERNAL_URL`.

**Outgoing:**
- LLM, embedding, rerank, image, and voice provider calls are issued from `backend/onyx/llm/`, `backend/onyx/natural_language_processing/`, `backend/onyx/image_gen/`, and `backend/onyx/voice/`.
- Document connector sync calls are issued from connector implementations under `backend/onyx/connectors/` and permission sync code under `backend/ee/onyx/external_permissions/`.
- Web search/content calls are issued from `backend/onyx/tools/tool_implementations/web_search/` and `backend/onyx/tools/tool_implementations/open_url/`.
- Billing/control-plane calls are issued from `backend/ee/onyx/server/billing/` and cloud-control-plane helpers under `backend/ee/onyx/`.
- Telemetry calls are issued from Sentry, PostHog, Braintrust, Langfuse, and internal telemetry integration points in `backend/onyx/main.py`, `backend/model_server/main.py`, `web/src/app/providers.tsx`, and EE config under `backend/ee/onyx/configs/app_configs.py`.
- Storage/index calls go to PostgreSQL, Redis, Vespa, OpenSearch, S3-compatible storage, and GCS through `backend/onyx/db/`, `backend/onyx/redis/`, `backend/onyx/document_index/`, and `backend/onyx/file_store/`.

---

*Integration audit: 2026-05-18*
