import { render, screen } from "@testing-library/react";
import { TooltipProvider } from "@radix-ui/react-tooltip";
import { SidebarTab } from "@opal/components";
import type { ReactElement } from "react";

function renderSidebarTab(ui: ReactElement) {
  return render(<TooltipProvider>{ui}</TooltipProvider>);
}

describe("SidebarTab accessibility", () => {
  it("names href tabs from their visible label", () => {
    renderSidebarTab(<SidebarTab href="/app/skills">Skills</SidebarTab>);

    expect(screen.getByRole("link", { name: "Skills" })).toHaveAttribute(
      "href",
      "/app/skills"
    );
  });

  it("keeps folded href tabs named from their label", () => {
    renderSidebarTab(
      <SidebarTab href="/app/agents" folded>
        Agents
      </SidebarTab>
    );

    expect(screen.getByRole("link", { name: "Agents" })).toHaveAttribute(
      "href",
      "/app/agents"
    );
  });

  it("supports an explicit link name for non-text tab content", () => {
    renderSidebarTab(
      <SidebarTab href="/app" ariaLabel="Home">
        <span aria-hidden="true">icon</span>
      </SidebarTab>
    );

    expect(screen.getByRole("link", { name: "Home" })).toHaveAttribute(
      "href",
      "/app"
    );
  });
});
