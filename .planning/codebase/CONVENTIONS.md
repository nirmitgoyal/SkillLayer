# Coding Conventions

**Analysis Date:** 2026-05-18

## Naming Patterns

**Files:**
- Backend Python files use snake_case module names. Put API routers in `api.py` files such as `backend/onyx/server/features/skill/api.py`; put request/response Pydantic models in `models.py` files such as `backend/onyx/server/features/skill/models.py`; put database access functions under `backend/onyx/db/` such as `backend/onyx/db/skill.py`.
- Celery task modules live under `backend/onyx/background/celery/tasks/` or `backend/ee/onyx/background/celery/tasks/`. Task files are named by worker/domain, for example `backend/onyx/background/celery/tasks/scheduled_tasks/tasks.py`.
- Backend tests use `test_*.py` under tiered directories: `backend/tests/unit/`, `backend/tests/external_dependency_unit/`, `backend/tests/integration/`, and `backend/tests/daily/`.
- Frontend React components use PascalCase file names for component modules such as `web/src/sections/cards/DocumentSetCard.tsx` and `web/src/sections/actions/ActionCard.tsx`.
- Frontend hooks use `useX.ts` or `useX.tsx`, for example `web/src/sections/sidebar/useChatSearchOptimistic.ts`.
- Shared frontend types use co-located `interfaces.ts` files, for example `web/src/sections/modals/PreviewModal/interfaces.ts`. Service helpers commonly use `svc.ts`, for example `web/src/sections/modals/languageModels/svc.ts`.
- Frontend tests are co-located as `*.test.ts` / `*.test.tsx` under `web/src/` or `web/lib/opal/src/`; Playwright tests are `*.spec.ts` under `web/tests/e2e/`.

**Functions:**
- Python functions use snake_case with descriptive names. Use long, searchable names when behavior is not obvious, as in `affected_user_ids_for_skill` in `backend/onyx/db/skill.py` and `dispatch_due_scheduled_tasks` in `backend/onyx/background/celery/tasks/scheduled_tasks/tasks.py`.
- Private Python helpers use a leading underscore, for example `_parse_group_ids` and `_delete_old_bundle` in `backend/onyx/server/features/skill/api.py`.
- FastAPI route functions should be typed with explicit return annotations instead of `response_model`, as in `list_skills_admin(...) -> SkillsList` in `backend/onyx/server/features/skill/api.py`.
- React components should be regular functions, not arrow-function component declarations. `DocumentSetCard` in `web/src/sections/cards/DocumentSetCard.tsx` and `ActionCard` in `web/src/sections/actions/ActionCard.tsx` follow this pattern.
- React custom hooks must start with `use` and live one hook per file under `web/src/hooks/` or feature-local hook locations.

**Variables:**
- Python variables use snake_case. Constants use uppercase, for example `SKILL_SLUG_UNIQUE_CONSTRAINT` in `backend/onyx/db/skill.py` and `RUN_EXPIRES_SECONDS` in `backend/onyx/background/celery/tasks/scheduled_tasks/tasks.py`.
- TypeScript variables and props use camelCase. Boolean state/props should use `is*`, `has*`, or `should*` names such as `isSelected`, `disabledTooltip`, `isControlled`, and `showShadow`.
- Avoid single-character names outside tiny, local callbacks. The engineering guidance in `CONTRIBUTING.md` prefers explicit names that stay consistent through the call stack.
- Prefer explicit `None` / `undefined` over sentinel empty strings unless an API contract requires a string.

**Types:**
- Prefer Pydantic models for backend request/response/data models. Put them in domain `models.py` files such as `backend/onyx/server/settings/models.py`.
- Use dataclasses sparingly for narrow internal data shapes. `SkillPatch` in `backend/onyx/db/skill.py` is `@dataclass(frozen=True, kw_only=True)` and remains local to DB update semantics.
- Use string enums for stable identifiers. `LLMFlow` in `backend/onyx/tracing/flows.py` is a `StrEnum` with lower_snake_case values.
- Keep backend code strictly typed. `pyproject.toml` configures `ty` with all rules as errors for `backend/`; new Python code should avoid `Any` unless an external interface forces it.
- Frontend props interfaces are extracted and kept in the same file as the component. `ActionCardProps` in `web/src/sections/actions/ActionCard.tsx` and `DocumentSetCardProps` in `web/src/sections/cards/DocumentSetCard.tsx` are examples.
- Visible frontend string props for new Opal-oriented components should use `string | RichStr` when the text is rendered in the DOM, following `web/AGENTS.md` and `ButtonProps` in `web/lib/opal/src/components/buttons/button/components.tsx`.

