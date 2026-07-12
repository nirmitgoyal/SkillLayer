# Codebase Concerns

**Analysis Date:** 2026-05-18

## Tech Debt

**Celery enqueue expiration is not consistently applied:**
- Issue: The project rule in `AGENTS.md:130` requires every Celery enqueue to pass `expires=`, but an AST scan of `backend/onyx` and `backend/ee` found 29 of 36 `send_task` / `apply_async` calls without `expires`.
- Files: `backend/onyx/background/indexing/run_docfetching.py:783`, `backend/onyx/background/indexing/run_docfetching.py:1011`, `backend/onyx/background/celery/tasks/docfetching/task_creation_utils.py:85`, `backend/onyx/background/celery/tasks/docprocessing/tasks.py:1234`, `backend/onyx/background/celery/tasks/docprocessing/tasks.py:1323`, `backend/ee/onyx/background/celery/tasks/ttl_management/tasks.py:82`, `backend/ee/onyx/server/evals/api.py:26`, `backend/onyx/server/features/document_set/api.py:60`
- Impact: Stale work can accumulate in Redis queues after tenant changes, connector deletion, indexing cancellation, or worker downtime. This directly conflicts with the queue-growth warning in `AGENTS.md:130`.
- Fix approach: Define per-task expiration constants near the task or queue module, pass `expires=` at every enqueue call, and add a repo-wide AST test under `backend/tests/external_dependency_unit/celery/` modeled on `backend/tests/external_dependency_unit/celery/test_user_file_delete_queue.py:207`.

**FastAPI error handling is split between `OnyxError` and direct `HTTPException`:**
- Issue: The project rule in `AGENTS.md:344` requires raising `OnyxError`, but backend code still has broad direct `HTTPException` usage. A targeted scan found 672 `HTTPException` matches in 84 files.
- Files: `backend/onyx/server/federated/api.py:7`, `backend/onyx/server/federated/api.py:62`, `backend/onyx/server/federated/api.py:103`, `backend/onyx/server/query_and_chat/chat_backend.py:169`, `backend/onyx/server/query_and_chat/chat_backend.py:295`, `backend/ee/onyx/auth/users.py:47`, `backend/ee/onyx/server/query_history/api.py:261`
- Impact: API errors return mixed response shapes and some endpoints expose raw `str(e)` details to clients, as in `backend/onyx/server/federated/api.py:107`.
- Fix approach: When touching an endpoint, migrate direct raises to `OnyxError` with values from `backend/onyx/error_handling/error_codes.py`. Preserve framework-level handlers such as `backend/onyx/main.py:426` only where they intentionally translate exceptions.

**FastAPI route response models remain in use:**
- Issue: The project rule in `AGENTS.md:135` says new APIs should type the function instead of using `response_model`, but a scan found 76 `response_model=` matches in backend Python files.
- Files: `backend/ee/onyx/server/evals/api.py:17`, `backend/ee/onyx/server/query_and_chat/search_backend.py:89`, `backend/ee/onyx/server/scim/api.py:344`, `backend/onyx/server/features/projects/api.py`, `backend/onyx/server/manage/web_search/api.py`
- Impact: New route code can copy older decorator style and bypass the local API convention.
- Fix approach: Do not introduce new `response_model=` decorators. For touched routes, move response typing to the function signature unless a documented FastAPI/SCIM compatibility exception is required.

**Celery task time limits are partly declarative despite thread-pool workers:**
- Issue: `AGENTS.md:143` states Celery time limits do not work with thread pools, but many tasks still declare `soft_time_limit` / `time_limit`. Some code correctly implements internal checks, while other tasks only expose declarative limits.
- Files: `backend/onyx/background/celery/tasks/docprocessing/tasks.py:1285`, `backend/ee/onyx/background/celery/tasks/ttl_management/tasks.py:72`, `backend/ee/onyx/background/celery/tasks/doc_permission_syncing/tasks.py:185`, `backend/onyx/background/celery/tasks/docprocessing/utils.py:65`, `backend/ee/onyx/background/celery/tasks/doc_permission_syncing/tasks.py:981`
- Impact: Long-running tasks can appear protected while relying on limits that do not fire in the deployed worker model.
- Fix approach: For task code that can block on external APIs, DB locks, or indexing loops, implement explicit elapsed-time checks like `backend/onyx/background/celery/tasks/docprocessing/utils.py:65` and treat `soft_time_limit` as documentation only.

