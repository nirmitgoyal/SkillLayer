# Connect-Slack Gate Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Tenants with no Slack connector see a "Connect Slack first" banner on the Suggest Skills floor and a disabled Suggest Skills button, instead of a guaranteed-empty 15-minute "Grounding in progress" sweep.

**Architecture:** One new server-derived boolean (`slack_connected`) rides the existing `GET /trust-packet/suggestions` response. The FE adapter passes it through fail-open (missing/loading/error = connected). Two consumers: a warning banner in `SkilllayerFloor`, and a disabled button + defensive early-return in `SkilllayerSkillsPage`. No new routes, hooks, or migrations.

**Tech Stack:** FastAPI + Pydantic (backend), Next.js + SWR + Jest/RTL (frontend), pytest + monkeypatch (backend tests).

**Spec:** `docs/superpowers/specs/2026-07-10-connect-slack-gate-design.md`

## Global Constraints

- Branch: `feat/connect-slack-gate` (create from `main` before Task 1; use a worktree if executing via superpowers:using-git-worktrees).
- Never push to the `heroku` git remote; do not push `main` (pushing `origin/main` auto-deploys prod).
- Commit ONLY the paths named in each task (`git add <explicit paths>`); the working tree may be shared with other agents.
- No em-dashes or en-dashes anywhere (code, comments, UI copy) - plain hyphens only.
- Backend: strict typing (`uv run ty check` on touched files must be clean); `uv run ruff check --fix && uv run ruff format` before each backend commit.
- Frontend: formatter is oxfmt, NOT prettier (`cd web && npm run format` if needed); never use `dark:` Tailwind classes; user-visible text renders through the Opal `Text` component (CandidateBanner already does this).
- UI copy (exact, from the approved spec):
  - Banner title: `Connect Slack to get skill suggestions`
  - Banner body: `Suggestions are mined from your Slack workspace. Connect Slack and let it index, then run Suggest Skills.`
  - Banner CTA label: `Connect Slack`, routing to `/admin/connectors/slack`
  - Button tooltip: `Connect Slack first - suggestions are mined from your Slack workspace.`
- Fail-open rule (spec): the gate engages ONLY on an explicit `slack_connected === false`. Missing field, loading, or fetch error must behave as connected.

---

### Task 1: Backend - `slack_connected` on the suggestions response

**Files:**

- Modify: `backend/onyx/skills/trust_packet/compose.py` (the `SuggestionFloor` model, ~line 90)
- Modify: `backend/onyx/server/features/trust_packet/api.py` (`list_trust_packet_suggestions`, ~line 451-476)
- Test: `backend/tests/unit/onyx/server/features/trust_packet/test_suggestions_api.py`

**Interfaces:**

- Consumes: `fetch_connectors(db_session, sources=[DocumentSource.SLACK])` from `onyx.db.connector` (already exists, returns a list of `Connector` rows); `DocumentSource` from `onyx.configs.constants`.
- Produces: `SuggestionFloor.slack_connected: bool` (default `True`), set explicitly by the endpoint. Task 2's wire type mirrors this field name exactly: `slack_connected`.

- [ ] **Step 1: Write the failing tests**

In `backend/tests/unit/onyx/server/features/trust_packet/test_suggestions_api.py`:

1. Extend the `_wire` helper so every test stubs `fetch_connectors` (the handler will call it with a `SimpleNamespace` session, so it must always be patched). Add a keyword and a monkeypatch line:

```python
def _wire(
    monkeypatch,  # noqa: ANN001
    *,
    candidates: list[SimpleNamespace],
    runs: list[SimpleNamespace],
    cache: list[SimpleNamespace],
    stored_business_types: tuple[BusinessType, ...] = (),
    hidden_slugs: frozenset[str] = frozenset(),
    slack_connectors: list[SimpleNamespace] | None = None,
) -> None:
```

and inside the body, after the existing `get_hidden_slugs` patch:

```python
    # The endpoint gates "Suggest Skills" on a Slack connector row existing;
    # stub the connector lookup so unit tests stay DB-free.
    monkeypatch.setattr(
        tp_api,
        "fetch_connectors",
        lambda _db, *, sources: list(slack_connectors or []),  # noqa: ARG005
    )
```

2. Add two tests at the end of the file:

```python
def test_slack_disconnected_when_no_slack_connector(monkeypatch) -> None:  # noqa: ANN001
    _wire(monkeypatch, candidates=[], runs=[], cache=[])
    floor = _suggestions([BusinessType.ECOMMERCE])
    assert floor.slack_connected is False


def test_slack_connected_with_a_slack_connector(monkeypatch) -> None:  # noqa: ANN001
    _wire(
        monkeypatch,
        candidates=[],
        runs=[],
        cache=[],
        slack_connectors=[SimpleNamespace(id=8, source="SLACK")],
    )
    floor = _suggestions([BusinessType.ECOMMERCE])
    assert floor.slack_connected is True
```

- [ ] **Step 2: Run tests to verify they fail**

Run (repo root, venv active):

```bash
uv run pytest backend/tests/unit/onyx/server/features/trust_packet/test_suggestions_api.py -xv
```

Expected: FAIL - `AttributeError: <module ...api...> has no attribute 'fetch_connectors'` (monkeypatch cannot patch a name the module does not import yet). That is the RED signal.

- [ ] **Step 3: Implement**

In `backend/onyx/skills/trust_packet/compose.py`, add the field to `SuggestionFloor` (keep `frozen=True, extra="forbid"`):

```python
class SuggestionFloor(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    rows: tuple[SuggestionRow, ...]
    catalog_version: str
    # Catalog slugs the reviewer hid (T14), in catalog order. Excluded
    # from ``rows``; surfaced so the frontend can render "Hidden (N) - Show all"
    # with per-slug unhide (T23).
    hidden_slugs: tuple[str, ...] = ()
    # Tenant has at least one Slack connector row. Endpoint-level tenant state
    # (discovery mines Slack evidence only, so the floor gates "Suggest Skills"
    # on it); compose_suggestion_floor never sets it. Defaults True: fail-open.
    slack_connected: bool = True
```

(Keep the existing `hidden_slugs` comment as-is if it differs; only add the two new lines plus their comment.)

In `backend/onyx/server/features/trust_packet/api.py`, add imports (skip any that already exist in the import block):

```python
from onyx.configs.constants import DocumentSource
from onyx.db.connector import fetch_connectors
```

and change the tail of `list_trust_packet_suggestions` from:

```python
    candidate_rows = list_all_candidate_skills(db_session, include_dismissed=False)
    return compose_suggestion_floor(
        catalog_entries=catalog_entries,
        candidate_rows=candidate_rows,
        generated_slugs=_generated_skill_slugs(db_session),
        catalog_version=CATALOG_VERSION,
        suppressed_slugs=get_hidden_slugs(),
    )
```

to:

```python
    candidate_rows = list_all_candidate_skills(db_session, include_dismissed=False)
    floor = compose_suggestion_floor(
        catalog_entries=catalog_entries,
        candidate_rows=candidate_rows,
        generated_slugs=_generated_skill_slugs(db_session),
        catalog_version=CATALOG_VERSION,
        suppressed_slugs=get_hidden_slugs(),
    )
    # Discovery mines indexed Slack evidence only: with no Slack connector a
    # sweep is guaranteed empty, so the floor gates "Suggest Skills" on this.
    slack_connected = bool(
        fetch_connectors(db_session, sources=[DocumentSource.SLACK])
    )
    return floor.model_copy(update={"slack_connected": slack_connected})
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
uv run pytest backend/tests/unit/onyx/server/features/trust_packet/test_suggestions_api.py -xv
```

Expected: ALL PASS (the pre-existing tests too - they route through the extended `_wire`).

Also run the sibling compose suite (the model gained a defaulted field; nothing should break):

```bash
uv run pytest backend/tests/unit/onyx/skills/trust_packet -x -q
```

Expected: PASS.

- [ ] **Step 5: Lint, type-check, commit**

