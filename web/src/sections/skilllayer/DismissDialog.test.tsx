import { fireEvent } from "@testing-library/react";

import { render, screen } from "@tests/setup/test-utils";

import { CandidateDismissReason } from "@/lib/trustPacket/candidates";
import DismissDialog from "@/sections/skilllayer/DismissDialog";

test("dismiss button is disabled until a reason is selected", () => {
  const onConfirm = jest.fn();
  render(
    <DismissDialog
      open
      skillName="Refund eligibility"
      onOpenChange={jest.fn()}
      onConfirm={onConfirm}
    />
  );
  const dismissBtn = screen.getByRole("button", { name: /dismiss candidate/i });
  expect(dismissBtn).toBeDisabled();

  fireEvent.click(screen.getByLabelText(/duplicate/i));
  expect(dismissBtn).toBeEnabled();
});

test("confirm passes the selected reason and notes", () => {
  const onConfirm = jest.fn();
  render(
    <DismissDialog
      open
      skillName="Refund eligibility"
      onOpenChange={jest.fn()}
      onConfirm={onConfirm}
    />
  );
  fireEvent.click(screen.getByLabelText(/off-domain/i));
  fireEvent.change(screen.getByLabelText(/notes/i), {
    target: { value: "not our domain" },
  });
  fireEvent.click(screen.getByRole("button", { name: /dismiss candidate/i }));
  expect(onConfirm).toHaveBeenCalledWith(
    CandidateDismissReason.OFF_DOMAIN,
    "not our domain"
  );
});