**Frontend migration debt conflicts with `web/AGENTS.md`:**
- Issue: `web/AGENTS.md` requires Opal/refresh components, `@/icons`, Opal `Text`, absolute imports, and no manual `dark:` overrides except logo helpers. The app still uses phased-out components, raw controls, `react-icons`, `lucide-react`, and direct dark-mode classes.
- Files: `web/src/components/credentials/CredentialSection.tsx:6`, `web/src/components/credentials/CredentialSection.tsx:37`, `web/src/components/credentials/CredentialSection.tsx:211`, `web/src/components/credentials/actions/CredentialFieldsRenderer.tsx:56`, `web/src/components/credentials/actions/CredentialFieldsRenderer.tsx:83`, `web/src/refresh-pages/SettingsPage.tsx:430`, `web/src/refresh-pages/SettingsPage.tsx:1091`, `web/src/components/ui/select.tsx:5`
- Impact: New frontend work can extend legacy UI surfaces and create inconsistent dark-mode behavior, icon styles, and accessibility states.
- Fix approach: New frontend code should use `web/lib/opal/src/` first, then `web/src/refresh-components/`. When touching legacy components, replace raw buttons/inputs and external icons only in the touched surface.

**Connector metadata is hardcoded in a large frontend module:**
- Issue: `web/src/lib/connectors/connectors.tsx` is 2,131 lines and includes connector behavior metadata directly in code.
- Files: `web/src/lib/connectors/connectors.tsx:8`, `web/src/lib/connectors/connectors.tsx:1687`
- Impact: Adding or changing connectors requires editing a large mixed concerns file; UI behavior, validation, and connector docs can drift from backend connector definitions.
- Fix approach: Move connector capability metadata behind a typed registry or API-backed schema when touching connector admin flows. Keep per-connector form fields typed and local until a central registry exists.

**Schema cleanup markers remain in core DB models and migrations:**
- Issue: Core models carry nullable/user relationship and legacy column cleanup TODOs.
- Files: `backend/onyx/db/models.py:114`, `backend/onyx/db/models.py:968`, `backend/onyx/db/models.py:2381`, `backend/onyx/db/models.py:2718`, `backend/alembic/versions/25a5501dc766_group_permissions_phase1.py:26`, `backend/alembic/versions/4ea2c93919c1_add_type_to_credentials.py:67`
- Impact: Schema assumptions stay weaker than the application model, especially around anonymous users, connector/credential pair identity, and credential source nullability.
- Fix approach: Treat these as migration phases, not opportunistic edits. Each cleanup needs a backfill migration, validation query, model type tightening, and integration coverage.

## Known Bugs

**Chat context file handling is acknowledged incomplete:**
- Symptoms: Chat context loading has a TODO stating not all file types are handled correctly.
- Files: `backend/onyx/chat/process_message.py:362`, `backend/onyx/chat/chat_utils.py:460`
- Trigger: User files attached to projects, personas, or chat history pass through `load_all_chat_files` / context extraction for LLM prompts and tools.
- Workaround: Prefer integration or Playwright coverage for new file-type behavior, and route new file parsing through the existing file-processing utilities instead of branching in chat code.

**Non-tabular File connector uploads do not stamp `Document.file_id`:**
- Symptoms: Non-tabular uploaded files leave `Document.file_id=NULL`, so file access falls back to scanning connector JSON config rather than using the document fast path.
- Files: `backend/onyx/connectors/file/connector.py:190`, `backend/onyx/connectors/file/connector.py:197`, `backend/onyx/access/access.py:352`, `backend/onyx/access/access.py:369`
- Trigger: A non-tabular File connector document is accessed through `/chat/file/{file_id}` or downstream retrieval code expects `Document.file_id`.
- Workaround: The JSONB fallback in `backend/onyx/access/access.py:341` preserves access checks, but new work should not add more callers that depend on missing `Document.file_id`.

