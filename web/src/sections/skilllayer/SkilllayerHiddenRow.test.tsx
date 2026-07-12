import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import SkilllayerHiddenRow from "@/sections/skilllayer/SkilllayerHiddenRow";

it("renders nothing when none hidden", () => {
  const { container } = render(
    <SkilllayerHiddenRow hiddenSlugs={[]} onUnhide={() => {}} />
  );
  expect(container).toBeEmptyDOMElement();
});

it("shows the hidden count collapsed by default", () => {
  render(<SkilllayerHiddenRow hiddenSlugs={["a", "b"]} onUnhide={() => {}} />);
  const toggle = screen.getByRole("button", { name: /hidden \(2\)/i });
  expect(toggle).toHaveAttribute("aria-expanded", "false");
  expect(screen.queryByRole("button", { name: /unhide a/i })).toBeNull();
});

it("expands and unhides", async () => {
  const onUnhide = jest.fn();
  render(<SkilllayerHiddenRow hiddenSlugs={["a", "b"]} onUnhide={onUnhide} />);
  const toggle = screen.getByRole("button", { name: /hidden \(2\)/i });
  await userEvent.click(toggle);
  expect(toggle).toHaveAttribute("aria-expanded", "true");
  await userEvent.click(screen.getByRole("button", { name: /unhide a/i }));
  expect(onUnhide).toHaveBeenCalledWith("a");
});

it("toggle is keyboard reachable", async () => {
  render(<SkilllayerHiddenRow hiddenSlugs={["a"]} onUnhide={() => {}} />);
  const toggle = screen.getByRole("button", { name: /hidden \(1\)/i });
  await userEvent.tab();
  expect(toggle).toHaveFocus();
  await userEvent.keyboard("{Enter}");
  expect(toggle).toHaveAttribute("aria-expanded", "true");
});
