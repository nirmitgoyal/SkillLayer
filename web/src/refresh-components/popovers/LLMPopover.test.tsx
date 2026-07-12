import type { ReactNode } from "react";
import { render, screen, fireEvent } from "@testing-library/react";
import { buildLlmOptions, groupLlmOptions } from "./LLMPopover";
import LLMPopover from "./LLMPopover";
import { LLMOption } from "./interfaces";
import { LLMProviderDescriptor } from "@/interfaces/llm";
import { makeProvider } from "@tests/setup/llmProviderTestUtils";
import type { LlmManager } from "@/lib/hooks";

// Mock @opal/components so Popover.Content renders children without a portal.
// Radix portals are not mounted in jsdom unless the popover is open; flattening
// them here keeps tests simple and focused on the effortFooter logic.
jest.mock("@opal/components", () => {
  const actual = jest.requireActual("@opal/components");
  return {
    ...actual,
    Popover: Object.assign(
      ({ children }: { children: ReactNode }) => <div>{children}</div>,
      {
        Trigger: ({ children }: { children: ReactNode }) => (
          <div>{children}</div>
        ),
        Content: ({ children }: { children: ReactNode }) => (
          <div>{children}</div>
        ),
      },
    ),
    OpenButton: ({ children }: { children: ReactNode }) => (
      <button>{children}</button>
    ),
  };
});

// Stub heavy sub-components that are not under test
jest.mock("./ModelListContent", () => ({
  __esModule: true,
  default: ({ footer }: { footer?: ReactNode }) => (
    <div data-testid="model-list-content">{footer}</div>
  ),
}));

function makeMockLlmManager(
  provider = "anthropic",
  reasoningEffort: "low" | "medium" | "high" = "medium",
): LlmManager {
  return {
    currentLlm: {
      provider,
      modelName: "claude-sonnet-4-6",
      name: "Claude Sonnet",
    },
    llmProviders: [],
    isLoadingProviders: false,
    temperature: 0.5,
    maxTemperature: 1,
    reasoningEffort,
    updateCurrentLlm: jest.fn(),
    updateTemperature: jest.fn(),
    updateReasoningEffort: jest.fn(),
  } as unknown as LlmManager;
}

describe("LLMPopover helpers", () => {
  test("deduplicates identical provider+model combinations across provider entries", () => {
    const providers: LLMProviderDescriptor[] = [
      makeProvider({
        name: "OpenAI A",
        provider: "openai",
        model_configurations: [
          {
            name: "shared-model",
            is_visible: true,
            max_input_tokens: null,
            supports_image_input: false,
            supports_reasoning: false,
          },
        ],
      }),
      makeProvider({
        name: "OpenAI B",
        provider: "openai",
        model_configurations: [
          {
            name: "shared-model",
            is_visible: true,
            max_input_tokens: null,
            supports_image_input: false,
            supports_reasoning: false,
          },
        ],
      }),
      makeProvider({
        name: "Anthropic A",
        provider: "anthropic",
        model_configurations: [
          {
            name: "shared-model",
            is_visible: true,
            max_input_tokens: null,
            supports_image_input: false,
            supports_reasoning: false,
          },
        ],
      }),
    ];

    const options = buildLlmOptions(providers);
    const sharedModelOptions = options.filter(
      (o) => o.modelName === "shared-model",
    );

    expect(sharedModelOptions).toHaveLength(2);
    expect(sharedModelOptions.map((o) => o.provider).sort()).toEqual([
      "anthropic",
      "openai",
    ]);
  });

  test("includes currently selected hidden model in options", () => {
    const providers: LLMProviderDescriptor[] = [
      makeProvider({
        name: "OpenAI A",
        provider: "openai",
        model_configurations: [
          {
            name: "hidden-selected-model",
            is_visible: false,
            max_input_tokens: null,
            supports_image_input: false,
            supports_reasoning: false,
          },
        ],
      }),
    ];

    const options = buildLlmOptions(providers, "hidden-selected-model");
    expect(options.map((o) => o.modelName)).toContain("hidden-selected-model");
  });

  test("groups aggregator options by provider/vendor and sorts by display name", () => {
    const options: LLMOption[] = [
      {
        name: "Bedrock Provider",
        provider: "bedrock",
        providerDisplayName: "Amazon Bedrock",
        modelName: "claude-3-5-sonnet",
        displayName: "Claude 3.5 Sonnet",
        vendor: "anthropic",
      },
      {
        name: "OpenAI Provider",
        provider: "openai",
        providerDisplayName: "ChatGPT (OpenAI)",
        modelName: "gpt-4o-mini",
        displayName: "GPT-4o Mini",
        vendor: null,
      },
    ];

    const grouped = groupLlmOptions(options);

    expect(grouped.map((group) => group.key)).toEqual([
      "bedrock/anthropic",
      "openai",
    ]);
    expect(grouped[0]?.displayName).toBe("Amazon Bedrock/Anthropic");
    expect(grouped[1]?.displayName).toBe("ChatGPT (OpenAI)");
    expect(grouped[0]?.options).toHaveLength(1);
    expect(grouped[1]?.options).toHaveLength(1);
  });
});

describe("LLMPopover effort selector", () => {
  test("shows Low/Medium/High buttons when provider is anthropic", () => {
    render(<LLMPopover llmManager={makeMockLlmManager("anthropic")} />);
    expect(screen.getByText("Low")).toBeInTheDocument();
    expect(screen.getByText("Medium")).toBeInTheDocument();
    expect(screen.getByText("High")).toBeInTheDocument();
  });

  test("does not show effort buttons when provider is openai", () => {
    render(<LLMPopover llmManager={makeMockLlmManager("openai")} />);
    expect(screen.queryByText("Low")).not.toBeInTheDocument();
    expect(screen.queryByText("Medium")).not.toBeInTheDocument();
    expect(screen.queryByText("High")).not.toBeInTheDocument();
  });

  test("clicking High calls updateReasoningEffort with 'high'", () => {
    const manager = makeMockLlmManager("anthropic", "medium");
    render(<LLMPopover llmManager={manager} />);
    fireEvent.click(screen.getByText("High"));
    expect(manager.updateReasoningEffort).toHaveBeenCalledWith("high");
  });

  test("active effort button reflects reasoningEffort prop", () => {
    const manager = makeMockLlmManager("anthropic", "low");
    render(<LLMPopover llmManager={manager} />);
    // The active button gets the bg-theme-primary-05 class; inactive ones get border-border-02.
    // We verify the correct button is the one with the active styling.
    const lowButton = screen.getByText("Low").closest("button");
    const highButton = screen.getByText("High").closest("button");
    expect(lowButton?.className).toContain("bg-theme-primary-05");
    expect(highButton?.className).not.toContain("bg-theme-primary-05");
  });
});
