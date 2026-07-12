# Testing Patterns

**Analysis Date:** 2026-05-18

## Test Framework

**Runner:**
- Pytest `9.0.3` for backend tests.
  - Config: `backend/pytest.ini`
  - Shared fixtures: `backend/tests/conftest.py`
  - Main tier docs: `backend/tests/README.md`
- Jest `29.7.0` with `ts-jest` for frontend unit and jsdom integration tests.
  - Config: `web/jest.config.js`
  - Setup: `web/tests/setup/jest.setup.ts`
  - Render utilities: `web/tests/setup/test-utils.tsx`
- Playwright for browser E2E tests.
  - Config: `web/playwright.config.ts`
  - Global setup: `web/tests/e2e/global-setup.ts`
  - Output: `web/output/playwright/`

**Assertion Library:**
- Backend uses plain `assert`, `pytest.raises`, and `unittest.mock` / `pytest-mock`.
- Frontend Jest uses `expect`, `@testing-library/react`, `@testing-library/jest-dom`, and `@testing-library/user-event`.
- Playwright uses `expect` from `@playwright/test`, plus `expect.poll` and visual helpers like `expectElementScreenshot` from `web/tests/e2e/utils/visualRegression.ts`.

**Run Commands:**
```bash
source .venv/bin/activate
pytest -xv backend/tests/unit                                      # Backend unit tests
python -m dotenv -f .vscode/.env run -- pytest backend/tests/external_dependency_unit
python -m dotenv -f .vscode/.env run -- pytest backend/tests/integration
cd backend && pytest -m alembic tests/integration/tests/migrations/ # Migration tests
cd web && npm test                                                  # Jest
cd web && npm run test:watch                                        # Jest watch mode
cd web && npm run test:coverage                                     # Jest coverage
cd web && npm run test:ci                                           # Jest CI mode
cd web && npx playwright test <TEST_NAME>                           # Playwright E2E
cd web && npx playwright test --project admin                       # Admin E2E project
cd web && npx playwright test --project lite                        # Onyx Lite E2E project
pre-commit run --all-files                                          # Full repo quality gate
```

## Test File Organization

**Location:**
- Backend unit tests live in `backend/tests/unit/`. They do not assume external services.
- Backend external dependency unit tests live in `backend/tests/external_dependency_unit/`. They call functions directly while Postgres, Redis, Vespa, MinIO/S3, OpenAI, or other dependencies may be available.
- Backend integration tests live in `backend/tests/integration/`. They run against a real Onyx deployment and should not mock.
- Backend daily/secret-dependent tests live in `backend/tests/daily/`, with secret markers such as `pytest.mark.secrets`.
- Frontend Jest tests are co-located in `web/src/` and `web/lib/opal/src/`.
- Playwright E2E tests live in `web/tests/e2e/`, grouped by product area such as `web/tests/e2e/chat/`, `web/tests/e2e/admin/`, `web/tests/e2e/auth/`, and `web/tests/e2e/agents/`.

**Naming:**
- Backend: `test_*.py`, with directory-scoped `conftest.py` files.
- Frontend Jest: `*.test.ts` and `*.test.tsx`.
- Playwright: `*.spec.ts`.
- Page objects and helpers use PascalCase or descriptive utility names, for example `web/tests/e2e/chat/ChatPage.ts`, `web/tests/e2e/chat/InputBar.ts`, and `web/tests/e2e/utils/onyxApiClient.ts`.

**Structure:**
```text
backend/tests/
├── conftest.py
├── unit/
├── external_dependency_unit/
├── integration/
│   ├── conftest.py
│   ├── common_utils/
│   └── tests/
└── daily/

web/
├── src/**/ComponentOrUtil.test.ts(x)
├── lib/opal/src/**/*.test.ts(x)
├── tests/setup/
└── tests/e2e/**/*.spec.ts
```

## Test Structure

**Suite Organization:**
```python
# backend/tests/unit/onyx/tools/test_tool_runner.py
def _make_tool_call(...) -> ToolCallKickoff:
    return ToolCallKickoff(...)


class TestMergeToolCalls:
    def test_empty_list(self) -> None:
        result = _merge_tool_calls([])
        assert result == []
```

```typescript
// web/src/app/auth/login/EmailPasswordForm.test.tsx
describe("Email/Password Login Workflow", () => {
  let fetchSpy: jest.SpyInstance;

  beforeEach(() => {
    jest.clearAllMocks();
    fetchSpy = jest.spyOn(global, "fetch");
  });

  afterEach(() => {
    fetchSpy.mockRestore();
  });

  test("allows user to login with valid credentials", async () => {
    const user = setupUser();
    fetchSpy.mockResolvedValueOnce({ ok: true, json: async () => ({}) } as Response);
    render(<EmailPasswordForm isSignup={false} />);
    await user.click(screen.getByRole("button", { name: /sign in/i }));
  });
});
```