```bash
uv run ruff check --fix backend/onyx/skills/trust_packet/compose.py backend/onyx/server/features/trust_packet/api.py backend/tests/unit/onyx/server/features/trust_packet/test_suggestions_api.py
uv run ruff format backend/onyx/skills/trust_packet/compose.py backend/onyx/server/features/trust_packet/api.py backend/tests/unit/onyx/server/features/trust_packet/test_suggestions_api.py
uv run ty check
git add backend/onyx/skills/trust_packet/compose.py backend/onyx/server/features/trust_packet/api.py backend/tests/unit/onyx/server/features/trust_packet/test_suggestions_api.py
git commit -m "feat(trust-packet): expose slack_connected on the suggestions floor response

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 2: FE wire type + view-model pass-through (fail-open)

**Files:**

- Modify: `web/src/lib/trustPacket/suggestionFloor.interfaces.ts` (`SuggestionFloorWire` ~line 155, `SuggestionFloor` ~line 123)
- Modify: `web/src/lib/trustPacket/floorViewModel.ts` (`composeFloorViewModel`, ~line 127)
- Test: `web/src/lib/trustPacket/floorViewModel.test.ts`

**Interfaces:**

- Consumes: `SuggestionFloor.slack_connected` wire field from Task 1 (JSON key `slack_connected`, boolean).
- Produces: `SuggestionFloorWire.slack_connected?: boolean` (optional wire field) and `SuggestionFloor.slack_connected: boolean` (required, derived fail-open). Tasks 3 and 4 read `slack_connected` under exactly these names.

- [ ] **Step 1: Write the failing test**

Append to `web/src/lib/trustPacket/floorViewModel.test.ts` (reuse the file's existing imports of `composeFloorViewModel` and `SuggestionFloorWire`; add any missing import from the same modules already imported there):

```typescript
describe("slack_connected pass-through", () => {
  function wireWith(
    overrides: Partial<SuggestionFloorWire>,
  ): SuggestionFloorWire {
    return { rows: [], catalog_version: "v1", hidden_slugs: [], ...overrides };
  }

  it("defaults to connected when the wire field is missing (fail-open)", () => {
    const floor = composeFloorViewModel(wireWith({}), new Map(), {
      settling: false,
    });
    expect(floor.slack_connected).toBe(true);
  });

  it("is false only on an explicit wire false", () => {
    const floor = composeFloorViewModel(
      wireWith({ slack_connected: false }),
      new Map(),
      { settling: false },
    );
    expect(floor.slack_connected).toBe(false);
  });

  it("is true on an explicit wire true", () => {
    const floor = composeFloorViewModel(
      wireWith({ slack_connected: true }),
      new Map(),
      { settling: false },
    );
    expect(floor.slack_connected).toBe(true);
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd web && npm test -- floorViewModel
```

Expected: FAIL - TypeScript error on `slack_connected` (property does not exist) or `expect(received).toBe(true)` with `received: undefined`.

- [ ] **Step 3: Implement**

In `web/src/lib/trustPacket/suggestionFloor.interfaces.ts`:

Add to `SuggestionFloorWire`:

```typescript
export interface SuggestionFloorWire {
  rows: SuggestionRowWire[];
  catalog_version: string;
  hidden_slugs: string[];
  /**
   * Tenant has at least one Slack connector (discovery mines Slack evidence
   * only). Optional: payloads from older servers omit it - the adapter treats
   * missing as connected (fail-open).
   */
  slack_connected?: boolean;
}
```

Add to the client `SuggestionFloor` interface (below `hidden_slugs`):

```typescript
/** Fail-open: false only when the server explicitly said so. Gates the floor banner + Suggest button. */
slack_connected: boolean;
```

In `web/src/lib/trustPacket/floorViewModel.ts`, inside `composeFloorViewModel`'s returned object (after `hidden_slugs`):

```typescript
    // Fail-open: only an explicit false engages the connect-Slack gate.
    slack_connected: wire.slack_connected !== false,
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd web && npm test -- floorViewModel && npm run types:check
```

Expected: tests PASS, types clean.

- [ ] **Step 5: Commit**

```bash
git add web/src/lib/trustPacket/suggestionFloor.interfaces.ts web/src/lib/trustPacket/floorViewModel.ts web/src/lib/trustPacket/floorViewModel.test.ts
git commit -m "feat(skills-floor): thread slack_connected through the floor view-model fail-open

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 3: Floor banner - "Connect Slack to get skill suggestions"

**Files:**

- Modify: `web/src/sections/skilllayer/SkilllayerFloor.tsx`
- Test: `web/src/sections/skilllayer/SkilllayerFloor.test.tsx`

**Interfaces:**

- Consumes: `floor.slack_connected: boolean` from Task 2's view-model; `CandidateBanner` props `{ tier, title, body, recoveryLabel, onRecover }` (existing component at `web/src/sections/skilllayer/CandidateBanner.tsx`).
- Produces: exported const `SLACK_CONNECT_PATH = "/admin/connectors/slack"` from `SkilllayerFloor.tsx` (tests import it).

- [ ] **Step 1: Write the failing tests**

`SkilllayerFloor.test.tsx` already mocks `useSuggestionFloor` (`mockUseSuggestionFloor`), `useTrustPacketSkills` (`mockUseTrustPacketSkills`), and exposes `mockFloorMutate`. It does NOT yet mock `next/navigation` - add near the other `jest.mock` calls at the top:

```typescript
const mockRouterPush = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockRouterPush }),
}));
```

Append tests (follow the file's existing pattern of casting mock returns; reuse its existing helpers if a wire-fixture builder already exists, otherwise use the inline literals below):

```typescript
describe("connect-Slack gate banner", () => {
  function renderFloorWith(slackConnected: boolean | undefined) {
    mockUseSuggestionFloor.mockReturnValue({
      data: {
        rows: [],
        catalog_version: "v1",
        hidden_slugs: [],
        ...(slackConnected === undefined
          ? {}
          : { slack_connected: slackConnected }),
      },
      error: undefined,
      mutate: mockFloorMutate,
      isLoading: false,
      isValidating: false,
    } as unknown as ReturnType<UseSuggestionFloor>);
    mockUseTrustPacketSkills.mockReturnValue({
      data: { skills: [] },
      error: undefined,
      mutate: jest.fn(),
      isLoading: false,
      isValidating: false,
    } as unknown as ReturnType<UseTrustPacketSkills>);
    return render(
      <SkilllayerFloor
        businessTypes={["ecommerce"]}
        settling={false}
        generatingId={null}
        onGenerate={jest.fn()}
        onReground={jest.fn()}
      />
    );
  }

  it("shows the banner and routes to the Slack connector page", async () => {
    const user = userEvent.setup();
    renderFloorWith(false);
    expect(
      screen.getByText("Connect Slack to get skill suggestions")
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Connect Slack" }));
    expect(mockRouterPush).toHaveBeenCalledWith("/admin/connectors/slack");
  });

  it("renders no banner when connected", () => {
    renderFloorWith(true);
    expect(
      screen.queryByText("Connect Slack to get skill suggestions")
    ).not.toBeInTheDocument();
  });

  it("renders no banner when the wire field is missing (fail-open)", () => {
    renderFloorWith(undefined);
    expect(
      screen.queryByText("Connect Slack to get skill suggestions")
    ).not.toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd web && npm test -- SkilllayerFloor.test
```

Expected: the three new tests FAIL (banner text not found / no button named "Connect Slack"); pre-existing tests still PASS.

- [ ] **Step 3: Implement**

In `web/src/sections/skilllayer/SkilllayerFloor.tsx`:

1. Add imports:

```typescript
import { useRouter } from "next/navigation";
import CandidateBanner from "@/sections/skilllayer/CandidateBanner";
```

2. Below the existing `FLOOR_SUBTITLE` const:

```typescript
// The admin page that owns Slack connector setup; the banner only routes there.
export const SLACK_CONNECT_PATH = "/admin/connectors/slack";
```

3. Inside the component, next to the other hooks: `const router = useRouter();`

4. In the returned JSX, directly ABOVE `<SkilllayerFloorBanner ... />`:

```tsx
{
  floor?.slack_connected === false && (
    <CandidateBanner
      tier="warning"
      title="Connect Slack to get skill suggestions"
      body="Suggestions are mined from your Slack workspace. Connect Slack and let it index, then run Suggest Skills."
      recoveryLabel="Connect Slack"
      onRecover={() => router.push(SLACK_CONNECT_PATH)}
    />
  );
}
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd web && npm test -- SkilllayerFloor.test && npm run types:check
```

Expected: PASS, types clean.

- [ ] **Step 5: Commit**

```bash
git add web/src/sections/skilllayer/SkilllayerFloor.tsx web/src/sections/skilllayer/SkilllayerFloor.test.tsx
git commit -m "feat(skills-floor): connect-Slack banner when the tenant has no Slack connector

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 4: Page - disable Suggest Skills + defensive gate

**Files:**

- Modify: `web/src/sections/skilllayer/SkilllayerSkillsPage.tsx` (imports; component body; `handleSuggestSkills` ~line 187; the Suggest button ~line 439-456)
- Test: `web/src/sections/skilllayer/SkilllayerSkillsPage.test.tsx`

**Interfaces:**

- Consumes: `useSuggestionFloor(businessTypes)` from `@/lib/trustPacket/suggestionFloor.svc` (SWR; same key as the floor's own call, so SWR dedupes - no extra request) and the wire field `slack_connected?: boolean` from Task 2.
- Produces: nothing consumed by later tasks.

- [ ] **Step 1: Write the failing tests**

In `SkilllayerSkillsPage.test.tsx`:

1. Extend the existing `jest.mock("@/lib/trustPacket/suggestionFloor.svc", ...)` factory (~line 168). Add alongside the existing type aliases:

```typescript
type UseSuggestionFloorHook =
  typeof import("@/lib/trustPacket/suggestionFloor.svc").useSuggestionFloor;
const mockUseSuggestionFloor = jest.fn<
  ReturnType<UseSuggestionFloorHook>,
  Parameters<UseSuggestionFloorHook>
>();
```

and change the factory to:

```typescript
jest.mock("@/lib/trustPacket/suggestionFloor.svc", () => ({
  useBusinessTypes: (...args: Parameters<UseBusinessTypes>) =>
    mockUseBusinessTypes(...args),
  setBusinessTypes: (...args: Parameters<SetBusinessTypes>) =>
    mockSetBusinessTypes(...args),
  useSuggestionFloor: (...args: Parameters<UseSuggestionFloorHook>) =>
    mockUseSuggestionFloor(...args),
}));
```

2. In the top-level `beforeEach`, add a fail-open default so every pre-existing test keeps its behavior:

```typescript
mockUseSuggestionFloor.mockReturnValue({
  data: undefined,
  error: undefined,
  isLoading: false,
  isValidating: false,
  mutate: jest.fn(),
} as unknown as ReturnType<UseSuggestionFloorHook>);
```

3. Add tests (place near the other Suggest Skills tests; `mockUseBusinessTypes` returning a stored selection seeds `selectedBusinessTypes`, which renders the button enabled by default):

```typescript
describe("connect-Slack gate on Suggest Skills", () => {
  function floorReturning(slackConnected: boolean) {
    mockUseSuggestionFloor.mockReturnValue({
      data: {
        rows: [],
        catalog_version: "v1",
        hidden_slugs: [],
        slack_connected: slackConnected,
      },
      error: undefined,
      isLoading: false,
      isValidating: false,
      mutate: jest.fn(),
    } as unknown as ReturnType<UseSuggestionFloorHook>);
  }

  it("disables the button and never starts detection when Slack is disconnected", async () => {
    mockUseBusinessTypes.mockReturnValue({
      data: { business_types: ["ecommerce"] },
      error: undefined,
      isLoading: false,
      isValidating: false,
      mutate: jest.fn(),
    } as unknown as ReturnType<UseBusinessTypes>);
    floorReturning(false);
    const user = userEvent.setup();
    render(<SkilllayerSkillsPage />);
    const button = await screen.findByRole("button", {
      name: "Suggest skills",
    });
    expect(button).toBeDisabled();
    await user.click(button);
    expect(mockRunTrustPacketDetection).not.toHaveBeenCalled();
  });

  it("keeps the button enabled when the floor fetch has no data or errored (fail-open)", async () => {
    mockUseBusinessTypes.mockReturnValue({
      data: { business_types: ["ecommerce"] },
      error: undefined,
      isLoading: false,
      isValidating: false,
      mutate: jest.fn(),
    } as unknown as ReturnType<UseBusinessTypes>);
    // data undefined + error set = the errored SWR shape; missing data alone
    // (the beforeEach default) takes the same code path.
    mockUseSuggestionFloor.mockReturnValue({
      data: undefined,
      error: new Error("boom"),
      isLoading: false,
      isValidating: false,
      mutate: jest.fn(),
    } as unknown as ReturnType<UseSuggestionFloorHook>);
    render(<SkilllayerSkillsPage />);
    const button = await screen.findByRole("button", {
      name: "Suggest skills",
    });
    expect(button).toBeEnabled();
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd web && npm test -- SkilllayerSkillsPage.test
```

Expected: the disconnected test FAILS (`expect(button).toBeDisabled()` - button is enabled); the fail-open test PASSES already; every pre-existing test PASSES (the beforeEach default keeps them fail-open).

- [ ] **Step 3: Implement**

In `web/src/sections/skilllayer/SkilllayerSkillsPage.tsx`:

1. Add `useSuggestionFloor` to the existing import from `@/lib/trustPacket/suggestionFloor.svc`.

2. In the component body, after `selectedBusinessTypes` is declared (the hook needs it):

```typescript
// Same SWR key as the floor's own fetch, so this dedupes to one request.
// Fail-open: only an explicit false disables the button (mirrors the
// GitHub gate's isKnownDisconnected).
const { data: floorWire } = useSuggestionFloor(selectedBusinessTypes);
const isKnownSlackDisconnected = floorWire?.slack_connected === false;
```

3. In `handleSuggestSkills`, directly after the `businessTypes.length === 0` early return:

```typescript
// Discovery mines Slack evidence only; without a Slack connector a sweep
// is guaranteed empty. The button is disabled too - this is the backstop.
if (isKnownSlackDisconnected) {
  return;
}
```

4. Update the Suggest button (~line 439): change `disabled` to

```tsx
            disabled={
              isSuggesting ||
              selectedBusinessTypes.length === 0 ||
              isKnownSlackDisconnected
            }
```

and the `title` ternary chain to:

```tsx
            title={
              isSuggesting
                ? "Skill detection is already running."
                : isKnownSlackDisconnected
                  ? "Connect Slack first - suggestions are mined from your Slack workspace."
                  : selectedBusinessTypes.length === 0
                    ? "Pick a business type below to suggest skills."
                    : "Scan approved evidence for new skill suggestions."
            }
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd web && npm test -- SkilllayerSkillsPage.test && npm run types:check
```

Expected: ALL PASS (new + pre-existing), types clean.

- [ ] **Step 5: Commit**

```bash
git add web/src/sections/skilllayer/SkilllayerSkillsPage.tsx web/src/sections/skilllayer/SkilllayerSkillsPage.test.tsx
git commit -m "feat(skills-floor): disable Suggest Skills while the tenant has no Slack connector

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 5: Full quality gates

**Files:**

- No new files; fixes only if a gate fails (commit any fix to the file it touches).

**Interfaces:**

- Consumes: everything above.
- Produces: a branch ready for `/ship` (PR).

- [ ] **Step 1: Backend suite + lint + types**

```bash
uv run pytest backend/tests/unit/onyx/server/features/trust_packet backend/tests/unit/onyx/skills/trust_packet -q
uv run ty check
uv run ruff check && uv run ruff format --check backend
```

Expected: PASS. (Known pre-existing red baseline exists in this repo - only NEW failures block; compare against `main` if anything fails.)

- [ ] **Step 2: Frontend suite + lint + format + types**

```bash
cd web && npm test -- floorViewModel SkilllayerFloor.test SkilllayerSkillsPage.test && npm run types:check && npm run lint && npm run format:check
```

Expected: PASS. If `format:check` fails, run `npm run format` and commit the churn (oxfmt reformats whole pre-Oxc files - commit it).

- [ ] **Step 3: Brand-leakage guard (touching the /app/skills surface requires it)**

```bash
cd web && npm run brand:leakage:check
```

Expected: PASS.

- [ ] **Step 4: CI-parity diff check**

```bash
.github/scripts/check-pr-quality.sh
```

Expected: PASS; commit any generated formatting fixes (only files this feature touched).

- [ ] **Step 5: Final commit (if any gate produced fixes)**

```bash
git status --short
git add <only files changed by gate fixes>
git commit -m "chore(skills-floor): quality-gate fixes for connect-Slack gate

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

Then hand off: use the `/ship` skill (or superpowers:finishing-a-development-branch) to open the PR - title `feat(skills-floor): gate Suggest Skills on a connected Slack workspace`. Do NOT merge to `main` without the user; `origin/main` auto-deploys production.
