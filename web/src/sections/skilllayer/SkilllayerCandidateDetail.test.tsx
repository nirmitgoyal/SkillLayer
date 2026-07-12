import { act, fireEvent, render, screen } from "@tests/setup/test-utils";

import { CandidateSkillStatus } from "@/lib/trustPacket/candidates";
import type { CandidateReviewProjection } from "@/lib/trustPacket/candidates";
import { ReadinessStatus } from "@/lib/trustPacket/types";
import SkilllayerCandidateDetail from "@/sections/skilllayer/SkilllayerCandidateDetail";

const mockRouterPush = jest.fn();
const mockUseCandidateReview = jest.fn();
const mockDismissCandidate = jest.fn();

jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockRouterPush }),
  usePathname: () => "/app/skills/c1",
}));
jest.mock("@/lib/trustPacket/svc", () => ({
  useCandidateReview: (...args: unknown[]) => mockUseCandidateReview(...args),
  useSourcePreview: () => ({
    data: undefined,
    error: undefined,
    isLoading: false,
    mutate: jest.fn(),
  }),
  remintSourcePreviewToken: jest.fn(),
  dismissCandidate: (...args: unknown[]) => mockDismissCandidate(...args),
}));

function projection(
  overrides: Partial<CandidateReviewProjection> = {}
): CandidateReviewProjection {
  return {
    id: "c1",
    name: "Refund eligibility",
    status: ReadinessStatus.READY,
    candidate_status: CandidateSkillStatus.OPENED,
    blockers: [],
    source_snapshot_hash: "sha256:" + "a".repeat(64),
    run_id: "22222222-2222-4222-8222-222222222222",
    last_refreshed: "2026-06-11T12:00:00Z",
    behavior_md: "## What this skill decides\n\nDecide refund eligibility.",
    sources: [
      {
        author: null,
        channel: "support",
        date: "1716400000.000100",
        approval_state: "approved",
        evidence_ref: "slack://C1/msg1",
        changed_at: null,
        preview_token: null,
        preview_token_expires_at: null,
      },
    ],
    tests: { pass_count: 0, fail_count: 0, edge_cases: 0, rows: [] },
    runtime: { existing_skill: null, similarity_pct: null },
    cost: null,
    conflicts: [],
    pr_url: "https://github.com/swish-skilllayer/agent-skills/pull/17",
    ...overrides,
  };
}

