import { render, screen, waitFor } from "@tests/setup/test-utils";
import userEvent from "@testing-library/user-event";

import { FetchError } from "@/lib/fetcher";
import { ReadinessStatus } from "@/lib/trustPacket/types";
import type {
  TrustPacketSkillIndexItem,
  TrustPacketSkillIndexResponse,
} from "@/lib/trustPacket/types";
import type {
  SuggestionFloorWire,
  SuggestionRowWire,
} from "@/lib/trustPacket/suggestionFloor.interfaces";
import SkilllayerFloor from "@/sections/skilllayer/SkilllayerFloor";

type UseSuggestionFloor =
  typeof import("@/lib/trustPacket/suggestionFloor.svc").useSuggestionFloor;
type HideSuggestion =
  typeof import("@/lib/trustPacket/suggestionFloor.svc").hideSuggestion;
type UnhideSuggestion =
  typeof import("@/lib/trustPacket/suggestionFloor.svc").unhideSuggestion;
type UseTrustPacketSkills =
  typeof import("@/lib/trustPacket/svc").useTrustPacketSkills;

const mockUseSuggestionFloor = jest.fn<
  ReturnType<UseSuggestionFloor>,
  Parameters<UseSuggestionFloor>
>();
const mockHideSuggestion = jest.fn<
  ReturnType<HideSuggestion>,
  Parameters<HideSuggestion>
>();
const mockUnhideSuggestion = jest.fn<
  ReturnType<UnhideSuggestion>,
  Parameters<UnhideSuggestion>
>();
const mockUseTrustPacketSkills = jest.fn<
  ReturnType<UseTrustPacketSkills>,
  Parameters<UseTrustPacketSkills>
>();
const mockFloorMutate: jest.Mock = jest.fn();

const mockRouterPush = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockRouterPush }),
}));

jest.mock("@/lib/trustPacket/suggestionFloor.svc", () => ({
  useSuggestionFloor: (...args: Parameters<UseSuggestionFloor>) =>
    mockUseSuggestionFloor(...args),
  hideSuggestion: (...args: Parameters<HideSuggestion>) =>
    mockHideSuggestion(...args),
  unhideSuggestion: (...args: Parameters<UnhideSuggestion>) =>
    mockUnhideSuggestion(...args),
}));

jest.mock("@/lib/trustPacket/svc", () => ({
  useTrustPacketSkills: (...args: Parameters<UseTrustPacketSkills>) =>
    mockUseTrustPacketSkills(...args),
}));

// CandidateTrustScaffolding reads localStorage on mount; default to "not
// dismissed" so first-run framing renders unless a test overrides it.
jest.mock("@/lib/trustPacket/candidateStatus", () => ({
  ...jest.requireActual("@/lib/trustPacket/candidateStatus"),
  isCandidateScaffoldingDismissed: () => false,
}));

function wireRow(over: Partial<SuggestionRowWire>): SuggestionRowWire {
  return {
    slug: "refund_eligibility",
    title: "Refund eligibility",
    kind: "decision",
    summary: "Decide refund eligibility.",
    state: "grounded",
    is_generatable: true,
    candidate_id: "cand-1",
    confidence: 0.8,
    evidence_count: 3,
    ...over,
  };
}

function floorWire(
  over: Partial<SuggestionFloorWire> = {}
): SuggestionFloorWire {
  return {
    rows: [
      wireRow({
        slug: "refund_eligibility",
        kind: "decision",
        state: "grounded",
      }),
      wireRow({
        slug: "execute_refund",
        kind: "action",
        state: "display_only",
        is_generatable: false,
        candidate_id: null,
      }),
    ],
    catalog_version: "2026-06-20-v1",
    hidden_slugs: [],
    ...over,
  };
}

function skillsResponse(
  skills: TrustPacketSkillIndexItem[] = []
): TrustPacketSkillIndexResponse {
  return { skills };
}

function mockFloor(
  data: SuggestionFloorWire | undefined,
  error: unknown = undefined
) {
  mockUseSuggestionFloor.mockReturnValue({
    data,
    error,
    mutate: mockFloorMutate,
    isLoading: data === undefined && error === undefined,
    isValidating: false,
  } as ReturnType<UseSuggestionFloor>);
}

function renderFloor() {
  const onGenerate = jest.fn();
  const onReground = jest.fn();
  render(
    <SkilllayerFloor
      businessTypes={["ecommerce"]}
      settling={false}
      generatingId={null}
      onGenerate={onGenerate}
      onReground={onReground}
    />
  );
  return { onGenerate, onReground };
}

