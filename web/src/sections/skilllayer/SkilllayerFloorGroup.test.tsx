import { fireEvent, render, screen } from "@tests/setup/test-utils";
import userEvent from "@testing-library/user-event";

import SkilllayerFloorGroup from "@/sections/skilllayer/SkilllayerFloorGroup";
import type {
  CatalogSkillKind,
  SuggestionRow,
} from "@/lib/trustPacket/suggestionFloor.interfaces";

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
    summary: "Decide refund eligibility.",
    is_generatable: true,
    candidate_id: "cand-1",
    ...overrides,
  };
}

function renderGroup(kind: CatalogSkillKind, rows: SuggestionRow[]) {
  const onGenerate = jest.fn();
  const onReground = jest.fn();
  const onHide = jest.fn();
  render(
    <SkilllayerFloorGroup
      kind={kind}
      rows={rows}
      generatingId={null}
      onGenerate={onGenerate}
      onReground={onReground}
      onHide={onHide}
    />
  );
  return { onGenerate, onReground, onHide };
}

describe("SkilllayerFloorGroup", () => {
  it("renders nothing when there are no rows", () => {
    renderGroup("decision", []);
    expect(screen.queryByText("Decision skills")).not.toBeInTheDocument();
  });

  it("renders the decision title with a count and collapses skeletons into an expander", () => {
    renderGroup("decision", [
      row(),
      row({ slug: "warranty_claim", state: "skeleton", candidate_id: null }),
    ]);
    expect(screen.getByText("Decision skills")).toBeInTheDocument();
    expect(screen.getByText("2")).toBeInTheDocument();
    expect(screen.getByText(/Not yet grounded \(1\)/)).toBeInTheDocument();
    // The grounded card is rendered (its Generate action is present).
    expect(
      screen.getByRole("button", { name: "Generate refund_eligibility" })
    ).toBeInTheDocument();
  });

  it("marks the action group as spec only", () => {
    renderGroup("action", [
      row({ kind: "action", state: "display_only", is_generatable: false }),
    ]);
    expect(screen.getByText("Action skills")).toBeInTheDocument();
    expect(screen.getByText("spec only")).toBeInTheDocument();
  });

  it("keeps skeleton items hidden until the expander is opened, then exposes per-row Hide", () => {
    const { onHide } = renderGroup("decision", [
      row({ slug: "warranty_claim", state: "skeleton", candidate_id: null }),
    ]);
    // Collapsed: no Hide control yet.
    expect(
      screen.queryByRole("button", { name: /Hide warranty_claim/ })
    ).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Not yet grounded/ }));

    const hide = screen.getByRole("button", {
      name: "Hide warranty_claim from this catalog",
    });
    fireEvent.click(hide);
    expect(onHide).toHaveBeenCalledWith("warranty_claim");
  });

  it("exposes the skeleton expander to the keyboard with aria-expanded (T25)", async () => {
    const user = userEvent.setup();
    renderGroup("decision", [
      row({ slug: "warranty_claim", state: "skeleton", candidate_id: null }),
    ]);
    const expander = screen.getByRole("button", { name: /Not yet grounded/ });
    expect(expander).toHaveAttribute("aria-expanded", "false");
    expander.focus();
    await user.keyboard("{Enter}");
    expect(expander).toHaveAttribute("aria-expanded", "true");
  });
});
