import { fireEvent, render, screen } from "@tests/setup/test-utils";

import { ReadinessStatus } from "@/lib/trustPacket/types";
import SkilllayerFloorRow from "@/sections/skilllayer/SkilllayerFloorRow";
import type { SuggestionRow } from "@/lib/trustPacket/suggestionFloor.interfaces";

jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: jest.fn() }),
  usePathname: () => "/app/skills",
}));

function row(overrides: Partial<SuggestionRow> = {}): SuggestionRow {
  return {
    slug: "refund_eligibility",
    title: "Refund eligibility",
    kind: "decision",
    state: "grounded",
    summary: "Decide refund eligibility from policy.",
    is_generatable: true,
    candidate_id: "cand-1",
    ...overrides,
  };
}

function renderRow(
  r: SuggestionRow,
  extra: Partial<{ isGenerating: boolean }> = {}
) {
  const onGenerate = jest.fn();
  const onReground = jest.fn();
  const onHide = jest.fn();
  render(
    <SkilllayerFloorRow
      row={r}
      isGenerating={extra.isGenerating ?? false}
      onGenerate={onGenerate}
      onReground={onReground}
      onHide={onHide}
    />
  );
  return { onGenerate, onReground, onHide };
}

describe("SkilllayerFloorRow", () => {
  it("shows Generate on a grounded, generatable decision row and calls onGenerate", () => {
    const { onGenerate } = renderRow(row());
    const btn = screen.getByRole("button", {
      name: "Generate refund_eligibility",
    });
    fireEvent.click(btn);
    expect(onGenerate).toHaveBeenCalledWith("cand-1");
  });

  it("never shows Generate for an action skill, and shows the spec-only lockline", () => {
    renderRow(row({ kind: "action", state: "grounded" }));
    expect(
      screen.getByText("Reviewable spec — never runs or approves here.")
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /^Generate/ })
    ).not.toBeInTheDocument();
  });

  it("renders a failed row with a Retry button that re-triggers generate (T1)", () => {
    const { onGenerate } = renderRow(
      row({ state: "failed", failure_reason: "LLM call timed out" })
    );
    expect(screen.getByText("LLM call timed out")).toBeInTheDocument();
    const retry = screen.getByRole("button", {
      name: "Retry refund_eligibility",
    });
    fireEvent.click(retry);
    expect(onGenerate).toHaveBeenCalledWith("cand-1");
  });

  it("falls back to default copy when a failed row has no reason (T1)", () => {
    renderRow(row({ state: "failed", failure_reason: null }));
    expect(
      screen.getByText("Generation failed. Retry to try again.")
    ).toBeInTheDocument();
  });

  it("makes a generated skill reachable in-app, and links GitHub in a new tab when READY (T4)", () => {
    renderRow(
      row({
        state: "already_generated",
        generated_readiness: ReadinessStatus.READY,
        generated_skill_url: "https://github.com/acme/skills/tree/main/refund",
      })
    );
    const inApp = screen.getByRole("link", {
      name: "View refund_eligibility in your Skills",
    });
    expect(inApp).toHaveAttribute("href", "/app/skills/refund_eligibility");

    const github = screen.getByRole("link", {
      name: "View skill refund_eligibility on GitHub",
    });
    expect(github).toHaveAttribute(
      "href",
      "https://github.com/acme/skills/tree/main/refund"
    );
    expect(github).toHaveAttribute("target", "_blank");
  });

  it("links the GitHub draft PR for a non-READY generated skill that has a URL (T4)", () => {
    renderRow(
      row({
        state: "already_generated",
        generated_readiness: ReadinessStatus.DRAFT,
        generated_skill_url: "https://github.com/acme/skills/pull/42",
      })
    );
    const github = screen.getByRole("link", {
      name: "View skill refund_eligibility on GitHub",
    });
    expect(github).toHaveAttribute(
      "href",
      "https://github.com/acme/skills/pull/42"
    );
    expect(github).toHaveAttribute("target", "_blank");
    // Interactive.Stateless auto-applies the canonical noopener+noreferrer for
    // target=_blank — don't pass a weaker rel that would override it (T9).
    expect(github).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("keeps the in-app link but hides the GitHub link when a non-READY skill has no URL (T4)", () => {
    renderRow(
      row({
        state: "already_generated",
        generated_readiness: ReadinessStatus.DRAFT,
        generated_skill_url: null,
      })
    );
    expect(
      screen.getByRole("link", {
        name: "View refund_eligibility in your Skills",
      })
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: /on GitHub/ })
    ).not.toBeInTheDocument();
  });

  it("shows 'Ready to use' when a merged skill carries publish_state pr_merged (bug_009)", () => {
    renderRow(
      row({
        state: "already_generated",
        generated_readiness: ReadinessStatus.READY,
        generated_publish_state: "pr_merged",
        generated_skill_url: "https://github.com/acme/skills/pull/7",
      })
    );
    expect(screen.getByText("Ready to use")).toBeInTheDocument();
  });

  it("shows the real readiness via StatusPill for a non-READY already-generated row (T22)", () => {
    renderRow(
      row({
        state: "already_generated",
        generated_readiness: ReadinessStatus.DRAFT,
        generated_skill_url: null,
      })
    );
    // T22/DR5: the floor reuses the shipped StatusPill with the skill's real
    // readiness (not an invented "Ready") — the adapter only ever sets a GitHub
    // URL once READY, so a Draft never offers a dead GitHub link.
    expect(screen.getByText("Draft")).toBeInTheDocument();
  });

  it("shows reason-specific copy for a display_only decision row (T5)", () => {
    renderRow(
      row({
        state: "display_only",
        is_generatable: false,
        display_only_reason: "unsupported_structure",
      })
    );
    expect(
      screen.getByText("Generation coming soon for this skill type")
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /^Generate/ })
    ).not.toBeInTheDocument();
  });

  it("does not repeat coming-soon meta on an action display_only row (lockline covers it) (T5)", () => {
    renderRow(
      row({
        kind: "action",
        state: "display_only",
        is_generatable: false,
        display_only_reason: "action_spec_only",
      })
    );
    expect(
      screen.getByText("Reviewable spec — never runs or approves here.")
    ).toBeInTheDocument();
    expect(
      screen.queryByText("Generation coming soon for this skill type")
    ).not.toBeInTheDocument();
  });

  it("falls back to placeholder copy when summary is empty (T11)", () => {
    renderRow(row({ summary: "" }));
    expect(screen.getByText("No description yet.")).toBeInTheDocument();
  });

  it("carries screen-reader text on the state pill, not color alone (T25)", () => {
    renderRow(row({ state: "grounding", candidate_id: "cand-1" }));
    expect(screen.getByText(/Reading evidence now/)).toBeInTheDocument();
  });

  it("offers Hide on a non-generated row and calls onHide with the slug (T8)", () => {
    const { onHide } = renderRow(
      row({ state: "skeleton", candidate_id: null })
    );
    const hide = screen.getByRole("button", {
      name: "Hide refund_eligibility from this catalog",
    });
    fireEvent.click(hide);
    expect(onHide).toHaveBeenCalledWith("refund_eligibility");
  });
});