beforeEach(() => {
  jest.clearAllMocks();
  mockUseTrustPacketSkills.mockReturnValue({
    data: skillsResponse(),
    error: undefined,
    mutate: jest.fn(),
    isLoading: false,
    isValidating: false,
  } as ReturnType<UseTrustPacketSkills>);
  mockHideSuggestion.mockResolvedValue({
    hidden_slugs: ["refund_eligibility"],
  });
  mockUnhideSuggestion.mockResolvedValue({ hidden_slugs: [] });
});

it("renders decision and action groups from the floor payload", () => {
  mockFloor(floorWire());
  renderFloor();
  expect(screen.getByText("Decision skills")).toBeInTheDocument();
  expect(screen.getByText("Action skills")).toBeInTheDocument();
  expect(screen.getByText("spec only")).toBeInTheDocument();
});

it("shows a single grounding banner with progress while a row is grounding", () => {
  mockFloor(
    floorWire({
      rows: [
        wireRow({ slug: "a", state: "grounded" }),
        wireRow({ slug: "b", state: "grounding" }),
      ],
    })
  );
  renderFloor();
  expect(screen.getByRole("status")).toHaveTextContent("1 of 2 grounded");
});

it("keeps the persistent 'nothing is missing' subtitle when rows exist", () => {
  mockFloor(floorWire());
  renderFloor();
  expect(screen.getByText(/nothing is missing/i)).toBeInTheDocument();
});

it("renders first-run trust scaffolding", () => {
  mockFloor(floorWire());
  renderFloor();
  expect(
    screen.getByRole("note", { name: /how to read this candidate/i })
  ).toBeInTheDocument();
});

it("hides a row, shows an undo affordance, and unhides on undo", async () => {
  mockFloor(floorWire());
  renderFloor();
  await userEvent.click(
    screen.getByRole("button", {
      name: "Hide refund_eligibility from this catalog",
    })
  );
  await waitFor(() =>
    expect(mockHideSuggestion).toHaveBeenCalledWith("refund_eligibility")
  );
  const undo = await screen.findByRole("button", { name: /undo/i });
  await userEvent.click(undo);
  await waitFor(() =>
    expect(mockUnhideSuggestion).toHaveBeenCalledWith("refund_eligibility")
  );
});

it("never shows a blank floor when everything is hidden", () => {
  mockFloor(
    floorWire({
      rows: [],
      hidden_slugs: ["refund_eligibility", "execute_refund"],
    })
  );
  renderFloor();
  expect(
    screen.getByRole("button", { name: /hidden \(2\)/i })
  ).toBeInTheDocument();
  expect(
    screen.getByText(/all catalog skills are hidden/i)
  ).toBeInTheDocument();
});

it("surfaces a compose error with retry that revalidates", async () => {
  mockFloor(undefined, new Error("boom"));
  renderFloor();
  await userEvent.click(screen.getByRole("button", { name: /retry/i }));
  expect(mockFloorMutate).toHaveBeenCalled();
});

it("renders an auth compose error in the alert tier, not a soft warning (bug_011)", () => {
  mockFloor(undefined, new FetchError("forbidden", 403, null));
  renderFloor();
  // tier="error" -> CandidateBanner uses role="alert" (not role="status").
  expect(screen.getByRole("alert")).toBeInTheDocument();
});

it("keeps the undo affordance when the post-hide revalidation fails (merged_bug_010)", async () => {
  mockFloorMutate.mockRejectedValueOnce(new Error("revalidate blip"));
  mockFloor(floorWire());
  renderFloor();
  await userEvent.click(
    screen.getByRole("button", {
      name: "Hide refund_eligibility from this catalog",
    })
  );
  // Hide POST succeeded; a failed mutate() must not erase the undo affordance.
  expect(
    await screen.findByRole("button", { name: /undo/i })
  ).toBeInTheDocument();
});

it("reconciles already_generated rows to the skills index readiness", () => {
  mockUseTrustPacketSkills.mockReturnValue({
    data: skillsResponse([
      {
        skill_slug: "order_status_lookup",
        source_bundle_hash: null,
        run_id: null,
        readiness: ReadinessStatus.READY,
        pr_url: "https://github.com/acme/skills/pull/7",
        publish_state: "pr_merged",
        last_refreshed_at: "2026-06-22T00:00:00Z",
        stale_after: "2026-06-23T00:00:00Z",
        blocker_count: 0,
        ui_copy: "",
      },
    ]),
    error: undefined,
    mutate: jest.fn(),
    isLoading: false,
    isValidating: false,
  } as ReturnType<UseTrustPacketSkills>);
  mockFloor(
    floorWire({
      rows: [
        wireRow({
          slug: "order_status_lookup",
          state: "already_generated",
          is_generatable: false,
          candidate_id: null,
        }),
      ],
    })
  );
  renderFloor();
  expect(
    screen.getByRole("link", {
      name: "View skill order_status_lookup on GitHub",
    })
  ).toHaveAttribute("href", "https://github.com/acme/skills/pull/7");
});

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