```typescript
// web/tests/e2e/chat/input_bar_behaviors.spec.ts
test.describe("Core Text Input & Submission", () => {
  test.beforeEach(async ({ chatPage }) => {
    resetTurnCounter();
    await chatPage.goto();
    await mockChatEndpoint(chatPage.page, buildMockStream("Mock response"));
  });

  test("typing and pressing Enter sends the message", async ({ chatPage }) => {
    await chatPage.inputBar.fill("hello");
    await chatPage.inputBar.send();
    await chatPage.expectHumanMessage("hello");
  });
});
```

**Patterns:**
- Backend tests use typed fixtures and helper factories. `backend/tests/unit/onyx/tools/test_search_llm_json.py` uses `_make_chunk` and `_make_section` helpers to isolate the behavior under test.
- Backend unit tests can group related scenarios in classes. `TestSafeTitlePassthrough`, `TestUnsafeCharacterReplacement`, and `TestLengthCap` in `backend/tests/unit/onyx/tools/test_search_llm_json.py` show this structure.
- Integration tests should use shared fixtures and Manager classes rather than raw `requests`. `backend/tests/integration/tests/streaming_endpoints/test_chat_stream.py` uses `ChatSessionManager`, `LLMProviderManager`, `admin_user`, `basic_user`, and `document_builder`.
- Playwright tests should use fixtures and page objects. `web/tests/e2e/chat/fixtures.ts` creates authenticated worker-user pages and a `ChatPage`; specs interact through `chatPage.inputBar` rather than duplicating locators.
- Frontend Jest component tests should import `render`, `screen`, `waitFor`, and `setupUser` from `@tests/setup/test-utils`, not directly from Testing Library.
- Use `pytest-repeat` for suspected flakes, as documented in `backend/tests/README.md`: `pytest --count=50 -x backend/tests/unit/path/to/test.py::test_name`.

## Mocking

**Framework:** Python `unittest.mock` / `pytest-mock`; Jest mocks/spies; Playwright route/API helpers.

**Patterns:**
```python
# backend/tests/external_dependency_unit/tracing/test_llm_span_recording.py
@pytest.fixture
def mock_span() -> MagicMock:
    span = MagicMock()
    span.span_data = GenerationSpanData()
    return span
```

```typescript
// web/src/app/auth/login/EmailPasswordForm.test.tsx
jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: jest.fn(), refresh: jest.fn() }),
}));
```

```typescript
// web/tests/e2e/chat/fixtures.ts
export const test = base.extend<{ api: OnyxApiClient; chatPage: ChatPage }>({
  chatPage: async ({ page }, use, testInfo) => {
    await page.context().clearCookies();
    await loginAsWorkerUser(page, testInfo.workerIndex);
    await use(new ChatPage(page));
  },
});
```

**What to Mock:**
- In backend unit tests, mock all I/O and external systems. Use this tier for isolated logic such as parsing, model selection, tracing helpers, and utility behavior.
- In external dependency unit tests, mock only flakey services or internals that need controlled assertions; keep real DB/cache/search interactions when those are the point of the test.
- In frontend Jest tests, mock Next.js router/navigation, fetch responses, SWR hooks, and provider components as needed. Central reusable mocks live under `web/tests/setup/mocks/`.
- In Playwright tests, mock backend streaming or chat endpoints when the UI behavior is the subject. `web/tests/e2e/chat/input_bar_behaviors.spec.ts` uses `mockChatEndpoint` and `buildMockStream`.

**What NOT to Mock:**
- Do not mock in backend integration tests under `backend/tests/integration/`; they run against a real Onyx deployment.
- Do not bypass the frontend when live-testing backend behavior from an app flow. Project instructions require calling through frontend routes such as `http://localhost:3000/api/persona`, not direct backend `:8080` routes.
- Do not create integration-test users directly through utility methods when a fixture exists. Prefer `admin_user`, `basic_user`, `new_admin_user`, and other fixtures from `backend/tests/integration/conftest.py`.

## Fixtures and Factories

**Test Data:**
```python
# backend/tests/integration/conftest.py
@pytest.fixture
def document_builder(admin_user: DATestUser) -> DocumentBuilderType:
    def _document_builder(contents: list[str]) -> list[SimpleTestDocument]:
        docs = [
            DocumentManager.seed_doc_with_content(...)
            for content in contents
        ]
        return docs
    return _document_builder
```

```typescript
// web/tests/setup/test-utils.tsx
function AllTheProviders({ children, swrConfig = {} }: AllProvidersProps) {
  return (
    <SWRConfig value={{ dedupingInterval: 0, provider: () => new Map(), ...swrConfig }}>
      <TooltipPrimitive.Provider>{children}</TooltipPrimitive.Provider>
    </SWRConfig>
  );
}
```