**Secondary EE LLM flows call the LLM without explicit generation spans:**
- Symptoms: LLM invocations rely on the auto-wrap fallback instead of a specific `LLMFlow` tag.
- Files: `backend/ee/onyx/secondary_llm_flows/search_flow_classification.py:23`, `backend/ee/onyx/secondary_llm_flows/query_expansion.py:53`, `backend/onyx/llm/utils.py:421`, `backend/onyx/tracing/flows.py:62`
- Trigger: Search flow classification, EE keyword expansion, and LLM provider test probes.
- Workaround: Add or reuse `LLMFlow` enum values in `backend/onyx/tracing/flows.py` and wrap calls with `llm_generation_span(...)`.

## Security Considerations

**Generated chat image files are public by origin:**
- Risk: Any `FileRecord` with `FileOrigin.CHAT_IMAGE_GEN` is accepted by `user_can_access_chat_file` without checking chat ownership or tool-call linkage.
- Files: `backend/onyx/access/access.py:258`, `backend/onyx/access/access.py:262`, `backend/onyx/access/access.py:270`, `backend/onyx/server/query_and_chat/chat_backend.py:874`
- Current mitigation: The code narrows the bypass to `FileOrigin.CHAT_IMAGE_GEN`.
- Recommendations: Reorder image-generation persistence so bytes are linked to a chat/tool-call before exposure, then replace the origin-level public check with ownership/session access checks.

**MCP access control is direct-user only and per-server user permissions are disabled:**
- Risk: Group-based MCP server access is not implemented, and a commented server-detail check notes that per-MCP-server user permissions are not active.
- Files: `backend/onyx/db/mcp.py:80`, `backend/onyx/db/mcp.py:93`, `backend/onyx/server/features/mcp/api.py:1762`
- Current mitigation: Admin/curator checks and `_ensure_mcp_server_owner_or_admin(...)` protect admin server details in `backend/onyx/server/features/mcp/api.py:1760`.
- Recommendations: Implement group relationships in `backend/onyx/db/mcp.py`, enforce per-server access in API routes, and add integration tests covering direct user, group user, owner, admin, and denied users.

**External HTTP calls lack consistent timeouts:**
- Risk: API handlers, auth flows, file saving, telemetry, and billing calls can block indefinitely when a remote service stalls.
- Files: `backend/onyx/auth/jwt.py:37`, `backend/ee/onyx/server/tenants/billing.py:48`, `backend/ee/onyx/server/tenants/billing.py:73`, `backend/ee/onyx/server/tenants/billing.py:88`, `backend/ee/onyx/server/tenants/billing.py:120`, `backend/onyx/file_store/utils.py:239`, `backend/onyx/utils/telemetry.py:130`
- Current mitigation: Some connector code uses explicit timeouts, for example `backend/onyx/connectors/gitbook/connector.py:38`.
- Recommendations: Route outbound calls through shared HTTP clients or wrapper utilities with default connect/read timeouts. Only use `timeout=None` with an inline justification and a caller-level timeout.

**Raw exception text is returned from some backend routes:**
- Risk: Upstream details, connector messages, or implementation internals can be exposed in API responses.
- Files: `backend/onyx/server/federated/api.py:62`, `backend/onyx/server/federated/api.py:103`, `backend/onyx/server/federated/api.py:107`, `backend/ee/onyx/server/reporting/usage_export_api.py:43`
- Current mitigation: Several code paths log exceptions and require admin/curator access.
- Recommendations: Convert these raises to `OnyxError` with stable `OnyxErrorCode` values and sanitized detail strings.

## Performance Bottlenecks

**`/chat/file/{file_id}` access checks fan out across unrelated asset classes:**
- Problem: One request can query user files, persona-attached files, chat message JSON, image records, documents, ACLs, and a connector JSONB fallback.
- Files: `backend/onyx/access/access.py:213`, `backend/onyx/access/access.py:228`, `backend/onyx/access/access.py:232`, `backend/onyx/access/access.py:243`, `backend/onyx/access/access.py:324`, `backend/onyx/access/access.py:369`
- Cause: One route serves multiple asset classes and file IDs do not carry context.
- Improvement path: Split the endpoint by asset class or include access context in the URL/token, then remove the JSONB fallback after `Document.file_id` is backfilled.