## Code Style

**Formatting:**
- Python formatting is handled by `ruff format` with `line-length = 88` and `target-version = "py311"` in `pyproject.toml`.
- Python import sorting is handled by Ruff isort. `pyproject.toml` sets `force-single-line = true`, `order-by-type = false`, and first-party modules `onyx`, `ee`, `tests`, `shared_configs`, and `model_server`.
- Frontend formatting is handled by `oxfmt`. Use `cd web && npm run format` for `web/src`, or rely on the pre-commit `oxfmt` hook in `.pre-commit-config.yaml`.
- Frontend styling must use Onyx/Opal classes from `web/tailwind-themes/tailwind.config.js`, such as `bg-background-neutral-01`, `border-border-02`, and `text-text-03`. Do not use raw Tailwind palette classes like `bg-gray-100` in new app UI.
- Do not manually use Tailwind `dark:` variants. The only allowed dark-mode exception is logo handling through `createLogoIcon` in `web/src/components/icons/icons.tsx`.

**Linting:**
- Python linting uses `ruff check --fix`; `pyproject.toml` selects `ARG`, `E`, `F`, `I`, `S324`, and `W`, with `E501` ignored because formatting owns line wrapping.
- Python type checking uses `ty check`. `.pre-commit-config.yaml` has a `ty` hook and `.github/workflows/pr-python-checks.yml` runs `ty check --output-format github`.
- Frontend linting uses `oxlint`. `web/.oxlintrc.json` enables `typescript`, `unicorn`, `oxc`, `react`, and `nextjs` plugins with `correctness` as an error category. It disables `react/exhaustive-deps`, `typescript/no-unused-vars`, and `no-unused-vars`, so remove unused imports manually.
- Frontend type checking uses `tsgo --noEmit --project tsconfig.types.json`. `web/tsconfig.json` is strict and enables `noUncheckedIndexedAccess`.
- Pre-commit is the repo-level quality gate in `.pre-commit-config.yaml`: `uv-sync`, `uv-lock`, `uv-export`, lazy-import checks, `ty`, `ruff`, `ruff format`, `oxfmt`, `oxlint`, TypeScript checking, shellcheck, actionlint, golangci-lint, terraform formatting, and ripsecrets.

## Import Organization

**Order:**
1. Python standard library imports.
2. Third-party package imports.
3. First-party imports from `onyx`, `ee`, `tests`, `shared_configs`, and `model_server`.

**Path Aliases:**
- Backend imports should use package roots, for example `from onyx.db.skill import create_skill` and `from ee.onyx.external_permissions.confluence.group_sync import confluence_group_sync`.
- Frontend app imports should use absolute aliases from `web/tsconfig.json`: `@/*`, `@tests/*`, `@public/*`, `@opal/*`, and `@opal/types/*`.
- Prefer `@opal/components`, `@opal/layouts`, `@opal/core`, `@opal/icons`, and `@opal/utils` for design-system imports. `web/src/sections/cards/DocumentSetCard.tsx` imports `Checkbox`, `Tooltip`, `SvgFiles`, and `Interactive` from Opal packages.
- Use `import type` for TypeScript type-only imports, as in `web/src/sections/actions/ActionCard.tsx` and `web/lib/opal/src/components/buttons/button/components.tsx`.
- Do not add new UI imports from `web/src/components/`; `web/AGENTS.md` marks that directory as legacy. Prefer `web/lib/opal/src/`, then `web/src/refresh-components/`, then feature sections under `web/src/sections/`.

## Error Handling

