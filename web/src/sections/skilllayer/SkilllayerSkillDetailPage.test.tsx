import { render, screen } from "@tests/setup/test-utils";
import userEvent from "@testing-library/user-event";

import {
  ProjectionCheckStatus,
  ProjectionFreshnessStatus,
  ReadinessStatus,
} from "@/lib/trustPacket/types";
import type { TrustPacketProjection } from "@/lib/trustPacket/types";
import SkilllayerSkillDetailPage from "@/sections/skilllayer/SkilllayerSkillDetailPage";

const mockRouterBack = jest.fn();
const mockRouterPush = jest.fn();
const mockUseTrustPacketSkill = jest.fn();
const SKILL_DESCRIPTION =
  "Decide whether a Swish customer is eligible, ineligible, or needs escalation for a refund request.";
const DIRECTORY_ENTRIES = [
  { path: "SKILL.md", entry_type: "file" },
  { path: "runtimes", entry_type: "directory" },
  { path: "runtimes/elevenlabs.md", entry_type: "file" },
  { path: "tests", entry_type: "directory" },
  { path: "tests/test_refund_eligibility.py", entry_type: "file" },
] as const;
const PROJECTION: TrustPacketProjection = {
  projection_kind: "artifact",
  skill_slug: "refund_eligibility",
  skill_description: SKILL_DESCRIPTION,
  directory_entries: [...DIRECTORY_ENTRIES],
  source_bundle_hash:
    "sha256:6154ba14aaf4daed2c40e0d8a1f040efe83cb107fda495d23c6defb1df6131fe",
  run_id: "22222222-2222-4222-8222-222222222222",
  readiness: ReadinessStatus.READY,
  is_ready: true,
  ui_copy: "Trust packet is ready for review",
  ready_blockers: [],
  runtime_locked: true,
  runtime_import_eligible: false,
  runtime_gate_id: null,
  runtime_lock_copy:
    "ElevenLabs import/use remains locked until reviewed/import verification passes.",
  pr: {
    url: "https://github.com/swish/agent-skills/pull/17",
    is_safe_url: true,
    skill_directory_url:
      "https://github.com/swish/agent-skills/tree/main/refund_eligibility",
    head_sha: "abc123",
    validated_head_sha: "abc123",
    publish_state: "updated",
    check_status: ProjectionCheckStatus.PASSED,
  },
  freshness: {
    status: ProjectionFreshnessStatus.FRESH,
    last_refreshed_at: "2026-05-19T12:00:00Z",
    stale_after: "2026-05-19T12:01:00Z",
    etag: "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  },
  approved_source_count: 1,
  claim_count: 1,
  test_count: 1,
  blocker_count: 0,
  runtime_profiles: ["elevenlabs"],
  claim_evidence_test_rows: [],
};

jest.mock("next/navigation", () => ({
  useRouter: () => ({
    back: mockRouterBack,
    push: mockRouterPush,
  }),
}));

jest.mock("@/lib/trustPacket/svc", () => ({
  useTrustPacketSkill: (...args: unknown[]) => mockUseTrustPacketSkill(...args),
}));

describe("SkilllayerSkillDetailPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockUseTrustPacketSkill.mockReturnValue({
      data: undefined,
      error: undefined,
      mutate: jest.fn(),
    });
  });

  it("routes the Back button to the skills index when the detail page is direct-loaded", async () => {
    const user = userEvent.setup();

    render(
      <SkilllayerSkillDetailPage
        skillSlug="send_targeted_discount_offer"
        sourceBundleHash="sha256:f5036346f48559e55e3ca607a11753570fd550062c3b8f2cc5229918ed88fc59"
        runId="858008e9-de88-4c08-ba3f-a683d054d61f"
      />
    );

    await user.click(screen.getByRole("button", { name: "Back" }));

    expect(mockRouterPush).toHaveBeenCalledWith("/app/skills");
    expect(mockRouterBack).not.toHaveBeenCalled();
  });

  it("renders the generated skill description in the page header", () => {
    mockUseTrustPacketSkill.mockReturnValue({
      data: PROJECTION,
      error: undefined,
      mutate: jest.fn(),
    });

    render(
      <SkilllayerSkillDetailPage
        skillSlug="refund_eligibility"
        sourceBundleHash="sha256:6154ba14aaf4daed2c40e0d8a1f040efe83cb107fda495d23c6defb1df6131fe"
        runId="22222222-2222-4222-8222-222222222222"
      />
    );

    expect(screen.getByText(SKILL_DESCRIPTION)).toBeVisible();
    expect(
      screen.queryByText(
        "Read-only trust-packet projection. GitHub remains the approval source of truth."
      )
    ).not.toBeInTheDocument();
  });

  it("shows the dominant projection message in the header for non-ready artifacts", () => {
    mockUseTrustPacketSkill.mockReturnValue({
      data: {
        ...PROJECTION,
        readiness: ReadinessStatus.BLOCKED,
        is_ready: false,
        ui_copy: "safe GitHub PR URL is missing",
        ready_blockers: ["safe GitHub PR URL is missing"],
      },
      error: undefined,
      mutate: jest.fn(),
    });

    render(
      <SkilllayerSkillDetailPage
        skillSlug="refund_eligibility"
        sourceBundleHash="sha256:6154ba14aaf4daed2c40e0d8a1f040efe83cb107fda495d23c6defb1df6131fe"
        runId="22222222-2222-4222-8222-222222222222"
      />
    );

    expect(screen.getByText("safe GitHub PR URL is missing")).toBeVisible();
    expect(screen.queryByText(SKILL_DESCRIPTION)).not.toBeInTheDocument();
  });

  it("keeps the artifact detail UI to status, skill link, and directory overview", () => {
    mockUseTrustPacketSkill.mockReturnValue({
      data: PROJECTION,
      error: undefined,
      mutate: jest.fn(),
    });

    render(
      <SkilllayerSkillDetailPage
        skillSlug="refund_eligibility"
        sourceBundleHash="sha256:6154ba14aaf4daed2c40e0d8a1f040efe83cb107fda495d23c6defb1df6131fe"
        runId="22222222-2222-4222-8222-222222222222"
      />
    );

    expect(screen.getByRole("heading", { name: "Status" })).toBeVisible();
    expect(screen.getByText("Ready")).toBeVisible();
    expect(screen.getByRole("link", { name: "View skill" })).toHaveAttribute(
      "href",
      "https://github.com/swish/agent-skills/tree/main/refund_eligibility"
    );
    expect(
      screen.getByRole("heading", { name: "Directory overview" })
    ).toBeVisible();
    expect(screen.getByText("SKILL.md")).toBeVisible();
    expect(screen.getByText("runtimes/elevenlabs.md")).toBeVisible();
    expect(screen.getByText("tests/test_refund_eligibility.py")).toBeVisible();
    expect(screen.queryByText("Source snapshot")).not.toBeInTheDocument();
    expect(screen.queryByText("Runtime locked")).not.toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "Skill behavior" })
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("region", { name: "Review matrix" })
    ).not.toBeInTheDocument();
  });
});
