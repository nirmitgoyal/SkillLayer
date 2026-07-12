import { render, screen } from "@tests/setup/test-utils";
import userEvent from "@testing-library/user-event";

import CandidateBanner from "@/sections/skilllayer/CandidateBanner";

describe("CandidateBanner", () => {
  it("renders a neutral banner as role=status with a recovery action", async () => {
    const onRecover = jest.fn();
    const user = userEvent.setup();
    render(
      <CandidateBanner
        tier="neutral"
        title="Evidence may have drifted"
        body="Re-check first."
        recoveryLabel="Re-run detection"
        onRecover={onRecover}
      />
    );
    expect(screen.getByRole("status")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Re-run detection" }));
    expect(onRecover).toHaveBeenCalledTimes(1);
  });

  it("renders an error banner as role=alert and omits the action without a label", () => {
    render(<CandidateBanner tier="error" title="Validation failed" body="x" />);
    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });
});