**Chat message processing loads all historical files before response generation:**
- Problem: Every chat turn can load all files in the chat chain into memory.
- Files: `backend/onyx/chat/process_message.py:864`, `backend/onyx/chat/process_message.py:866`, `backend/onyx/chat/chat_utils.py:460`
- Cause: Summarized or indexed file context is not used to avoid full reload.
- Improvement path: Load only files referenced by the active turn/tool context, and use summaries or indexed retrieval for older attachments.

**Connector checkpointing and batching are uneven across high-volume connectors:**
- Problem: Large connectors can redo work, hold large checkpoint state in memory, or make many sequential external calls.
- Files: `backend/onyx/connectors/google_drive/connector.py:97`, `backend/onyx/connectors/google_drive/connector.py:1439`, `backend/onyx/connectors/salesforce/connector.py:1139`, `backend/onyx/connectors/models.py:462`, `backend/onyx/connectors/notion/connector.py:1037`
- Cause: Folder traversal, workspace search APIs, and local SQLite rebuilds are hard to checkpoint cleanly.
- Improvement path: Prioritize disk/file-store checkpoint formats for high-volume connectors and add connector-specific resume tests before expanding connector scope.

**Contextual RAG rate limits drop chunk context instead of retrying:**
- Problem: Rate limits while generating contextual chunk summaries log and continue with an empty context.
- Files: `backend/onyx/indexing/indexing_pipeline.py:887`, `backend/onyx/indexing/indexing_pipeline.py:889`, `backend/onyx/indexing/embedder.py:259`
- Cause: Retry/disambiguation logic is incomplete for contextual chunk generation and embedding retry paths.
- Improvement path: Add bounded retries with request IDs and metrics that distinguish first attempts from retries.

## Fragile Areas

**Indexing pipeline and Celery coordination cross Redis, Postgres, file store, and Vespa:**
- Files: `backend/onyx/background/indexing/run_docfetching.py:783`, `backend/onyx/background/celery/tasks/docprocessing/tasks.py:1222`, `backend/onyx/background/celery/tasks/docprocessing/tasks.py:1288`, `backend/onyx/indexing/indexing_pipeline.py:1461`
- Why fragile: Queue state, Redis counters, DB index attempts, checkpoint files, and Vespa writes must stay synchronized. Missing `expires=` and ineffective Celery time limits raise the blast radius of worker stalls.
- Safe modification: Change one coordination path at a time, keep Redis counter updates adjacent to task enqueue, and test with external dependency or integration tests that use real Redis/Postgres.
- Test coverage: Existing Celery tests cover selected queues such as `backend/tests/external_dependency_unit/celery/test_docprocessing_priority.py` and `backend/tests/external_dependency_unit/indexing/test_docfetching_orphan_cleanup.py`; add expiry and cancellation assertions for new enqueue paths.

**MCP server API is large and mixes admin CRUD, auth, tool discovery, and user credential flows:**
- Files: `backend/onyx/server/features/mcp/api.py:1`, `backend/onyx/server/features/mcp/api.py:485`, `backend/onyx/server/features/mcp/api.py:1141`, `backend/onyx/server/features/mcp/api.py:1748`
- Why fragile: The file is 2,126 lines and combines owner/admin authorization, OAuth callback handling, tool schema conversion, and user credential management.
- Safe modification: Prefer extracting DB and auth helpers into `backend/onyx/db/mcp.py` or focused service modules before adding new MCP route branches.
- Test coverage: MCP has integration and E2E coverage in `backend/tests/integration/tests/mcp/` and `web/tests/e2e/mcp/`; add unit tests around permission helpers when access rules change.

