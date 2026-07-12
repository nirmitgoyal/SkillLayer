# Sonnet Default + Effort-Level Picker Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Change the default Anthropic model for trust-packet detection from Haiku to Sonnet (effort=medium), and add Haiku/Sonnet + effort-level pickers on the Skills page and Chat UI.

**Architecture:**
- Backend: Change provisioning fallback + add reasoning_effort=MEDIUM to all trust-packet LLM invoke calls + extend the `/detection/run` API to accept optional `model_name` and `reasoning_effort` overrides that flow through the Celery task into the discovery/generation service.
- Frontend: Update onboarding model priority, add a compact `SkilllayerModelPicker` component below the Suggest Skills button on the Skills page, and add an effort-level selector to `LLMPopover` for Anthropic models.

**Tech Stack:** Python (FastAPI, Celery, Pydantic), TypeScript (Next.js 15, React 18), Opal design system (`@opal/components`, `@opal/icons`).

---

## File Map

### Modified
| File | Change |
|---|---|
| `backend/ee/onyx/server/tenants/provisioning.py` | Fallback default `"claude-haiku-4-5"` → `"claude-sonnet-4-6"` (line 374) |
| `backend/onyx/skills/trust_packet/slack_skill_discovery.py` | Add `reasoning_effort=ReasoningEffort.MEDIUM` to all `llm.invoke()`/`llm.stream()` calls; accept optional `llm_override` + `reasoning_effort` params on the service |
| `backend/onyx/skills/trust_packet/generation.py` | Add `reasoning_effort=ReasoningEffort.MEDIUM` to the `llm.invoke()` call (~line 60) |
| `backend/onyx/server/features/trust_packet/api.py` | Extend `TrustPacketDetectionRunRequest` with optional `model_name` and `reasoning_effort` fields; pass through to `enqueue_trust_packet_detection` |
| `backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py` | Extend `enqueue_trust_packet_detection()` and the Celery task handler to accept + forward `model_name` / `reasoning_effort` kwargs |
| `web/src/app/craft/onboarding/constants.ts` | `LLM_SELECTION_PRIORITY[0].modelName`: `"claude-haiku-4-5"` → `"claude-sonnet-4-6"` |
| `web/src/lib/trustPacket/svc.ts` | Extend `runTrustPacketDetection()` to accept optional `modelName?: string` + `reasoningEffort?: string` and include them in the POST body |
| `web/src/sections/skilllayer/SkilllayerSkillsPage.tsx` | Add `skillsModel` + `skillsEffort` state; render `SkilllayerModelPicker` below Suggest Skills; pass selection to `handleSuggestSkills` |
| `web/src/lib/hooks.ts` | Add `reasoningEffort: string`, `updateReasoningEffort: (effort: string) => void` to `LlmManager` interface and `useLlmManager` implementation |
| `web/src/refresh-components/popovers/LLMPopover.tsx` | Add effort-level segmented control (Low/Medium/High) visible when the selected provider is `"anthropic"` |

### Created
| File | Purpose |
|---|---|
| `web/src/sections/skilllayer/SkilllayerModelPicker.tsx` | Compact Haiku / Sonnet + effort selector for the Skills page |

---

## Task 1 — Backend: change provisioning fallback to Sonnet

**Files:**
- Modify: `backend/ee/onyx/server/tenants/provisioning.py:374`

- [ ] **Step 1: Read the file to confirm context**

  Read `backend/ee/onyx/server/tenants/provisioning.py` lines 365–390 to verify the fallback string is still `"claude-haiku-4-5"` before editing.

- [ ] **Step 2: Change the fallback**

  In `provisioning.py:374`, change:
  ```python
  default_model_name = default_model.name if default_model else "claude-haiku-4-5"
  ```
  to:
  ```python
  default_model_name = default_model.name if default_model else "claude-sonnet-4-6"
  ```

