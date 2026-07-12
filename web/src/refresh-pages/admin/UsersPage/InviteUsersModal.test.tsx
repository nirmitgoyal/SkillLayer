import { render, screen, waitFor, userEvent } from "@tests/setup/test-utils";
import InviteUsersModal from "./InviteUsersModal";
import type { EmailInviteStatus } from "./interfaces";

const mockInviteUsers = jest.fn();
const mockToastSuccess = jest.fn();
const mockToastError = jest.fn();
const mockToastWarning = jest.fn();

jest.mock("./svc", () => ({
  inviteUsers: (...args: unknown[]) => mockInviteUsers(...args),
}));

jest.mock("@/hooks/useToast", () => ({
  toast: {
    success: (...args: unknown[]) => mockToastSuccess(...args),
    error: (...args: unknown[]) => mockToastError(...args),
    warning: (...args: unknown[]) => mockToastWarning(...args),
  },
}));

async function inviteOneEmail() {
  const user = userEvent.setup();
  render(<InviteUsersModal open onOpenChange={jest.fn()} />);
  // Press Enter to commit the email as a chip — the Invite button stays
  // disabled until at least one valid chip exists.
  await user.type(
    screen.getByPlaceholderText("Add an email and press enter"),
    "person@example.com{Enter}"
  );
  await user.click(screen.getByRole("button", { name: "Invite" }));
  return user;
}

describe("InviteUsersModal email_invite_status handling", () => {
  afterEach(() => {
    jest.clearAllMocks();
  });

  test("SENT -> success toast", async () => {
    mockInviteUsers.mockResolvedValueOnce({
      invited_count: 1,
      email_invite_status: "SENT" satisfies EmailInviteStatus,
    });

    await inviteOneEmail();

    await waitFor(() => {
      expect(mockInviteUsers).toHaveBeenCalledWith(["person@example.com"]);
    });
    expect(mockToastSuccess).toHaveBeenCalledWith(
      "Invited 1 user — invite emails sent"
    );
    expect(mockToastWarning).not.toHaveBeenCalled();
    expect(mockToastError).not.toHaveBeenCalled();
  });

  test("DISABLED -> warning toast", async () => {
    mockInviteUsers.mockResolvedValueOnce({
      invited_count: 1,
      email_invite_status: "DISABLED" satisfies EmailInviteStatus,
    });

    await inviteOneEmail();

    await waitFor(() => {
      expect(mockToastWarning).toHaveBeenCalledWith(
        "Invited 1 user — email invites are disabled (set ENABLE_EMAIL_INVITES=true)"
      );
    });
    expect(mockToastSuccess).not.toHaveBeenCalled();
    expect(mockToastError).not.toHaveBeenCalled();
  });

  test("NOT_CONFIGURED -> warning toast", async () => {
    mockInviteUsers.mockResolvedValueOnce({
      invited_count: 1,
      email_invite_status: "NOT_CONFIGURED" satisfies EmailInviteStatus,
    });

    await inviteOneEmail();

    await waitFor(() => {
      expect(mockToastWarning).toHaveBeenCalledWith(
        "Invited 1 user — email not configured (no SMTP/SendGrid)"
      );
    });
    expect(mockToastSuccess).not.toHaveBeenCalled();
    expect(mockToastError).not.toHaveBeenCalled();
  });

  test("SEND_FAILED -> error toast", async () => {
    mockInviteUsers.mockResolvedValueOnce({
      invited_count: 1,
      email_invite_status: "SEND_FAILED" satisfies EmailInviteStatus,
    });

    await inviteOneEmail();

    await waitFor(() => {
      expect(mockToastError).toHaveBeenCalledWith(
        "Invited 1 user — invite email failed to send, check server logs"
      );
    });
    expect(mockToastSuccess).not.toHaveBeenCalled();
    expect(mockToastWarning).not.toHaveBeenCalled();
  });
});
