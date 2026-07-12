import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import SkilllayerFloorBanner from "@/sections/skilllayer/SkilllayerFloorBanner";
import type { FloorSweepStatus } from "@/lib/trustPacket/suggestionFloor.interfaces";

const idle: FloorSweepStatus = {
  running: false,
  grounded_count: 2,
  total_count: 5,
  failure: null,
};

it("shows one grounding spinner with progress", () => {
  render(
    <SkilllayerFloorBanner
      sweep={{ ...idle, running: true }}
      composeError={null}
      onRetry={() => {}}
    />
  );
  expect(screen.getByRole("status")).toHaveTextContent("2 of 5 grounded");
});

it("renders compose error with retry", async () => {
  const onRetry = jest.fn();
  render(
    <SkilllayerFloorBanner
      sweep={idle}
      composeError={{ message: "compose failed", recoverable: true }}
      onRetry={onRetry}
    />
  );
  expect(screen.getByText("compose failed")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: /retry/i }));
  expect(onRetry).toHaveBeenCalled();
});

it("renders nothing when idle and no error", () => {
  const { container } = render(
    <SkilllayerFloorBanner
      sweep={idle}
      composeError={null}
      onRetry={() => {}}
    />
  );
  expect(container).toBeEmptyDOMElement();
});