describe("SkilllayerCandidateDetail", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockUseCandidateReview.mockReturnValue({
      data: undefined,
      error: undefined,
      mutate: jest.fn(),
    });
  });

  it("renders the candidate name, ready pill, and View draft PR link when OPENED", () => {
    mockUseCandidateReview.mockReturnValue({
      data: projection(),
      error: undefined,
      mutate: jest.fn(),
    });
    render(<SkilllayerCandidateDetail candidateId="c1" />);

    expect(screen.getByText("Refund eligibility")).toBeVisible();
    expect(screen.getByText("Ready")).toBeVisible();
    const link = screen.getByRole("link", { name: /View draft PR/ });
    expect(link).toHaveAttribute(
      "href",
      "https://github.com/swish-skilllayer/agent-skills/pull/17"
    );
    expect(link).toHaveAttribute("target", "_blank");
  });

  it("omits View draft PR when the candidate is not OPENED", () => {
    mockUseCandidateReview.mockReturnValue({
      data: projection({
        candidate_status: CandidateSkillStatus.PENDING_PR,
        status: ReadinessStatus.CI_PENDING,
        pr_url: null,
      }),
      error: undefined,
      mutate: jest.fn(),
    });
    render(<SkilllayerCandidateDetail candidateId="c1" />);
    expect(
      screen.queryByRole("link", { name: /View draft PR/ })
    ).not.toBeInTheDocument();
  });

  it("renders the neutral stale banner with a re-run recovery", () => {
    mockUseCandidateReview.mockReturnValue({
      data: projection({
        candidate_status: CandidateSkillStatus.DETECTED,
        status: ReadinessStatus.STALE,
        pr_url: null,
        run_id: null,
        source_snapshot_hash: null,
      }),
      error: undefined,
      mutate: jest.fn(),
    });
    render(<SkilllayerCandidateDetail candidateId="c1" />);
    expect(screen.getByText("Stale")).toBeVisible();
    expect(
      screen.getByRole("button", { name: "Re-run detection" })
    ).toBeVisible();
  });

  it("renders projected source metadata without embedding the preview body", () => {
    mockUseCandidateReview.mockReturnValue({
      data: projection(),
      error: undefined,
      mutate: jest.fn(),
    });
    render(<SkilllayerCandidateDetail candidateId="c1" />);
    // The cited channel renders inside the SourceCite chip; the message body
    // is never embedded (Phase 15 fetches preview bodies via signed token).
    expect(screen.getAllByLabelText(/source: support/).length).toBeGreaterThan(
      0
    );
    expect(
      screen.queryByText(/Decisive refund guidance/)
    ).not.toBeInTheDocument();
  });

  it("dismiss shows an undo toast and persists after 5s", async () => {
    jest.useFakeTimers();
    mockDismissCandidate.mockResolvedValue(undefined);
    mockUseCandidateReview.mockReturnValue({
      data: projection(),
      error: undefined,
      mutate: jest.fn(),
    });
    render(<SkilllayerCandidateDetail candidateId="c1" />);

    fireEvent.click(screen.getByRole("button", { name: /^dismiss$/i }));
    fireEvent.click(screen.getByLabelText(/duplicate/i));
    fireEvent.click(screen.getByRole("button", { name: /dismiss candidate/i }));

    expect(screen.getByRole("status")).toHaveTextContent(/dismissed/i);
    expect(mockDismissCandidate).not.toHaveBeenCalled();

    jest.advanceTimersByTime(5000);
    await Promise.resolve();
    await Promise.resolve();

    expect(mockDismissCandidate).toHaveBeenCalledTimes(1);
    jest.useRealTimers();
  });

  it("undo cancels the dismissal before it persists", async () => {
    jest.useFakeTimers();
    mockDismissCandidate.mockResolvedValue(undefined);
    mockUseCandidateReview.mockReturnValue({
      data: projection(),
      error: undefined,
      mutate: jest.fn(),
    });
    render(<SkilllayerCandidateDetail candidateId="c1" />);

    fireEvent.click(screen.getByRole("button", { name: /^dismiss$/i }));
    fireEvent.click(screen.getByLabelText(/duplicate/i));
    fireEvent.click(screen.getByRole("button", { name: /dismiss candidate/i }));
    fireEvent.click(screen.getByRole("button", { name: /^undo$/i }));
    jest.advanceTimersByTime(5000);
    expect(mockDismissCandidate).not.toHaveBeenCalled();
    jest.useRealTimers();
  });

  it("surfaces an error and offers retry when dismiss fails", async () => {
    jest.useFakeTimers();
    mockDismissCandidate.mockRejectedValueOnce(new Error("boom"));
    mockUseCandidateReview.mockReturnValue({
      data: projection(),
      error: undefined,
      mutate: jest.fn(),
    });
    render(<SkilllayerCandidateDetail candidateId="c1" />);

    fireEvent.click(screen.getByRole("button", { name: /^dismiss$/i }));
    fireEvent.click(screen.getByLabelText(/duplicate/i));
    fireEvent.click(screen.getByRole("button", { name: /dismiss candidate/i }));

    await act(async () => {
      jest.advanceTimersByTime(5000);
      await Promise.resolve();
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(mockDismissCandidate).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("alert")).toHaveTextContent(/couldn't dismiss/i);
    expect(mockRouterPush).not.toHaveBeenCalled();

    mockDismissCandidate.mockResolvedValueOnce(undefined);

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /try again/i }));
      await Promise.resolve();
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(mockRouterPush).toHaveBeenCalledWith("/app/skills");
    jest.useRealTimers();
  });
});