**Build/sandbox managers are large and security-sensitive:**
- Files: `backend/onyx/server/features/build/sandbox/kubernetes/kubernetes_sandbox_manager.py`, `backend/onyx/server/features/build/session/manager.py`, `backend/onyx/server/features/build/sandbox/local/local_sandbox_manager.py`
- Why fragile: These files coordinate local/Kubernetes sandbox lifecycle, uploaded files, generated code, and LLM-driven build sessions.
- Safe modification: Keep filesystem extraction, path rewriting, and network operations behind tested helper functions.
- Test coverage: Existing focused tests live in `backend/tests/unit/onyx/server/features/build/sandbox/test_safe_extract.py`, `backend/tests/unit/onyx/server/features/build/sandbox/test_tarball.py`, and `backend/tests/unit/build/test_rewrite_asset_paths.py`.

**Frontend admin/settings surfaces depend on legacy component islands:**
- Files: `web/src/refresh-pages/SettingsPage.tsx`, `web/src/refresh-pages/AgentEditorPage.tsx`, `web/src/refresh-pages/admin/IndexSettingsPage/index.tsx`, `web/src/components/credentials/CredentialSection.tsx`
- Why fragile: Large pages mix Opal, refresh components, old `web/src/components`, raw controls, and direct Tailwind colors.
- Safe modification: Keep changes local to the page section being touched and migrate one UI primitive at a time to Opal/refresh components.
- Test coverage: Use Playwright for behavior visible to users; component-level coverage is sparse compared with backend coverage.

## Scaling Limits

**Document ACL representation has a 5,000-entry soft cap that callers must enforce:**
- Current capacity: `ExternalAccess.MAX_NUM_ENTRIES = 5000`.
- Limit: The comment states the cap is not internally enforced.
- Files: `backend/onyx/access/models.py:11`, `backend/onyx/access/models.py:12`, `backend/onyx/access/models.py:13`
- Scaling path: Enforce the limit when constructing or syncing access records, and add metrics for documents whose external users/groups exceed the supported size.

**Connector checkpoints can grow in memory:**
- Current capacity: `ConnectorCheckpoint` stores checkpoint data in a Pydantic model.
- Limit: The model carries a TODO to move extremely large checkpoints to disk.
- Files: `backend/onyx/connectors/models.py:462`, `backend/onyx/connectors/models.py:463`
- Scaling path: Store large checkpoint payloads in the file store and keep only stable checkpoint references in Redis/Postgres.

**Large single files create ownership and review bottlenecks:**
- Current capacity: Several source files exceed 2,000 lines.
- Limit: Dense files raise regression risk because small feature work touches broad modules.
- Files: `backend/onyx/db/models.py`, `backend/onyx/connectors/sharepoint/connector.py`, `backend/onyx/server/features/build/sandbox/kubernetes/kubernetes_sandbox_manager.py`, `backend/onyx/auth/users.py`, `backend/onyx/server/features/mcp/api.py`, `web/src/app/craft/hooks/useBuildSessionStore.ts`, `web/src/lib/connectors/connectors.tsx`
- Scaling path: Extract cohesive helpers only when a feature touches the area; avoid drive-by refactors across these files.

## Dependencies at Risk

**LiteLLM behavior depends on local monkey patches and mutable global model metadata:**
- Risk: Upstream LiteLLM changes can break local patches or invalidate assumptions around streaming, reasoning summaries, usage format, and model metadata.
- Impact: Chat, model selection, streaming, and token/cost accounting can regress across providers.
- Files: `backend/onyx/llm/litellm_singleton/monkey_patches.py:1`, `backend/onyx/llm/litellm_singleton/monkey_patches.py:6`, `backend/onyx/llm/litellm_singleton/config.py:14`, `backend/onyx/llm/litellm_singleton/config.py:121`, `backend/onyx/llm/litellm_singleton/config.py:136`
- Migration plan: Keep patch status comments current when bumping LiteLLM, run provider smoke tests in `backend/tests/external_dependency_unit/llm/`, and remove patches only with before/after streaming evidence.

**Frontend icon dependencies conflict with the local icon standard:**
- Risk: `react-icons` and `lucide-react` remain imported in app code despite `web/AGENTS.md` requiring `web/src/icons`.
- Impact: New UI can mix icon stroke styles and theming behavior.
- Files: `web/src/components/credentials/CredentialSection.tsx:6`, `web/src/components/credentials/CredentialSection.tsx:8`, `web/src/components/ui/select.tsx:5`, `web/src/components/ui/dropdown-menu.tsx:5`
- Migration plan: Replace external icons with generated/imported `web/src/icons` assets as files are touched; do not add new external icon imports.