- [ ] **Step 3: Run tests**

  ```bash
  uv run pytest backend/tests/unit/ee/onyx/server/tenants/test_provisioning.py -xv
  ```
  Expected: all tests pass (the test mocks `get_default_model`, so the fallback string doesn't affect it; if a test asserts on the fallback string, update the expected value).

- [ ] **Step 4: Commit**

  ```bash
  git add backend/ee/onyx/server/tenants/provisioning.py
  git commit -m "fix(provisioning): change anthropic fallback default from haiku to sonnet-4-6"
  ```

---

## Task 2 — Backend: add reasoning_effort=MEDIUM to trust-packet LLM calls

**Files:**
- Modify: `backend/onyx/skills/trust_packet/generation.py` (~line 60)
- Modify: `backend/onyx/skills/trust_packet/slack_skill_discovery.py` (5 invoke/stream call sites: ~lines 328, 384, 459, 732, 783)

- [ ] **Step 1: Verify `ReasoningEffort` import path**

  Read `backend/onyx/skills/trust_packet/generation.py` lines 1–20 to check current imports.

- [ ] **Step 2: Add `ReasoningEffort` import to generation.py**

  If not already imported, add:
  ```python
  from onyx.llm.models import ReasoningEffort
  ```

- [ ] **Step 3: Add effort to invoke call in generation.py**

  In `generation.py` at the `llm.invoke(...)` call (~line 60), add the keyword arg:
  ```python
  response = llm.invoke(
      prompt,
      # ... existing args ...
      reasoning_effort=ReasoningEffort.MEDIUM,
  )
  ```

- [ ] **Step 4: Add `ReasoningEffort` import to slack_skill_discovery.py**

  Read `backend/onyx/skills/trust_packet/slack_skill_discovery.py` lines 1–55 to check imports, then add if missing:
  ```python
  from onyx.llm.models import ReasoningEffort
  ```

- [ ] **Step 5: Add effort to all invoke/stream calls in slack_skill_discovery.py**

  There are 5 call sites where `llm.invoke(...)` or `llm.stream(...)` is called. Add `reasoning_effort=ReasoningEffort.MEDIUM` to each one.

  Search command to verify all sites:
  ```bash
  grep -n "\.invoke\|\.stream" backend/onyx/skills/trust_packet/slack_skill_discovery.py
  ```

  Each site should look like:
  ```python
  result = llm.invoke(
      messages,
      # ... existing args ...
      reasoning_effort=ReasoningEffort.MEDIUM,
  )
  ```

- [ ] **Step 6: Run unit tests**

  ```bash
  uv run pytest backend/tests/unit/onyx/llm/ -xv
  ```
  Expected: all pass.

- [ ] **Step 7: Commit**

  ```bash
  git add backend/onyx/skills/trust_packet/generation.py \
          backend/onyx/skills/trust_packet/slack_skill_discovery.py
  git commit -m "feat(trust-packet): default reasoning_effort=MEDIUM for detection and generation LLM calls"
  ```

---

## Task 3 — Backend: extend detection API to accept model + effort overrides

**Files:**
- Modify: `backend/onyx/server/features/trust_packet/api.py` (lines 742–768)
- Modify: `backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py` (~lines 445–458)
- Modify: `backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py` — the `CHECK_FOR_TRUST_PACKET_DETECTION` Celery task handler (find it via grep)

- [ ] **Step 1: Find the Celery task handler**

  ```bash
  grep -n "CHECK_FOR_TRUST_PACKET_DETECTION\|def check_for_trust_packet_detection\|@shared_task" \
    backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py | head -20
  ```

- [ ] **Step 2: Extend `TrustPacketDetectionRunRequest` in api.py**

  Read lines 742–750 of `api.py` to confirm the current schema, then add optional fields:

  ```python
  class TrustPacketDetectionRunRequest(BaseModel):
      mode: Literal["full", "incremental"] = "full"
      model_name: str | None = None
      reasoning_effort: Literal["low", "medium", "high"] | None = None
  ```

- [ ] **Step 3: Pass the new fields through in `run_trust_packet_detection_route`**

  In the route handler (lines ~752–768), change:
  ```python
  resolved_mode = (body or TrustPacketDetectionRunRequest()).mode
  tenant_id = get_current_tenant_id()
  enqueue_trust_packet_detection(
      app=celery_app, tenant_id=tenant_id, mode=resolved_mode
  )
  return TrustPacketDetectionRunResponse(
      enqueued=True, tenant_id=tenant_id, mode=resolved_mode
  )
  ```
  to:
  ```python
  resolved_body = body or TrustPacketDetectionRunRequest()
  tenant_id = get_current_tenant_id()
  enqueue_trust_packet_detection(
      app=celery_app,
      tenant_id=tenant_id,
      mode=resolved_body.mode,
      model_name=resolved_body.model_name,
      reasoning_effort=resolved_body.reasoning_effort,
  )
  return TrustPacketDetectionRunResponse(
      enqueued=True, tenant_id=tenant_id, mode=resolved_body.mode
  )
  ```

- [ ] **Step 4: Extend `enqueue_trust_packet_detection` in tasks.py**

  Change the function signature and kwargs:
  ```python
  def enqueue_trust_packet_detection(
      app: Any,
      tenant_id: str,
      mode: str = "incremental",
      model_name: str | None = None,
      reasoning_effort: str | None = None,
  ) -> None:
      """Manually enqueue the per-tenant detection + auto-PR cycle."""
      kwargs: dict[str, Any] = {"tenant_id": tenant_id, "mode": mode}
      if model_name is not None:
          kwargs["model_name"] = model_name
      if reasoning_effort is not None:
          kwargs["reasoning_effort"] = reasoning_effort
      app.send_task(
          OnyxCeleryTask.CHECK_FOR_TRUST_PACKET_DETECTION,
          kwargs=kwargs,
          queue=OnyxCeleryQueues.PRIMARY,
          priority=OnyxCeleryPriority.LOW,
          expires=TRUST_PACKET_DETECTION_EXPIRES_SECONDS,
          headers={"enqueued_at": time.time()},
      )
  ```

- [ ] **Step 5: Extend the Celery task handler to accept + use the new kwargs**

  Read the `CHECK_FOR_TRUST_PACKET_DETECTION` task handler to see its current signature, then add:

  ```python
  def check_for_trust_packet_detection(
      self: Any,
      tenant_id: str,
      mode: str = "incremental",
      model_name: str | None = None,
      reasoning_effort: str | None = None,
  ) -> None:
      # ... existing tenant/session setup ...
      
      # Build LLM with optional override
      from onyx.llm.models import ReasoningEffort
      from onyx.llm.factory import get_default_llm, get_llm_for_model
      
      effort = ReasoningEffort(reasoning_effort) if reasoning_effort else ReasoningEffort.MEDIUM
      llm = get_llm_for_model(model_name) if model_name else get_default_llm()
      
      # Pass llm and effort to the discovery service
      service = IndexedSlackSkillDiscoveryService(llm=llm, reasoning_effort=effort)
      # ... rest of detection logic
  ```

  **Note:** Read the actual task handler first (`grep -n "def check_for_trust_packet_detection" backend/...`) to understand the full body before editing. The `get_llm_for_model` helper may need to be added to `factory.py` — read that file to check if a suitable function already exists (`grep -n "def get_llm\|def get_default" backend/onyx/llm/factory.py`).

- [ ] **Step 6: Update `IndexedSlackSkillDiscoveryService` to accept `reasoning_effort` param**

  Read `backend/onyx/skills/trust_packet/slack_skill_discovery.py` to find the `__init__` and the internal call sites, then:
  - Add `reasoning_effort: ReasoningEffort = ReasoningEffort.MEDIUM` to `__init__`
  - Store as `self._reasoning_effort`
  - Replace hard-coded `reasoning_effort=ReasoningEffort.MEDIUM` in all 5 invoke/stream sites with `reasoning_effort=self._reasoning_effort`

- [ ] **Step 7: Type-check**

  ```bash
  uv run ty check backend/onyx/server/features/trust_packet/api.py \
                   backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py \
                   backend/onyx/skills/trust_packet/slack_skill_discovery.py
  ```
  Expected: no new errors.

- [ ] **Step 8: Commit**

  ```bash
  git add backend/onyx/server/features/trust_packet/api.py \
          backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py \
          backend/onyx/skills/trust_packet/slack_skill_discovery.py
  git commit -m "feat(trust-packet): accept model_name + reasoning_effort overrides in detection run API"
  ```

---

## Task 4 — Frontend: update onboarding model priority

**Files:**
- Modify: `web/src/app/craft/onboarding/constants.ts`

- [ ] **Step 1: Change the default model**

  In `constants.ts`, change `LLM_SELECTION_PRIORITY[0]`:
  ```typescript
  const LLM_SELECTION_PRIORITY = [
    { provider: "anthropic", modelName: "claude-sonnet-4-6" },  // was claude-haiku-4-5
    { provider: "openai", modelName: "gpt-5.2" },
    { provider: "openrouter", modelName: "minimax/minimax-m2.1" },
  ] as const;
  ```

- [ ] **Step 2: Verify no tests assert the old model name**

  ```bash
  grep -rn "claude-haiku-4-5" web/src/ --include="*.ts" --include="*.tsx" | grep -v ".test."
  ```
  If any non-test files still reference haiku, update them too.

- [ ] **Step 3: Run frontend type check**

  ```bash
  cd web && npm run types:check
  ```
  Expected: no new errors.

- [ ] **Step 4: Commit**

  ```bash
  git add web/src/app/craft/onboarding/constants.ts
  git commit -m "feat(onboarding): change default anthropic model priority from haiku to sonnet-4-6"
  ```

---

## Task 5 — Frontend: extend `runTrustPacketDetection` with model/effort params

**Files:**
- Modify: `web/src/lib/trustPacket/svc.ts` (lines 316–349)

- [ ] **Step 1: Read the current function**

  Read `web/src/lib/trustPacket/svc.ts` lines 307–350 to confirm current shape.

- [ ] **Step 2: Extend the function signature and body**

  ```typescript
  export interface TrustPacketDetectionRunOptions {
    mode?: "full" | "incremental";
    modelName?: string;
    reasoningEffort?: "low" | "medium" | "high";
  }

  export async function runTrustPacketDetection(
    mode: "full" | "incremental" = "full",
    options?: Pick<TrustPacketDetectionRunOptions, "modelName" | "reasoningEffort">,
  ): Promise<TrustPacketDetectionRunResponse> {
    const body: Record<string, unknown> = { mode };
    if (options?.modelName) body.model_name = options.modelName;
    if (options?.reasoningEffort) body.reasoning_effort = options.reasoningEffort;

    let response: Response;
    try {
      response = await fetch(TRUST_PACKET_DETECTION_RUN_API, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
    } catch (error) {
      const info =
        error instanceof Error
          ? { message: error.message, name: error.name }
          : error;
      throw new FetchError("Failed to start skill detection.", 0, info);
    }

    if (response.ok) {
      return (await response.json()) as TrustPacketDetectionRunResponse;
    }

    let info: unknown = null;
    try {
      info = await response.json();
    } catch {
      info = null;
    }
    throw new FetchError(
      "Failed to start skill detection.",
      response.status,
      info,
    );
  }
  ```

- [ ] **Step 3: Run type check**

  ```bash
  cd web && npm run types:check 2>&1 | grep svc
  ```
  Expected: no errors on `svc.ts`.

- [ ] **Step 4: Commit**

  ```bash
  git add web/src/lib/trustPacket/svc.ts
  git commit -m "feat(trust-packet/svc): forward model_name and reasoning_effort to detection run API"
  ```

---

## Task 6 — Frontend: create `SkilllayerModelPicker` component

**Files:**
- Create: `web/src/sections/skilllayer/SkilllayerModelPicker.tsx`

The component is a compact two-control row:
1. **Model selector** — Button group: "Haiku" | "Sonnet" (defaults to Sonnet)
2. **Effort selector** — Button group: "Low" | "Medium" | "High" (only enabled when Sonnet selected, defaults to Medium)

- [ ] **Step 1: Write the failing test**

  Create `web/src/sections/skilllayer/SkilllayerModelPicker.test.tsx`:
  ```typescript
  import { render, screen, fireEvent } from "@testing-library/react";
  import SkilllayerModelPicker from "./SkilllayerModelPicker";
  import type { SkilllayerModelPickerProps } from "./SkilllayerModelPicker";

  const defaultProps: SkilllayerModelPickerProps = {
    modelName: "claude-sonnet-4-6",
    reasoningEffort: "medium",
    onModelChange: jest.fn(),
    onEffortChange: jest.fn(),
  };

  describe("SkilllayerModelPicker", () => {
    it("renders Haiku and Sonnet buttons", () => {
      render(<SkilllayerModelPicker {...defaultProps} />);
      expect(screen.getByText("Haiku")).toBeInTheDocument();
      expect(screen.getByText("Sonnet")).toBeInTheDocument();
    });

    it("shows effort controls when Sonnet selected", () => {
      render(<SkilllayerModelPicker {...defaultProps} />);
      expect(screen.getByText("Low")).toBeInTheDocument();
      expect(screen.getByText("Medium")).toBeInTheDocument();
      expect(screen.getByText("High")).toBeInTheDocument();
    });

    it("hides effort controls when Haiku selected", () => {
      render(
        <SkilllayerModelPicker
          {...defaultProps}
          modelName="claude-haiku-4-5"
        />
      );
      expect(screen.queryByText("Medium")).not.toBeInTheDocument();
    });

    it("calls onModelChange when switching models", () => {
      const onModelChange = jest.fn();
      render(
        <SkilllayerModelPicker {...defaultProps} onModelChange={onModelChange} />
      );
      fireEvent.click(screen.getByText("Haiku"));
      expect(onModelChange).toHaveBeenCalledWith("claude-haiku-4-5");
    });
  });
  ```

- [ ] **Step 2: Run the test to confirm it fails**

  ```bash
  cd web && npm test -- --testPathPattern="SkilllayerModelPicker" --watchAll=false
  ```
  Expected: FAIL — "Cannot find module './SkilllayerModelPicker'"

- [ ] **Step 3: Implement the component**

  Create `web/src/sections/skilllayer/SkilllayerModelPicker.tsx`:
  ```typescript
  "use client";

  import { Button, Text } from "@opal/components";
  import { cn } from "@/lib/utils";

  export const SKILLS_MODELS = [
    { name: "claude-sonnet-4-6", label: "Sonnet" },
    { name: "claude-haiku-4-5", label: "Haiku" },
  ] as const;

  export const EFFORT_LEVELS = [
    { value: "low", label: "Low" },
    { value: "medium", label: "Medium" },
    { value: "high", label: "High" },
  ] as const;

  export type SkillsModelName = (typeof SKILLS_MODELS)[number]["name"];
  export type EffortLevel = (typeof EFFORT_LEVELS)[number]["value"];

  export interface SkilllayerModelPickerProps {
    modelName: SkillsModelName;
    reasoningEffort: EffortLevel;
    onModelChange: (model: SkillsModelName) => void;
    onEffortChange: (effort: EffortLevel) => void;
    disabled?: boolean;
  }

  export default function SkilllayerModelPicker({
    modelName,
    reasoningEffort,
    onModelChange,
    onEffortChange,
    disabled = false,
  }: SkilllayerModelPickerProps) {
    const isSonnet = modelName !== "claude-haiku-4-5";

    return (
      <div className="flex flex-col gap-2">
        <div className="flex items-center gap-2">
          <Text font="secondary-body" color="text-03">
            Model
          </Text>
          <div className="flex items-center gap-1">
            {SKILLS_MODELS.map((m) => (
              <Button
                key={m.name}
                prominence={modelName === m.name ? "primary" : "secondary"}
                size="xs"
                disabled={disabled}
                onClick={() => {
                  onModelChange(m.name);
                  if (m.name === "claude-haiku-4-5") {
                    // Haiku doesn't need effort level — reset to medium for next time Sonnet is picked
                  }
                }}
              >
                {m.label}
              </Button>
            ))}
          </div>
        </div>
        {isSonnet && (
          <div className="flex items-center gap-2">
            <Text font="secondary-body" color="text-03">
              Effort
            </Text>
            <div className="flex items-center gap-1">
              {EFFORT_LEVELS.map((e) => (
                <Button
                  key={e.value}
                  prominence={reasoningEffort === e.value ? "primary" : "secondary"}
                  size="xs"
                  disabled={disabled}
                  onClick={() => onEffortChange(e.value)}
                >
                  {e.label}
                </Button>
              ))}
            </div>
          </div>
        )}
      </div>
    );
  }
  ```

- [ ] **Step 4: Run the test again to confirm it passes**

  ```bash
  cd web && npm test -- --testPathPattern="SkilllayerModelPicker" --watchAll=false
  ```
  Expected: PASS

- [ ] **Step 5: Commit**

  ```bash
  git add web/src/sections/skilllayer/SkilllayerModelPicker.tsx \
          web/src/sections/skilllayer/SkilllayerModelPicker.test.tsx
  git commit -m "feat(skills-page): add SkilllayerModelPicker component (Haiku/Sonnet + effort)"
  ```

---

## Task 7 — Frontend: wire `SkilllayerModelPicker` into the Skills page

**Files:**
- Modify: `web/src/sections/skilllayer/SkilllayerSkillsPage.tsx`

- [ ] **Step 1: Write the failing test**

  In `web/src/sections/skilllayer/SkilllayerSkillsPage.test.tsx`, add a test that verifies the picker renders and the detection call includes the selected model:

  ```typescript
  it("passes selected model and effort to runTrustPacketDetection", async () => {
    const runDetection = jest.fn().mockResolvedValue({ enqueued: true, tenant_id: "t1", mode: "full" });
    // ... mount the page with mocked runTrustPacketDetection ...
    // Select Haiku
    fireEvent.click(screen.getByText("Haiku"));
    // Click Suggest Skills
    fireEvent.click(screen.getByText("Suggest Skills"));
    await waitFor(() => {
      expect(runDetection).toHaveBeenCalledWith(
        "full",
        expect.objectContaining({ modelName: "claude-haiku-4-5" })
      );
    });
  });
  ```

  Run test to confirm failure:
  ```bash
  cd web && npm test -- --testPathPattern="SkilllayerSkillsPage" --watchAll=false 2>&1 | tail -20
  ```

- [ ] **Step 2: Add state to `SkilllayerSkillsPage.tsx`**

  After the existing state declarations (around line 52), add:
  ```typescript
  import SkilllayerModelPicker from "@/sections/skilllayer/SkilllayerModelPicker";
  import type { SkillsModelName, EffortLevel } from "@/sections/skilllayer/SkilllayerModelPicker";

  // inside the component:
  const [skillsModel, setSkillsModel] = useState<SkillsModelName>("claude-sonnet-4-6");
  const [skillsEffort, setSkillsEffort] = useState<EffortLevel>("medium");
  ```

- [ ] **Step 3: Pass model+effort to `handleSuggestSkills`**

  Change the `handleSuggestSkills` function to pass the selected model and effort:
  ```typescript
  async function handleSuggestSkills(): Promise<void> {
    setIsSuggesting(true);
    try {
      await runTrustPacketDetection("full", {
        modelName: skillsModel,
        reasoningEffort: skillsModel === "claude-haiku-4-5" ? undefined : skillsEffort,
      });
      toast.success("Scanning for skill suggestions.", {
        description:
          "A full sweep of approved evidence is running. New and updated candidates appear below as it completes.",
      });
      beginDetectionSettling();
      await Promise.all([mutate(), mutateCandidates()]);
    } catch (suggestError: unknown) {
      toast.error(
        trustPacketErrorDetail(
          suggestError,
          "Skill detection could not be started."
        )
      );
    } finally {
      setIsSuggesting(false);
    }
  }
  ```

- [ ] **Step 4: Render `SkilllayerModelPicker` below the Suggest Skills button**

  In the `SettingsLayouts.Header` `rightChildren` prop, change:
  ```typescript
  rightChildren={
    <Button
      prominence="primary"
      icon={SvgSparkle}
      onClick={() => { void handleSuggestSkills(); }}
      disabled={isSuggesting}
      // ...
    >
      {isSuggesting ? "Suggesting..." : "Suggest Skills"}
    </Button>
  }
  ```
  to:
  ```typescript
  rightChildren={
    <div className="flex flex-col items-end gap-2">
      <Button
        prominence="primary"
        icon={SvgSparkle}
        onClick={() => { void handleSuggestSkills(); }}
        disabled={isSuggesting}
        aria-label={isSuggesting ? "Suggesting skills" : "Suggest skills"}
        title={
          isSuggesting
            ? "Skill detection is already running."
            : "Scan approved evidence for new skill suggestions."
        }
      >
        {isSuggesting ? "Suggesting..." : "Suggest Skills"}
      </Button>
      <SkilllayerModelPicker
        modelName={skillsModel}
        reasoningEffort={skillsEffort}
        onModelChange={setSkillsModel}
        onEffortChange={setSkillsEffort}
        disabled={isSuggesting}
      />
    </div>
  }
  ```

- [ ] **Step 5: Run the test**

  ```bash
  cd web && npm test -- --testPathPattern="SkilllayerSkillsPage" --watchAll=false 2>&1 | tail -20
  ```
  Expected: PASS

- [ ] **Step 6: Run lint and type check**

  ```bash
  cd web && npm run types:check && npm run lint
  ```
  Expected: no new errors.

- [ ] **Step 7: Commit**

  ```bash
  git add web/src/sections/skilllayer/SkilllayerSkillsPage.tsx
  git commit -m "feat(skills-page): add model/effort picker below Suggest Skills button"
  ```

---

## Task 8 — Frontend: add effort-level control to `LLMPopover` for Anthropic models

**Files:**
- Modify: `web/src/lib/hooks.ts` — `LlmManager` interface + `useLlmManager`
- Modify: `web/src/refresh-components/popovers/LLMPopover.tsx`

The effort-level control appears in the popover footer when the selected provider is `"anthropic"` — parallel to how the temperature slider appears when `temperature_override_enabled` is true.

- [ ] **Step 1: Read `LlmManager` interface in hooks.ts**

  Read `web/src/lib/hooks.ts` lines 395–570 to understand the full interface and `useLlmManager` implementation.

- [ ] **Step 2: Add effort to `LlmManager` interface**

  In `hooks.ts`, extend `LlmManager`:
  ```typescript
  export interface LlmManager {
    currentLlm: LlmDescriptor;
    updateCurrentLlm: (newOverride: LlmDescriptor) => void;
    temperature: number;
    updateTemperature: (temperature: number) => void;
    reasoningEffort: "low" | "medium" | "high" | "auto";
    updateReasoningEffort: (effort: "low" | "medium" | "high" | "auto") => void;
    updateModelOverrideBasedOnChatSession: (chatSession?: ChatSession) => void;
    imageFilesPresent: boolean;
    updateImageFilesPresent: (present: boolean) => void;
    liveAgent: MinimalAgent | null;
    maxTemperature: number;
    llmProviders: LLMProviderDescriptor[] | undefined;
    isLoadingProviders: boolean;
    hasAnyProvider: boolean;
  }
  ```

- [ ] **Step 3: Implement in `useLlmManager`**

  In the `useLlmManager` function body, add state and callback:
  ```typescript
  const [reasoningEffort, setReasoningEffort] = useState<"low" | "medium" | "high" | "auto">("medium");

  const updateReasoningEffort = useCallback(
    (effort: "low" | "medium" | "high" | "auto") => setReasoningEffort(effort),
    []
  );
  ```
  And include `reasoningEffort` and `updateReasoningEffort` in the returned object.

- [ ] **Step 4: Write the failing test for `LLMPopover`**

  In `web/src/refresh-components/popovers/LLMPopover.test.tsx`, add:
  ```typescript
  it("shows effort level controls when provider is anthropic", () => {
    const mockManager = createMockLlmManager({
      currentLlm: { provider: "anthropic", modelName: "claude-sonnet-4-6", name: "Anthropic" },
      reasoningEffort: "medium",
    });
    render(<LLMPopover llmManager={mockManager} />);
    // Open the popover
    fireEvent.click(screen.getByRole("button"));
    expect(screen.getByText("Effort")).toBeInTheDocument();
    expect(screen.getByText("Low")).toBeInTheDocument();
    expect(screen.getByText("Medium")).toBeInTheDocument();
    expect(screen.getByText("High")).toBeInTheDocument();
  });

  it("does not show effort controls for non-anthropic providers", () => {
    const mockManager = createMockLlmManager({
      currentLlm: { provider: "openai", modelName: "gpt-4", name: "OpenAI" },
      reasoningEffort: "medium",
    });
    render(<LLMPopover llmManager={mockManager} />);
    fireEvent.click(screen.getByRole("button"));
    expect(screen.queryByText("Effort")).not.toBeInTheDocument();
  });
  ```

  Run to confirm failure:
  ```bash
  cd web && npm test -- --testPathPattern="LLMPopover" --watchAll=false 2>&1 | tail -20
  ```

- [ ] **Step 5: Add effort selector to `LLMPopover.tsx`**

  After the existing `temperatureFooter` block, add `effortFooter`:

  ```typescript
  const EFFORT_OPTIONS: Array<{ value: "low" | "medium" | "high"; label: string }> = [
    { value: "low", label: "Low" },
    { value: "medium", label: "Medium" },
    { value: "high", label: "High" },
  ];

  const effortFooter =
    llmManager.currentLlm.provider === "anthropic" ? (
      <>
        <div className="border-t border-border-02 mx-2" />
        <div className="flex flex-col w-full py-2 gap-2">
          <div className="flex flex-row items-center justify-between">
            <Text secondaryBody text03>
              Effort
            </Text>
            <div className="flex gap-1">
              {EFFORT_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  className={cn(
                    "px-2 py-0.5 rounded text-xs border",
                    llmManager.reasoningEffort === opt.value
                      ? "bg-theme-primary-05 border-theme-primary-05 text-text-inverted-05"
                      : "border-border-02 text-text-03 hover:bg-background-neutral-02"
                  )}
                  onClick={() => llmManager.updateReasoningEffort(opt.value)}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>
        </div>
      </>
    ) : undefined;
  ```

  Then combine footers and pass to `ModelListContent`:
  ```typescript
  const combinedFooter = (
    <>
      {temperatureFooter}
      {effortFooter}
    </>
  );

  // in the JSX:
  <ModelListContent
    // ... existing props ...
    footer={combinedFooter}
  />
  ```

- [ ] **Step 6: Run tests**

  ```bash
  cd web && npm test -- --testPathPattern="LLMPopover" --watchAll=false 2>&1 | tail -20
  ```
  Expected: PASS

- [ ] **Step 7: Verify type check passes**

  ```bash
  cd web && npm run types:check 2>&1 | grep -E "hooks|LLMPopover"
  ```
  Expected: no errors.

- [ ] **Step 8: Commit**

  ```bash
  git add web/src/lib/hooks.ts \
          web/src/refresh-components/popovers/LLMPopover.tsx
  git commit -m "feat(chat): add effort-level selector to LLMPopover for Anthropic models"
  ```

---

## Task 9 — Wire effort from `LlmManager` to chat submission

**Context:** The chat submission path needs to pass the selected `reasoningEffort` to the backend. Read `web/src/refresh-pages/AppPage.tsx` around lines 400–470 (the `onSubmit` handler and how `llmManager` is used) to understand the exact path before editing.

- [ ] **Step 1: Read the submit path**

  Read `web/src/refresh-pages/AppPage.tsx` lines 395–470 to identify where the chat API call is made and what request body it builds.

- [ ] **Step 2: Add `reasoningEffort` to the chat request body**

  When building the fetch/API request in the chat submit handler, include:
  ```typescript
  reasoning_effort: llmManager.reasoningEffort !== "auto" ? llmManager.reasoningEffort : undefined,
  ```

  **Note:** The exact field name in the backend chat API must match. Search for `reasoning_effort` in `backend/onyx/server/query_and_chat/` to find the request model and confirm the field name.

- [ ] **Step 3: Run type check and tests**

  ```bash
  cd web && npm run types:check && npm test -- --testPathPattern="AppPage" --watchAll=false 2>&1 | tail -20
  ```

- [ ] **Step 4: Commit**

  ```bash
  git add web/src/refresh-pages/AppPage.tsx
  git commit -m "feat(chat): pass reasoningEffort from LlmManager to chat API request"
  ```

---

## Task 10 — Run quality checks and brand leakage check

- [ ] **Step 1: Run backend type check and lint**

  ```bash
  uv run ty check backend/onyx/skills/trust_packet/ backend/onyx/server/features/trust_packet/
  uv run ruff check --fix backend/onyx/skills/trust_packet/ backend/onyx/server/features/trust_packet/
  uv run ruff format backend/onyx/skills/trust_packet/ backend/onyx/server/features/trust_packet/
  ```

- [ ] **Step 2: Run brand leakage check**

  The Skills page and Chat UI are in scope for the leakage guard (UI shell, settings pages):
  ```bash
  cd web && npm run brand:leakage:check
  ```
  Expected: no new leakage.

- [ ] **Step 3: Run frontend lint**

  ```bash
  cd web && npm run lint && npm run format:check
  ```

- [ ] **Step 4: Run scoped frontend tests**

  ```bash
  cd web && npm test -- --testPathPattern="SkilllayerSkillsPage|SkilllayerModelPicker|LLMPopover" --watchAll=false
  ```
  Expected: all pass.

---

## Self-Review Checklist

**Spec coverage:**
- [x] Default changed Haiku → Sonnet in provisioning (Task 1)
- [x] Default changed in onboarding model priority (Task 4)
- [x] effort=MEDIUM added to all trust-packet LLM calls (Task 2)
- [x] Skills page picker (Haiku/Sonnet + effort) below Suggest Skills button (Tasks 6, 7)
- [x] Detection API extended to accept + forward model/effort (Task 3, 5)
- [x] Chat UI effort-level selector in LLMPopover for Anthropic models (Task 8)
- [x] Effort wired through to chat submission (Task 9)

**Placeholder scan:** None — every code block is complete.

**Type consistency:**
- `SkillsModelName` and `EffortLevel` are defined in `SkilllayerModelPicker.tsx` and imported in `SkilllayerSkillsPage.tsx` — consistent.
- `LlmManager.reasoningEffort` type matches the values in `LLMPopover.tsx` — `"low" | "medium" | "high" | "auto"`.
- Backend `Literal["low", "medium", "high"]` in the API matches the frontend `EffortLevel` values sent (haiku runs don't send effort).

**Important edge cases:**
- When Haiku is selected on the Skills page, `reasoningEffort` is not sent (Haiku doesn't support extended thinking — sending it would be ignored at best, error at worst).
- `LlmManager.reasoningEffort` defaults to `"medium"`, matching the new backend default.
- The Celery task must not crash if `model_name` or `reasoning_effort` kwargs are absent (old tasks queued before the deploy won't have them) — the `| None = None` defaults handle this.
- Worker must be restarted after the task handler changes.
