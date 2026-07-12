import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@tests/setup/test-utils";
import userEvent from "@testing-library/user-event";

import type { ToastOptions } from "@/hooks/useToast";
import type {
  TrustPacketSkillIndexItem,
  TrustPacketSkillIndexResponse,
} from "@/lib/trustPacket/types";
import { ReadinessStatus } from "@/lib/trustPacket/types";
import SkilllayerSkillsPage, {
  DETECTION_SETTLE_MS,
  SKILLS_POLL_INTERVAL_MS,
} from "@/sections/skilllayer/SkilllayerSkillsPage";

type SkillsRefreshInterval = (
  latest: TrustPacketSkillIndexResponse | undefined
) => number;

function skillItem(
  overrides: Partial<TrustPacketSkillIndexItem> = {}
): TrustPacketSkillIndexItem {
  return {
    skill_slug: "draft_skill",
    source_bundle_hash:
      "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
    run_id: "44444444-4444-4444-8444-444444444444",
    readiness: ReadinessStatus.DRAFT,
    pr_url: null,
    last_refreshed_at: "2026-06-12T12:00:00Z",
    stale_after: "2026-06-12T12:15:00Z",
    blocker_count: 0,
    ui_copy: "Draft generation is queued",
    ...overrides,
  };
}

function latestSkillsRefreshInterval(): SkillsRefreshInterval {
  const lastCall = mockUseTrustPacketSkills.mock.calls.at(-1);
  return lastCall?.[0] as SkillsRefreshInterval;
}

type DeleteTrustPacketSkill =
  typeof import("@/lib/trustPacket/svc").deleteTrustPacketSkill;
type UseTrustPacketSkills =
  typeof import("@/lib/trustPacket/svc").useTrustPacketSkills;
type RunTrustPacketDetection =
  typeof import("@/lib/trustPacket/svc").runTrustPacketDetection;
type ToastHandler = (
  message: string,
  opts?: Omit<ToastOptions, "message" | "level">
) => string;

const mockDeleteTrustPacketSkill = jest.fn<
  ReturnType<DeleteTrustPacketSkill>,
  Parameters<DeleteTrustPacketSkill>
>();
const mockUseTrustPacketSkills = jest.fn<
  ReturnType<UseTrustPacketSkills>,
  Parameters<UseTrustPacketSkills>
>();
const mockRunTrustPacketDetection = jest.fn<
  ReturnType<RunTrustPacketDetection>,
  Parameters<RunTrustPacketDetection>
>();
const mockMutate: jest.Mock = jest.fn();

type UseTrustPacketCandidates =
  typeof import("@/lib/trustPacket/svc").useTrustPacketCandidates;
type GenerateCandidate =
  typeof import("@/lib/trustPacket/svc").generateCandidate;
type DismissCandidate = typeof import("@/lib/trustPacket/svc").dismissCandidate;

const mockUseTrustPacketCandidates = jest.fn<
  ReturnType<UseTrustPacketCandidates>,
  Parameters<UseTrustPacketCandidates>
>();
const mockGenerateCandidate = jest.fn<
  ReturnType<GenerateCandidate>,
  Parameters<GenerateCandidate>
>();
const mockDismissCandidate = jest.fn<
  ReturnType<DismissCandidate>,
  Parameters<DismissCandidate>
>();
const mockMutateCandidates: jest.Mock = jest.fn();

const mockToastSuccess = jest.fn<
  ReturnType<ToastHandler>,
  Parameters<ToastHandler>
>();
const mockToastError = jest.fn<
  ReturnType<ToastHandler>,
  Parameters<ToastHandler>
>();
const mockToastWarning = jest.fn<
  ReturnType<ToastHandler>,
  Parameters<ToastHandler>
>();