## Missing Critical Features

**MCP group-based access is not implemented:**
- Problem: `get_mcp_servers_accessible_to_user` returns only direct user access.
- Blocks: Group-managed MCP permissions and predictable user access reviews.
- Files: `backend/onyx/db/mcp.py:80`, `backend/onyx/db/mcp.py:93`

**Per-MCP-server user permissions are not enforced in server detail flow:**
- Problem: The route comment states permissions are based on assistant access and leaves the direct user/server check commented out.
- Blocks: Fine-grained MCP server visibility independent of assistant configuration.
- Files: `backend/onyx/server/features/mcp/api.py:1762`, `backend/onyx/server/features/mcp/api.py:1765`

**Centralized connector capability metadata is missing:**
- Problem: Connector form behavior and capabilities are embedded in frontend code rather than a shared typed registry.
- Blocks: Safe connector additions that need synchronized backend validation and frontend configuration UI.
- Files: `web/src/lib/connectors/connectors.tsx:8`, `web/src/lib/connectors/connectors.tsx:17`

## Test Coverage Gaps

**Repo-wide Celery enqueue expiration invariant:**
- What's not tested: No global guard fails when new `send_task` / `apply_async` calls omit `expires=`.
- Files: `backend/onyx/background/indexing/run_docfetching.py:783`, `backend/onyx/background/celery/tasks/docfetching/task_creation_utils.py:85`, `backend/ee/onyx/background/celery/tasks/ttl_management/tasks.py:82`, `backend/tests/external_dependency_unit/celery/test_user_file_delete_queue.py:207`
- Risk: New task producers continue to violate `AGENTS.md:130` without failing tests.
- Priority: High

**Chat file access edge cases:**
- What's not tested: Direct unit/integration coverage for `user_can_access_chat_file`, especially `CHAT_IMAGE_GEN`, persona-attached files, shared chat sessions, and the JSONB fallback for File connector uploads.
- Files: `backend/onyx/access/access.py:213`, `backend/onyx/access/access.py:258`, `backend/onyx/access/access.py:341`, `backend/tests/unit/onyx/access/test_user_file_access.py:1`, `backend/tests/integration/tests/streaming_endpoints/test_chat_file_attachment.py:15`
- Risk: A permission regression can expose files or deny legitimate access while attachment send tests still pass.
- Priority: High

**LLM tracing coverage does not enforce per-call flow tags:**
- What's not tested: A static or runtime check that `llm.invoke` / `llm.stream` calls are wrapped in operation-specific spans instead of `LLMFlow.UNTAGGED_*`.
- Files: `backend/ee/onyx/secondary_llm_flows/search_flow_classification.py:23`, `backend/ee/onyx/secondary_llm_flows/query_expansion.py:53`, `backend/onyx/llm/tracing_wrap.py:144`, `backend/tests/external_dependency_unit/tracing/test_llm_span_recording.py`
- Risk: Dashboards receive untagged generations and lose per-feature cost/error attribution.
- Priority: Medium

**Frontend standards are not enforced mechanically:**
- What's not tested: No visible guard prevents new imports from `web/src/components`, `react-icons`, `lucide-react`, raw controls, or manual `dark:` classes in migrated surfaces.
- Files: `web/AGENTS.md`, `web/src/components/credentials/CredentialSection.tsx:6`, `web/src/components/credentials/actions/CredentialFieldsRenderer.tsx:56`, `web/src/components/ui/select.tsx:5`
- Risk: UI debt grows faster than manual review catches it.
- Priority: Medium

**Outbound HTTP timeout policy lacks tests:**
- What's not tested: A lint/static test requiring explicit timeouts for `requests` / `httpx` calls.
- Files: `backend/onyx/auth/jwt.py:37`, `backend/ee/onyx/server/tenants/billing.py:48`, `backend/onyx/file_store/utils.py:239`, `backend/onyx/utils/telemetry.py:130`
- Risk: API and worker threads can block indefinitely under network stalls.
- Priority: Medium

---

*Concerns audit: 2026-05-18*
