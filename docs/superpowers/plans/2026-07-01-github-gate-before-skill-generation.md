# Connect-GitHub soft gate before skill generation — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** When GitHub is not connected, intercept both skill-generation triggers ("Suggest Skills" and single-candidate "Generate") with a modal that offers to connect GitHub or generate anyway.

**Architecture:** A single `useConnectGitHubGate()` hook wraps the existing `useGitHubConnectStatus()` SWR hook and owns the modal's open/stashed-action state plus routing to the existing `/admin/skills/github` connect panel. Both generation funnels in `SkilllayerSkillsPage.tsx` self-gate at their top via a `bypassGate` parameter, so every existing call site stays untouched. Purely frontend — no backend, API, or DB change.

**Tech Stack:** Next.js (App Router, `next/navigation`), React, SWR, Jest + React Testing Library 16 (`renderHook`), Opal design system, oxfmt/oxlint.

## Global Constraints

- **Frontend only** — no backend, API, or DB change. The gate is a soft nudge; generation is never rejected server-side.
- **Gate condition:** block only when `useGitHubConnectStatus().data?.connected === false`. Loading/error (`data === undefined`) → **fail-open** (proceed, no modal).
- **Route target for "Connect GitHub":** `/admin/skills/github` (exact string).
- **Formatter is oxfmt, never prettier.** Touched files get whole-file reformat churn — commit it. Verify with `cd web && npm run format:check`.
- **Brand leakage guard:** `/app/skills` is protected chrome → `cd web && npm run brand:leakage:check` must pass before the final commit.
- **Component standards (`web/CLAUDE.md`):** Opal `Button`/`Text` only (no raw `<button>`), custom color classes only (no `dark:`), absolute `@/` imports, regular `function` components, hook-per-file under `web/src/hooks`.
- **Checks:** `cd web && npm run types:check` · `cd web && npm run lint` · `cd web && npx jest <path>`.
- All work on branch `feat/github-gate-before-skill-gen` (already checked out; spec already committed there).

---

### Task 1: `useConnectGitHubGate` hook

**Files:**

- Create: `web/src/hooks/useConnectGitHubGate.ts`
- Test: `web/src/hooks/useConnectGitHubGate.test.ts`

**Interfaces:**

- Consumes: `useGitHubConnectStatus()` from `@/lib/trustPacket/githubConnect` — returns an SWR result whose `.data` is `GitHubConnectStatusResponse | undefined` where `GitHubConnectStatusResponse = { connected: boolean; account_login: string | null; target_repo: string | null; publish_state: "app_uninstalled" | "permission_denied" | "repo_moved" | null }`. `useRouter()` from `next/navigation`.
- Produces (relied on by Task 2):

  ```ts
  export const GITHUB_CONNECT_PATH = "/admin/skills/github";
  export interface ConnectGitHubGate {
    isKnownDisconnected: boolean;
    requestGate: (onProceed: () => void) => void;
    isGateOpen: boolean;
    connectGitHub: () => void;
    proceedAnyway: () => void;
    closeGate: () => void;
  }
  export function useConnectGitHubGate(): ConnectGitHubGate;
  ```

- [ ] **Step 1: Write the failing test**

Create `web/src/hooks/useConnectGitHubGate.test.ts`:

```ts
import { act, renderHook } from "@testing-library/react";

import { useConnectGitHubGate } from "@/hooks/useConnectGitHubGate";

const mockRouterPush = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockRouterPush }),
}));

type StatusData = {
  connected: boolean;
  account_login: string | null;
  target_repo: string | null;
  publish_state: null;
};

let mockStatusData: StatusData | undefined;
jest.mock("@/lib/trustPacket/githubConnect", () => ({
  useGitHubConnectStatus: () => ({ data: mockStatusData }),
}));

function connected(): StatusData {
  return {
    connected: true,
    account_login: "acme",
    target_repo: "acme/Skills",
    publish_state: null,
  };
}

function disconnected(): StatusData {
  return {
    connected: false,
    account_login: null,
    target_repo: null,
    publish_state: null,
  };
}

beforeEach(() => {
  mockRouterPush.mockClear();
  mockStatusData = undefined;
});

describe("useConnectGitHubGate", () => {
  it("is not known-disconnected when GitHub is connected", () => {
    mockStatusData = connected();
    const { result } = renderHook(() => useConnectGitHubGate());
    expect(result.current.isKnownDisconnected).toBe(false);
  });

  it("is known-disconnected when the status says connected: false", () => {
    mockStatusData = disconnected();
    const { result } = renderHook(() => useConnectGitHubGate());
    expect(result.current.isKnownDisconnected).toBe(true);
  });

  it("fails open while status is still loading (undefined)", () => {
    mockStatusData = undefined;
    const { result } = renderHook(() => useConnectGitHubGate());
    expect(result.current.isKnownDisconnected).toBe(false);
  });

  it("requestGate opens the modal and proceedAnyway runs the stashed action", () => {
    mockStatusData = disconnected();
    const proceed = jest.fn();
    const { result } = renderHook(() => useConnectGitHubGate());

    act(() => result.current.requestGate(proceed));
    expect(result.current.isGateOpen).toBe(true);

    act(() => result.current.proceedAnyway());
    expect(proceed).toHaveBeenCalledTimes(1);
    expect(result.current.isGateOpen).toBe(false);
  });

  it("connectGitHub routes to the connect panel and drops the stashed action", () => {
    mockStatusData = disconnected();
    const proceed = jest.fn();
    const { result } = renderHook(() => useConnectGitHubGate());

    act(() => result.current.requestGate(proceed));
    act(() => result.current.connectGitHub());

    expect(mockRouterPush).toHaveBeenCalledWith("/admin/skills/github");
    expect(proceed).not.toHaveBeenCalled();
    expect(result.current.isGateOpen).toBe(false);
  });

  it("closeGate dismisses without running the stashed action", () => {
    mockStatusData = disconnected();
    const proceed = jest.fn();
    const { result } = renderHook(() => useConnectGitHubGate());

    act(() => result.current.requestGate(proceed));
    act(() => result.current.closeGate());

    expect(proceed).not.toHaveBeenCalled();
    expect(result.current.isGateOpen).toBe(false);
  });
});
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd web && npx jest src/hooks/useConnectGitHubGate.test.ts`
Expected: FAIL — `Cannot find module '@/hooks/useConnectGitHubGate'`.

- [ ] **Step 3: Write the hook**

Create `web/src/hooks/useConnectGitHubGate.ts`:

```ts
"use client";

import { useCallback, useState } from "react";
import { useRouter } from "next/navigation";

import { useGitHubConnectStatus } from "@/lib/trustPacket/githubConnect";

// The admin panel that owns the GitHub App install / connect UX. The gate only
// routes here; the panel handles install, callback outcomes, and admin-gating.
export const GITHUB_CONNECT_PATH = "/admin/skills/github";

export interface ConnectGitHubGate {
  // True only when the status endpoint has told us GitHub is NOT connected.
  // While status is loading or errored this is false (fail-open) so a slow
  // status fetch never blocks a connected reviewer's generation.
  isKnownDisconnected: boolean;
  // Stash `onProceed` and open the modal. Callers invoke this only after they
  // have checked `isKnownDisconnected`.
  requestGate: (onProceed: () => void) => void;
  isGateOpen: boolean;
  // Route to the connect panel and close the modal (drops the stashed action).
  connectGitHub: () => void;
  // Close the modal and run the stashed action.
  proceedAnyway: () => void;
  // Close the modal without proceeding (X / backdrop / dismiss).
  closeGate: () => void;
}

export function useConnectGitHubGate(): ConnectGitHubGate {
  const router = useRouter();
  const { data } = useGitHubConnectStatus();
  const isKnownDisconnected = data?.connected === false;

  const [isGateOpen, setIsGateOpen] = useState(false);
  const [pendingAction, setPendingAction] = useState<(() => void) | null>(null);

  const requestGate = useCallback((onProceed: () => void) => {
    // Wrap in a thunk so React's setState never treats the action as an updater.
    setPendingAction(() => onProceed);
    setIsGateOpen(true);
  }, []);

  const closeGate = useCallback(() => {
    setIsGateOpen(false);
    setPendingAction(null);
  }, []);

  const proceedAnyway = useCallback(() => {
    setIsGateOpen(false);
    setPendingAction(null);
    pendingAction?.();
  }, [pendingAction]);

  const connectGitHub = useCallback(() => {
    setIsGateOpen(false);
    setPendingAction(null);
    router.push(GITHUB_CONNECT_PATH);
  }, [router]);

  return {
    isKnownDisconnected,
    requestGate,
    isGateOpen,
    connectGitHub,
    proceedAnyway,
    closeGate,
  };
}
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `cd web && npx jest src/hooks/useConnectGitHubGate.test.ts`
Expected: PASS — 6 passing.

- [ ] **Step 5: Format, type-check, commit**

```bash
cd web && npx oxfmt src/hooks/useConnectGitHubGate.ts src/hooks/useConnectGitHubGate.test.ts && npm run types:check
cd /Users/nirmit/Codebases/skiLLLayer_onyx
git add web/src/hooks/useConnectGitHubGate.ts web/src/hooks/useConnectGitHubGate.test.ts
git commit -m "feat(web): useConnectGitHubGate hook — soft gate + connect routing"
```

---

### Task 2: Wire the gate into `SkilllayerSkillsPage`

**Files:**

- Modify: `web/src/sections/skilllayer/SkilllayerSkillsPage.tsx`
- Test: `web/src/sections/skilllayer/SkilllayerSkillsPage.test.tsx`

**Interfaces:**

- Consumes: `useConnectGitHubGate()` and its `ConnectGitHubGate` shape from Task 1 (`isKnownDisconnected`, `requestGate`, `isGateOpen`, `connectGitHub`, `proceedAnyway`, `closeGate`).
- Produces: no new exported symbols. Behavior change only: both funnels gain a `bypassGate = false` second parameter; a `ConfirmationModalLayout` renders when `isGateOpen`.

- [ ] **Step 1: Write the failing page tests**

In `web/src/sections/skilllayer/SkilllayerSkillsPage.test.tsx`:

(a) Add these two module-level mocks alongside the existing `jest.mock(...)` calls (e.g. directly after the `@/providers/UserProvider` mock at line ~132):

```ts
const mockRouterPush = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockRouterPush }),
}));