jest.mock("@/lib/trustPacket/svc", () => ({
  deleteTrustPacketSkill: (...args: Parameters<DeleteTrustPacketSkill>) =>
    mockDeleteTrustPacketSkill(...args),
  useTrustPacketSkills: (...args: Parameters<UseTrustPacketSkills>) =>
    mockUseTrustPacketSkills(...args),
  runTrustPacketDetection: (...args: Parameters<RunTrustPacketDetection>) =>
    mockRunTrustPacketDetection(...args),
  useTrustPacketCandidates: (...args: Parameters<UseTrustPacketCandidates>) =>
    mockUseTrustPacketCandidates(...args),
  generateCandidate: (...args: Parameters<GenerateCandidate>) =>
    mockGenerateCandidate(...args),
  dismissCandidate: (...args: Parameters<DismissCandidate>) =>
    mockDismissCandidate(...args),
}));

jest.mock("@/hooks/useToast", () => ({
  toast: {
    success: (...args: Parameters<ToastHandler>) => mockToastSuccess(...args),
    error: (...args: Parameters<ToastHandler>) => mockToastError(...args),
    warning: (...args: Parameters<ToastHandler>) => mockToastWarning(...args),
  },
}));

let mockIsAdmin = true;
jest.mock("@/providers/UserProvider", () => ({
  useUser: () => ({ isAdmin: mockIsAdmin }),
}));

const mockRouterPush = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockRouterPush }),
  // ConfirmationModalLayout's Modal shell calls usePathname via
  // useContainerCenter; every pre-existing modal test (delete confirmation)
  // renders through that chain, so it must stay wired even though this page
  // never reads pathname itself. Mirrors SkilllayerCandidateDetail.test.tsx.
  usePathname: () => "/app/skills",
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

type UseBusinessTypes =
  typeof import("@/lib/trustPacket/suggestionFloor.svc").useBusinessTypes;
type SetBusinessTypes =
  typeof import("@/lib/trustPacket/suggestionFloor.svc").setBusinessTypes;
type UseSuggestionFloorHook =
  typeof import("@/lib/trustPacket/suggestionFloor.svc").useSuggestionFloor;
const mockUseBusinessTypes = jest.fn<
  ReturnType<UseBusinessTypes>,
  Parameters<UseBusinessTypes>
>();
const mockSetBusinessTypes = jest.fn<
  ReturnType<SetBusinessTypes>,
  Parameters<SetBusinessTypes>
>();
const mockUseSuggestionFloor = jest.fn<
  ReturnType<UseSuggestionFloorHook>,
  Parameters<UseSuggestionFloorHook>
>();
jest.mock("@/lib/trustPacket/suggestionFloor.svc", () => ({
  useBusinessTypes: (...args: Parameters<UseBusinessTypes>) =>
    mockUseBusinessTypes(...args),
  setBusinessTypes: (...args: Parameters<SetBusinessTypes>) =>
    mockSetBusinessTypes(...args),
  useSuggestionFloor: (...args: Parameters<UseSuggestionFloorHook>) =>
    mockUseSuggestionFloor(...args),
}));

// The composed floor has its own unit tests; stub it here so the page test
// stays focused on wiring (which business types it mounts the floor with).
jest.mock("@/sections/skilllayer/SkilllayerFloor", () => ({
  __esModule: true,
  default: function MockSkilllayerFloor(props: { businessTypes: string[] }) {
    return (
      <div data-testid="skilllayer-floor">
        {`floor:${props.businessTypes.join(",")}`}
      </div>
    );
  },
}));

// Catalog-fill is gated behind a vertical selection: pick a business type in the
// picker and fire its "Save & suggest skills" trigger, which runs detection with
// the selected vertical(s).
async function selectVerticalAndSuggest(
  user: ReturnType<typeof userEvent.setup>,
  label = "E-commerce / Support"
): Promise<void> {
  await user.click(screen.getByRole("checkbox", { name: new RegExp(label) }));
  await user.click(
    screen.getByRole("button", { name: "Save and suggest skills" })
  );
}

const SKILLS_RESPONSE: TrustPacketSkillIndexResponse = {
  skills: [
    {
      skill_slug: "refund_eligibility",
      source_bundle_hash:
        "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      run_id: "22222222-2222-4222-8222-222222222222",
      readiness: ReadinessStatus.READY,
      pr_url: "https://github.com/swish/agent-skills/pull/17",
      last_refreshed_at: "2026-05-19T12:00:00Z",
      stale_after: "2026-05-19T12:01:00Z",
      blocker_count: 0,
      ui_copy: "Trust packet is ready for review",
    },
  ],
};

