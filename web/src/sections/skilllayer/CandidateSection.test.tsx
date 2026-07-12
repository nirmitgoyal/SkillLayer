import { render, screen } from "@tests/setup/test-utils";
import userEvent from "@testing-library/user-event";

import CandidateSection from "@/sections/skilllayer/CandidateSection";

describe("CandidateSection", () => {
  it("toggles body visibility and aria-expanded on header click", async () => {
    const user = userEvent.setup();
    render(
      <CandidateSection title="Source citations" summary="1 source">
        <div>section-body</div>
      </CandidateSection>
    );

    const header = screen.getByRole("button", { name: /Source citations/ });
    expect(header).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("section-body")).not.toBeInTheDocument();

    await user.click(header);
    expect(header).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("section-body")).toBeVisible();
  });

  it("respects defaultOpen", () => {
    render(
      <CandidateSection title="Skill behavior" summary="" defaultOpen>
        <div>open-body</div>
      </CandidateSection>
    );
    expect(
      screen.getByRole("button", { name: /Skill behavior/ })
    ).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("open-body")).toBeVisible();
  });
});