let mockGitHubConnected = true;
jest.mock("@/lib/trustPacket/githubConnect", () => ({
  useGitHubConnectStatus: () => ({
    data: {
      connected: mockGitHubConnected,
      account_login: mockGitHubConnected ? "acme" : null,
      target_repo: mockGitHubConnected ? "acme/Skills" : null,
      publish_state: null,
    },
  }),
}));
```

(b) Inside the existing `beforeEach` (starts line ~197), add these two resets at the end of the block (after the `mockUseBusinessTypes.mockReturnValue({...})` call):

```ts
mockGitHubConnected = true;
mockRouterPush.mockClear();
```

(c) Add this `describe` block after the existing `"triggers catalog-fill detection..."` test:

```ts
  describe("GitHub connect gate", () => {
    it("prompts to connect GitHub before a disconnected reviewer runs a sweep", async () => {
      const user = userEvent.setup();
      mockGitHubConnected = false;

      render(<SkilllayerSkillsPage />);
      await selectVerticalAndSuggest(user);

      expect(
        screen.getByText("Connect GitHub to publish your skills"),
      ).toBeInTheDocument();
      expect(mockRunTrustPacketDetection).not.toHaveBeenCalled();
    });

    it("runs the sweep anyway when the reviewer chooses Generate anyway", async () => {
      const user = userEvent.setup();
      mockGitHubConnected = false;

      render(<SkilllayerSkillsPage />);
      await selectVerticalAndSuggest(user);
      await user.click(
        screen.getByRole("button", { name: "Generate anyway" }),
      );

      await waitFor(() => {
        expect(mockRunTrustPacketDetection).toHaveBeenCalledWith("full", {
          businessTypes: ["ecommerce"],
        });
      });
    });

    it("routes to the connect panel and starts no sweep on Connect GitHub", async () => {
      const user = userEvent.setup();
      mockGitHubConnected = false;

      render(<SkilllayerSkillsPage />);
      await selectVerticalAndSuggest(user);
      await user.click(
        screen.getByRole("button", { name: "Connect GitHub" }),
      );

      expect(mockRouterPush).toHaveBeenCalledWith("/admin/skills/github");
      expect(mockRunTrustPacketDetection).not.toHaveBeenCalled();
    });
  });
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd web && npx jest src/sections/skilllayer/SkilllayerSkillsPage.test.tsx -t "GitHub connect gate"`
Expected: FAIL — no "Connect GitHub to publish your skills" text / no "Generate anyway" button (gate not wired yet). The disconnected sweep currently calls `runTrustPacketDetection`, so the first and third tests fail their `not.toHaveBeenCalled()` assertions.

- [ ] **Step 3: Add the icon + hook imports**

In `web/src/sections/skilllayer/SkilllayerSkillsPage.tsx`:

Change the icon import (line 6) to add `SvgGithub`:

```ts
import { SvgGithub, SvgLoader, SvgSparkle, SvgTrash } from "@opal/icons";
```

Add the hook import next to the other `@/` imports (e.g. after line 8's `useToast` import):

```ts
import { useConnectGitHubGate } from "@/hooks/useConnectGitHubGate";
```

- [ ] **Step 4: Call the hook**

In the component body, next to `const { isAdmin } = useUser();` (line ~70), add:

```ts
const gitHubGate = useConnectGitHubGate();
```

- [ ] **Step 5: Gate the two funnels**

At the very top of `handleSuggestSkills` (currently line 185), add a `bypassGate` parameter and the guard. The function becomes:

```ts
  async function handleSuggestSkills(
    businessTypes: BusinessType[],
    bypassGate = false,
  ): Promise<void> {
    // Catalog-fill requires a vertical; an empty selection must never fall
    // through to the legacy open-ended sweep from this trigger.
    if (businessTypes.length === 0) {
      return;
    }
    if (!bypassGate && gitHubGate.isKnownDisconnected) {
      gitHubGate.requestGate(() => void handleSuggestSkills(businessTypes, true));
      return;
    }
    setIsSuggesting(true);
    // ...rest of the existing body is UNCHANGED...
```

At the very top of `handleGenerateCandidate` (currently line 247), do the same:

```ts
  async function handleGenerateCandidate(
    candidateId: string,
    bypassGate = false,
  ): Promise<void> {
    if (!bypassGate && gitHubGate.isKnownDisconnected) {
      gitHubGate.requestGate(
        () => void handleGenerateCandidate(candidateId, true),
      );
      return;
    }
    setGeneratingCandidateId(candidateId);
    // ...rest of the existing body is UNCHANGED...
```

Leave all existing call sites as-is — `handleSaveBusinessTypes`'s call to `handleSuggestSkills(next)` and the floor's `onGenerate`/`onReground` → `handleGenerateCandidate(candidateId)` both omit the second arg, so they gate normally.

- [ ] **Step 6: Render the gate modal**

Immediately after the existing `{pendingDeleteSkill && ( ... )}` modal block (closes at line ~384, inside `<SettingsLayouts.Root>`), add:

```tsx
{
  gitHubGate.isGateOpen && (
    <ConfirmationModalLayout
      icon={SvgGithub}
      title="Connect GitHub to publish your skills"
      description="Skills you generate open a pull request into your connected GitHub repository."
      onClose={gitHubGate.closeGate}
      hideCancel
      submit={
        <>
          <Button prominence="secondary" onClick={gitHubGate.proceedAnyway}>
            Generate anyway
          </Button>
          <Button onClick={gitHubGate.connectGitHub}>Connect GitHub</Button>
        </>
      }
    >
      Connect GitHub so the skill can be published once it&apos;s ready. You can
      generate now without connecting, but the skill won&apos;t be publishable
      until GitHub is connected.
    </ConfirmationModalLayout>
  );
}
```

`ConfirmationModalLayout` renders `submit` as the footer content and, with `hideCancel`, omits its built-in "Cancel" button — so the two custom buttons are the only footer actions. `onClose` (the header X / backdrop) dismisses via `closeGate` without proceeding.

- [ ] **Step 7: Run the page tests to verify they pass**

Run: `cd web && npx jest src/sections/skilllayer/SkilllayerSkillsPage.test.tsx`
Expected: PASS — the new "GitHub connect gate" trio passes and every pre-existing test still passes (default `mockGitHubConnected = true` keeps the connected path unchanged).

- [ ] **Step 8: Format, type-check, commit**

```bash
cd web && npx oxfmt src/sections/skilllayer/SkilllayerSkillsPage.tsx src/sections/skilllayer/SkilllayerSkillsPage.test.tsx && npm run types:check
cd /Users/nirmit/Codebases/skiLLLayer_onyx
git add web/src/sections/skilllayer/SkilllayerSkillsPage.tsx web/src/sections/skilllayer/SkilllayerSkillsPage.test.tsx
git commit -m "feat(web): gate Suggest Skills + Generate on GitHub connect (soft prompt)"
```

---

### Task 3: Full verification + guard checks

**Files:** none (verification only).

- [ ] **Step 1: Run the full lint + format + type gates**

```bash
cd web && npm run lint && npm run format:check && npm run types:check
```

Expected: all pass. If `format:check` reports drift, run `npx oxfmt src` on the touched files, re-stage, and amend the relevant commit.

- [ ] **Step 2: Run the brand leakage guard (required for /app/skills)**

Run: `cd web && npm run brand:leakage:check`
Expected: PASS (no Onyx-brand leakage introduced; the modal copy uses only "GitHub" / "skills").

- [ ] **Step 3: Run both new test files together**

Run: `cd web && npx jest src/hooks/useConnectGitHubGate.test.ts src/sections/skilllayer/SkilllayerSkillsPage.test.tsx`
Expected: PASS — hook (6) + page (existing + 3 new) all green.

- [ ] **Step 4: Commit any residual formatting churn**

```bash
cd /Users/nirmit/Codebases/skiLLLayer_onyx
git status --short
# If oxfmt reformatted anything not yet committed:
git add -A && git commit -m "chore(web): oxfmt churn — GitHub connect gate"
```

---

## Self-Review

**1. Spec coverage:**

- Soft gate, generation never rejected → Task 2 guards return early only to open the modal; `proceedAnyway`/`bypassGate` always allow generation. ✓
- Modal intercepts both triggers → Task 2 Step 5 gates `handleSuggestSkills` and `handleGenerateCandidate`. ✓
- Connect routes to `/admin/skills/github` → Task 1 `connectGitHub`, asserted in both hook and page tests. ✓
- "Generate anyway" escape hatch → Task 2 modal secondary button → `proceedAnyway`. ✓
- Connected fires immediately → default `mockGitHubConnected = true` keeps existing suggest test green; `isKnownDisconnected === false` skips the guard. ✓
- Loading = fail-open → Task 1 test "fails open while status is still loading". ✓
- Reuse `useGitHubConnectStatus` / `ConfirmationModalLayout` / connect panel, no backend → no backend files touched anywhere in the plan. ✓
- Guards: oxfmt + brand leakage → Task 3. ✓
- **Known coverage gap (documented, not a defect):** the single-candidate **Generate** trigger is invoked through `SkilllayerFloor`, which the page test stubs out, so its gate is not exercised via page UI. It uses the _identical_ `bypassGate` guard as the suggest funnel (Task 2 Step 5), and the shared gate mechanism (`requestGate` → `proceedAnyway`/`connectGitHub`/`closeGate`) is fully unit-tested in Task 1. No production code path is left unverified.

**2. Placeholder scan:** No TBD/TODO/"add error handling"/"similar to Task N". Every code step carries complete code. ✓

**3. Type consistency:** `isKnownDisconnected`, `requestGate`, `isGateOpen`, `connectGitHub`, `proceedAnyway`, `closeGate`, and `GITHUB_CONNECT_PATH = "/admin/skills/github"` are named identically in Task 1's definition, Task 1's tests, and Task 2's consumption. `handleSuggestSkills(bt, bypassGate)` / `handleGenerateCandidate(id, bypassGate)` signatures match between Step 5 and the stashed-thunk call sites. ✓