describe("SkilllayerSkillsPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockIsAdmin = true;
    mockDeleteTrustPacketSkill.mockResolvedValue(undefined);
    mockRunTrustPacketDetection.mockResolvedValue({
      enqueued: true,
      tenant_id: "tenant_acme",
    });
    mockMutate.mockResolvedValue(undefined);
    mockUseTrustPacketSkills.mockReturnValue({
      data: SKILLS_RESPONSE,
      error: undefined,
      isLoading: false,
      isValidating: false,
      mutate: mockMutate,
    });
    mockGenerateCandidate.mockResolvedValue({
      candidate_id: "cand-1",
      status: "pending_generation",
      generation_run_id: "33333333-3333-4333-8333-333333333333",
    });
    mockDismissCandidate.mockResolvedValue(undefined);
    mockMutateCandidates.mockResolvedValue(undefined);
    mockUseTrustPacketCandidates.mockReturnValue({
      data: { candidates: [] },
      error: undefined,
      isLoading: false,
      isValidating: false,
      mutate: mockMutateCandidates,
    });
    mockSetBusinessTypes.mockResolvedValue({ business_types: ["ecommerce"] });
    mockUseBusinessTypes.mockReturnValue({
      data: { business_types: [] },
      error: undefined,
      isLoading: false,
      isValidating: false,
      mutate: jest.fn(),
    });
    mockUseSuggestionFloor.mockReturnValue({
      data: undefined,
      error: undefined,
      isLoading: false,
      isValidating: false,
      mutate: jest.fn(),
    } as unknown as ReturnType<UseSuggestionFloorHook>);
    mockGitHubConnected = true;
    mockRouterPush.mockClear();
  });

  it("lets the reviewer delete a skill from the index", async () => {
    const user = userEvent.setup();

    render(<SkilllayerSkillsPage />);

    await user.click(
      screen.getByRole("button", { name: "Delete /refund_eligibility" })
    );

    expect(
      screen.getByText(/Delete \/refund_eligibility from \/app\/skills/)
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Delete" }));

    await waitFor(() => {
      expect(mockDeleteTrustPacketSkill).toHaveBeenCalledWith(
        "refund_eligibility"
      );
    });
    expect(mockMutate).toHaveBeenCalledTimes(1);
    expect(mockToastSuccess).toHaveBeenCalledWith(
      "/refund_eligibility deleted from Skills."
    );
    expect(mockToastError).not.toHaveBeenCalled();
    expect(mockToastWarning).not.toHaveBeenCalled();
  });

  it("blocks Suggest Skills until a business type is chosen", async () => {
    render(<SkilllayerSkillsPage />);

    expect(
      screen.getByRole("button", { name: "Suggest skills" })
    ).toBeDisabled();
  });

  it("triggers catalog-fill detection with the selected vertical and toasts success", async () => {
    const user = userEvent.setup();

    render(<SkilllayerSkillsPage />);

    await selectVerticalAndSuggest(user);

    await waitFor(() => {
      expect(mockRunTrustPacketDetection).toHaveBeenCalledWith("full", {
        businessTypes: ["ecommerce"],
      });
    });
    expect(mockToastSuccess).toHaveBeenCalledWith(
      "Scanning for skill suggestions.",
      expect.objectContaining({ description: expect.any(String) })
    );
    await waitFor(() => {
      expect(mockMutate).toHaveBeenCalled();
    });
    // Admin save persists the vertical before the sweep runs (CEO 3A / #259).
    expect(mockSetBusinessTypes).toHaveBeenCalledWith(["ecommerce"]);
    expect(mockToastError).not.toHaveBeenCalled();
  });

  describe("GitHub connect gate", () => {
    it("prompts to connect GitHub before a disconnected reviewer runs a sweep", async () => {
      const user = userEvent.setup();
      mockGitHubConnected = false;

      render(<SkilllayerSkillsPage />);
      await selectVerticalAndSuggest(user);

      expect(
        screen.getByText("Connect GitHub to publish your skills")
      ).toBeInTheDocument();
      expect(mockRunTrustPacketDetection).not.toHaveBeenCalled();
    });

    it("runs the sweep anyway when the reviewer chooses Generate anyway", async () => {
      const user = userEvent.setup();
      mockGitHubConnected = false;

      render(<SkilllayerSkillsPage />);
      await selectVerticalAndSuggest(user);
      await user.click(screen.getByRole("button", { name: "Generate anyway" }));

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
      await user.click(screen.getByRole("button", { name: "Connect GitHub" }));

      expect(mockRouterPush).toHaveBeenCalledWith("/admin/skills/github");
      expect(mockRunTrustPacketDetection).not.toHaveBeenCalled();
    });
  });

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

    it("does not start detection via Save-and-suggest when Slack is disconnected (handler backstop)", async () => {
      // The standalone "Suggest skills" button is disabled-gated, so it can
      // never prove the handler's own backstop. The picker's "Save and
      // suggest skills" trigger is NOT disabled by isKnownSlackDisconnected -
      // this is the path handleSuggestSkills's early return actually guards.
      floorReturning(false);
      const user = userEvent.setup();

      render(<SkilllayerSkillsPage />);
      await selectVerticalAndSuggest(user);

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

  it("toasts an error when detection fails to start", async () => {
    const user = userEvent.setup();
    mockRunTrustPacketDetection.mockRejectedValueOnce(
      new Error("detection failed")
    );

    render(<SkilllayerSkillsPage />);

    await selectVerticalAndSuggest(user);

    await waitFor(() => {
      expect(mockToastError).toHaveBeenCalled();
    });
    expect(mockToastSuccess).not.toHaveBeenCalled();
  });

  it("keeps delete success when the index refresh fails", async () => {
    const user = userEvent.setup();
    const refreshError = new Error("refresh failed");
    const consoleErrorSpy = jest
      .spyOn(console, "error")
      .mockImplementation(() => undefined);
    mockMutate.mockRejectedValueOnce(refreshError);

    render(<SkilllayerSkillsPage />);

    await user.click(
      screen.getByRole("button", { name: "Delete /refund_eligibility" })
    );

    await user.click(screen.getByRole("button", { name: "Delete" }));

    await waitFor(() => {
      expect(mockDeleteTrustPacketSkill).toHaveBeenCalledWith(
        "refund_eligibility"
      );
    });
    expect(mockToastSuccess).toHaveBeenCalledWith(
      "/refund_eligibility deleted from Skills."
    );
    await waitFor(() => {
      expect(mockToastWarning).toHaveBeenCalledWith(
        "Skill deleted but the skill list could not be refreshed.",
        {
          description: "refresh failed",
        }
      );
    });
    expect(consoleErrorSpy).toHaveBeenCalledWith(
      "Failed to refresh trust-packet skills.",
      refreshError
    );
    consoleErrorSpy.mockRestore();
    expect(mockToastError).not.toHaveBeenCalled();
  });

  it("shows an error and keeps the index unchanged when delete fails", async () => {
    const user = userEvent.setup();
    mockDeleteTrustPacketSkill.mockRejectedValueOnce(
      new Error("delete failed")
    );

    render(<SkilllayerSkillsPage />);

    await user.click(
      screen.getByRole("button", { name: "Delete /refund_eligibility" })
    );

    await user.click(screen.getByRole("button", { name: "Delete" }));

    await waitFor(() => {
      expect(mockDeleteTrustPacketSkill).toHaveBeenCalledWith(
        "refund_eligibility"
      );
    });
    await waitFor(() => {
      expect(mockToastError).toHaveBeenCalled();
    });
    expect(mockMutate).not.toHaveBeenCalled();
    expect(mockToastSuccess).not.toHaveBeenCalled();
  });

  it("dismisses the delete confirmation without deleting when cancelled", async () => {
    const user = userEvent.setup();

    render(<SkilllayerSkillsPage />);

    await user.click(
      screen.getByRole("button", { name: "Delete /refund_eligibility" })
    );

    expect(
      screen.getByText(/Delete \/refund_eligibility from \/app\/skills/)
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Cancel" }));

    await waitFor(() => {
      expect(
        screen.queryByText(/Delete \/refund_eligibility from \/app\/skills/)
      ).not.toBeInTheDocument();
    });
    expect(mockDeleteTrustPacketSkill).not.toHaveBeenCalled();
    expect(mockMutate).not.toHaveBeenCalled();
  });

  it("shows source, run, and PR identity for repeated generated skills", () => {
    mockUseTrustPacketSkills.mockReturnValue({
      data: {
        skills: [
          {
            skill_slug: "send_discount_offer",
            source_bundle_hash:
              "sha256:1111111111111111111111111111111111111111111111111111111111111111",
            run_id: "11111111-1111-4111-8111-111111111111",
            readiness: ReadinessStatus.READY,
            pr_url: "https://github.com/parthgupta812/Skills/pull/5",
            last_refreshed_at: "2026-05-25T09:20:00Z",
            stale_after: "2026-05-25T09:35:00Z",
            blocker_count: 0,
            ui_copy: "Trust packet is ready for review",
          },
          {
            skill_slug: "send_targeted_discount_offer",
            source_bundle_hash:
              "sha256:2222222222222222222222222222222222222222222222222222222222222222",
            run_id: "22222222-2222-4222-8222-222222222222",
            readiness: ReadinessStatus.READY,
            pr_url: "https://github.com/parthgupta812/Skills/pull/6",
            last_refreshed_at: "2026-05-25T10:12:00Z",
            stale_after: "2026-05-25T10:27:00Z",
            blocker_count: 0,
            ui_copy: "Trust packet is ready for review",
          },
        ],
      },
      error: undefined,
      isLoading: false,
      isValidating: false,
      mutate: mockMutate,
    });

    render(<SkilllayerSkillsPage />);

    expect(
      screen.getByRole("link", { name: "/send_discount_offer" })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "/send_targeted_discount_offer" })
    ).toBeInTheDocument();
    expect(screen.getByText("PR #5 linked")).toBeInTheDocument();
    expect(screen.getByText("PR #6 linked")).toBeInTheDocument();
    expect(screen.getByText("sha256:11111111")).toBeInTheDocument();
    expect(screen.getByText("sha256:22222222")).toBeInTheDocument();
    expect(screen.getByText("11111111")).toBeInTheDocument();
    expect(screen.getByText("22222222")).toBeInTheDocument();
    expect(
      screen.getByText("Last refreshed May 25, 2026, 9:20 AM UTC")
    ).toBeInTheDocument();
    expect(
      screen.getByText("Last refreshed May 25, 2026, 10:12 AM UTC")
    ).toBeInTheDocument();
    expect(
      screen.getAllByText("Trust packet is ready for review")
    ).toHaveLength(2);
  });

  it("mounts the composed floor once a business type is selected", async () => {
    const user = userEvent.setup();

    render(<SkilllayerSkillsPage />);

    // Unset: no floor yet, just the picker.
    expect(screen.queryByTestId("skilllayer-floor")).not.toBeInTheDocument();

    await selectVerticalAndSuggest(user);

    await waitFor(() => {
      expect(screen.getByTestId("skilllayer-floor")).toHaveTextContent(
        "floor:ecommerce"
      );
    });
  });

  it("seeds the floor from the tenant's persisted business type", async () => {
    mockUseBusinessTypes.mockReturnValue({
      data: { business_types: ["ecommerce"] },
      error: undefined,
      isLoading: false,
      isValidating: false,
      mutate: jest.fn(),
    });

    render(<SkilllayerSkillsPage />);

    await waitFor(() => {
      expect(screen.getByTestId("skilllayer-floor")).toHaveTextContent(
        "floor:ecommerce"
      );
    });
  });

  it("does not mount the floor or run a sweep when persisting the business type fails (bug_004)", async () => {
    const user = userEvent.setup();
    mockSetBusinessTypes.mockRejectedValueOnce(new Error("forbidden"));

    render(<SkilllayerSkillsPage />);
    await selectVerticalAndSuggest(user);

    await waitFor(() => {
      expect(mockToastError).toHaveBeenCalled();
    });
    // Persist rejected: selection must not be committed, so the floor stays
    // unmounted and the multi-minute sweep never starts on un-persisted state.
    expect(screen.queryByTestId("skilllayer-floor")).not.toBeInTheDocument();
    expect(mockRunTrustPacketDetection).not.toHaveBeenCalled();
  });

  it("polls the skills index while a skill is non-terminal and stops once terminal", () => {
    render(<SkilllayerSkillsPage />);

    const refreshInterval = latestSkillsRefreshInterval();
    expect(typeof refreshInterval).toBe("function");

    // Non-terminal states keep the generated-skills list refreshing.
    expect(
      refreshInterval({
        skills: [
          skillItem({ readiness: ReadinessStatus.GENERATION_IN_PROGRESS }),
        ],
      })
    ).toBe(SKILLS_POLL_INTERVAL_MS);
    expect(
      refreshInterval({
        skills: [skillItem({ readiness: ReadinessStatus.DRAFT })],
      })
    ).toBe(SKILLS_POLL_INTERVAL_MS);

    // Terminal/ready (and empty) stops polling so we never poll forever.
    expect(
      refreshInterval({
        skills: [skillItem({ readiness: ReadinessStatus.READY })],
      })
    ).toBe(0);
    expect(refreshInterval({ skills: [] })).toBe(0);
  });

  it("starts polling after Suggest Skills even when the index is empty, then stops after the settle window", async () => {
    jest.useFakeTimers();
    try {
      mockUseTrustPacketSkills.mockReturnValue({
        data: { skills: [] },
        error: undefined,
        isLoading: false,
        isValidating: false,
        mutate: mockMutate,
      });

      render(<SkilllayerSkillsPage />);

      // Before triggering detection, an empty index does not poll.
      expect(latestSkillsRefreshInterval()({ skills: [] })).toBe(0);

      await act(async () => {
        fireEvent.click(
          screen.getByRole("checkbox", { name: /E-commerce \/ Support/ })
        );
        await Promise.resolve();
      });
      await act(async () => {
        fireEvent.click(
          screen.getByRole("button", { name: "Save and suggest skills" })
        );
        await Promise.resolve();
        await Promise.resolve();
        await Promise.resolve();
      });

      // Detection enqueued: poll the still-empty index so new drafts appear.
      expect(mockRunTrustPacketDetection).toHaveBeenCalledWith("full", {
        businessTypes: ["ecommerce"],
      });
      expect(latestSkillsRefreshInterval()({ skills: [] })).toBe(
        SKILLS_POLL_INTERVAL_MS
      );

      // Once the settle window elapses with nothing non-terminal, polling stops.
      await act(async () => {
        jest.advanceTimersByTime(DETECTION_SETTLE_MS);
        await Promise.resolve();
      });
      expect(latestSkillsRefreshInterval()({ skills: [] })).toBe(0);
    } finally {
      jest.useRealTimers();
    }
  });

  it("shows a refreshing affordance while a skill is non-terminal", () => {
    mockUseTrustPacketSkills.mockReturnValue({
      data: {
        skills: [
          skillItem({
            skill_slug: "generating_skill",
            readiness: ReadinessStatus.GENERATION_IN_PROGRESS,
          }),
        ],
      },
      error: undefined,
      isLoading: false,
      isValidating: false,
      mutate: mockMutate,
    });

    render(<SkilllayerSkillsPage />);

    expect(
      screen.getByText(/Checking for new and updated skills/i)
    ).toBeInTheDocument();
  });

  it("hides the refreshing affordance once every skill is terminal", () => {
    render(<SkilllayerSkillsPage />);

    expect(
      screen.queryByText(/Checking for new and updated skills/i)
    ).not.toBeInTheDocument();
  });
});