**Location:**
- Shared backend fixtures: `backend/tests/conftest.py`.
- Integration fixtures and managers: `backend/tests/integration/conftest.py` and `backend/tests/integration/common_utils/managers/`.
- External dependency fixtures: `backend/tests/external_dependency_unit/conftest.py` plus directory-level files such as `backend/tests/external_dependency_unit/document_index/conftest.py`.
- Jest setup and render utilities: `web/tests/setup/jest.setup.ts` and `web/tests/setup/test-utils.tsx`.
- Playwright global state and fixtures: `web/tests/e2e/global-setup.ts`, `web/tests/e2e/chat/fixtures.ts`, and shared API/page utilities under `web/tests/e2e/utils/`.
- Playwright auth storage state files are generated by global setup (`admin_auth.json`, `admin2_auth.json`, and `worker*_auth.json`) and referenced from `web/playwright.config.ts`.

## Coverage

**Requirements:** No explicit coverage threshold is configured for Python or Jest.

**View Coverage:**
```bash
cd web && npm run test:coverage
cd web && npm test -- --ci --coverage --maxWorkers=50%
```

- `web/jest.config.js` collects coverage from `src/**/*.{ts,tsx}` and excludes declarations, stories, tests, `node_modules`, and `.next`.
- `.github/workflows/pr-jest-tests.yml` uploads `web/coverage` as a CI artifact.
- Backend CI runs unit tests through `.github/workflows/pr-python-tests.yml` without a coverage threshold.

## Test Types

**Unit Tests:**
- Scope: isolated logic without external services.
- Backend location: `backend/tests/unit/` (309 `test_*.py` files detected).
- Frontend location: `web/src/**/*.test.ts(x)` and `web/lib/opal/src/**/*.test.ts(x)` (35 Jest test files detected).
- Use for utility functions, pure model behavior, parsing/sanitization, tracing helpers, and React components that can be rendered with test providers.

**External Dependency Unit Tests:**
- Scope: function-level tests with real external dependencies available but without Onyx app containers.
- Location: `backend/tests/external_dependency_unit/` (90 `test_*.py` files detected).
- Use when a real database, Redis, Vespa, MinIO/S3, or provider call is needed but full integration setup is unnecessary.

**Integration Tests:**
- Scope: real Onyx deployment, no mocking.
- Location: `backend/tests/integration/` (116 `test_*.py` files detected).
- Use Managers under `backend/tests/integration/common_utils/managers/`; prefer fixtures over direct utility calls.
- Tests are parallelized at directory level in CI. Logs for live/integration debugging are under `backend/log/<service_name>_debug.log`.

**E2E Tests:**
- Framework: Playwright.
- Location: `web/tests/e2e/` (65 `*.spec.ts` files detected).
- Projects in `web/playwright.config.ts`: `admin`, `exclusive`, and `lite`.
- Global setup provisions users, saves storage states, promotes admin2, and ensures a public LLM provider via `web/tests/e2e/utils/onyxApiClient.ts`.

**Database Migration Tests:**
- Scope: Alembic migrations.
- Location: `backend/tests/integration/tests/migrations/`.
- Command: `cd backend && pytest -m alembic tests/integration/tests/migrations/`.

**Daily / Secret-Dependent Tests:**
- Location: `backend/tests/daily/`.
- Use `pytest.mark.secrets(...)` and daily infrastructure. Do not use this tier for ordinary PR checks unless the behavior needs real third-party credentials.

## Common Patterns

**Async Testing:**
```typescript
// Jest component async UI assertion
await waitFor(() => {
  expect(screen.getByText(/^Invalid email or password$/i)).toBeInTheDocument();
});
```

```typescript
// Playwright polling for async backend/UI state
await expect.poll(async () => {
  const response = await api.getSomething();
  return response.status();
}).toBe(404);
```

**Error Testing:**
```python
with pytest.raises(ValueError, match="expected message"):
    function_under_test()
```

```typescript
fetchSpy.mockResolvedValueOnce({
  ok: false,
  status: 401,
  json: async () => ({ detail: "LOGIN_BAD_CREDENTIALS" }),
} as Response);
```

**Visual Regression:**
- Use `expectElementScreenshot` from `web/tests/e2e/utils/visualRegression.ts`.
- `web/playwright.config.ts` allows up to `maxDiffPixelRatio: 0.01` and stores traces on failure.

**EE Mode:**
- Use the shared `enable_ee` fixture from `backend/tests/conftest.py`. For a whole directory, wrap it in an autouse fixture inside that directory's `conftest.py`; do not put `pytestmark` in `conftest.py`.

---

*Testing analysis: 2026-05-18*