**Patterns:**
- Backend business/API code must raise `OnyxError` from `backend/onyx/error_handling/exceptions.py` with an `OnyxErrorCode` from `backend/onyx/error_handling/error_codes.py`.
- Do not add new `HTTPException`, `fastapi.status`, or `starlette.status` usage in backend business code. `AGENTS.md` defines `OnyxError` as the standard, and the global handler returns `{"error_code": "...", "detail": "..."}`.
- Use `status_code_override` only when forwarding a dynamic upstream status. `backend/onyx/error_handling/exceptions.py` documents this pattern.
- For FastAPI APIs, return typed values from the function signature and do not set `response_model`. `backend/onyx/server/features/skill/api.py` is the preferred pattern; `response_model` occurrences in older files are not the pattern for new APIs.
- Fail loudly. Do not catch broad exceptions to silently skip work. When cleanup must be best-effort, log with context, as `_delete_old_bundle` does in `backend/onyx/server/features/skill/api.py`.
- DB helper modules must not commit transactions. `backend/onyx/db/skill.py` explicitly leaves commits to callers so multi-step API flows can roll back atomically.
- Celery tasks must use `@shared_task`, not app-specific task decorators. Every enqueue must provide `expires=`, as in `self.app.send_task(..., expires=RUN_EXPIRES_SECONDS)` in `backend/onyx/background/celery/tasks/scheduled_tasks/tasks.py`.
- Do not rely on Celery thread-pool time limits. Implement task budget/timeout logic inside the task or delegated executor.
- Every LLM, embedding, rerank, image, voice, or intent-classification call must be wrapped with `llm_generation_span(..., flow=LLMFlow.X, ...)` or `traced_llm_call(flow=LLMFlow.X, ...)`. Add new flow tags to `backend/onyx/tracing/flows.py`; do not pass raw strings.

## Logging

**Framework:** Backend `setup_logger`; Celery `task_logger`; frontend `console` only for deliberate client diagnostics.

**Patterns:**
- Backend modules define `logger = setup_logger()` as in `backend/onyx/server/features/skill/api.py`. Celery task modules use `task_logger` from `backend/onyx/background/celery/apps/app_base.py`.
- Prefer structured, contextual log messages with IDs and counts. `dispatch_due_scheduled_tasks` logs tenant, dispatched count, and skipped count in `backend/onyx/background/celery/tasks/scheduled_tasks/tasks.py`.
- Use `logger.exception(...)` or `task_logger.exception(...)` when stack traces matter. Use `warning` for recoverable cleanup failures.
- Avoid `print` in application code. Tests and setup code may print progress, such as `backend/tests/integration/conftest.py`.
- Frontend code has some `console.error` diagnostics in `web/src/lib/search/streamingUtils.ts` and `web/src/lib/user.ts`; keep new logging sparse and tied to actionable failures.

## Comments

**When to Comment:**
- Comment at logical boundaries, interfaces, invariants, and non-obvious flows. `backend/onyx/db/skill.py` documents access and transaction boundaries at the module level.
- Use comments for concurrency, transaction, and worker behavior. `backend/onyx/background/celery/tasks/scheduled_tasks/tasks.py` explains `FOR UPDATE SKIP LOCKED`, post-commit enqueue, and stuck-run sweeper semantics.
- In frontend components, comment only when a DOM ID, layout coupling, or effect is non-obvious. `web/src/layouts/settings-layouts.tsx` documents the `page-wrapper-scroll-container` dependency.
- Avoid commented-out code and disabled tests in new changes. If code is not active, delete it or track the work elsewhere.

**JSDoc/TSDoc:**
- Use JSDoc/TSDoc for shared frontend test utilities and page objects. `web/tests/setup/test-utils.tsx`, `web/tests/e2e/chat/ChatPage.ts`, and `web/tests/e2e/utils/onyxApiClient.ts` show the local style.
- Use Python docstrings for public helpers, fixtures, and tests where the purpose is not obvious. `backend/tests/README.md` and `backend/tests/conftest.py` are the reference style.

## Function Design

**Size:** Keep functions focused and extract named helpers for multi-step logic. Route handlers should orchestrate validation, DB calls, side effects, and response construction; DB helpers should own persistence details.

**Parameters:** Use keyword-only parameters for backend helpers with several inputs, as in `create_skill`, `replace_skill_bundle`, and `patch_skill` in `backend/onyx/db/skill.py`. Keep `db_session` explicit and pass it through rather than hiding DB access in global state.

**Return Values:** Return typed domain models, Pydantic response models, or `None` for no-content operations. Use tuples only when the contract is narrow and documented, such as `replace_skill_bundle(...) -> tuple[Skill, str]`.

## Module Design

**Exports:** Backend modules expose focused functions and classes directly from their domain files. Keep DB operations in `backend/onyx/db/` or `backend/ee/onyx/db/`; do not run database queries from unrelated directories.

**Barrel Files:** Frontend Opal uses package exports from `web/lib/opal/package.json` for `./components`, `./layouts`, `./core`, `./icons`, `./types`, and `./utils`. Use those public package paths in app code instead of reaching into internal component files unless extending Opal itself.

**Project Skill Index:** No repo-local `.codex/skills/` or `.agents/skills/` directories were detected. Use `AGENTS.md`, `web/AGENTS.md`, and `CONTRIBUTING.md` as the project-specific convention sources.

---

*Convention analysis: 2026-05-18*
