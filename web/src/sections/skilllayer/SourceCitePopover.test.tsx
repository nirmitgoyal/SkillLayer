import { act, fireEvent, waitFor } from "@testing-library/react";

import { render, screen } from "@tests/setup/test-utils";

import type { CandidateSourceRow } from "@/lib/trustPacket/candidates";
import SourceCitePopover from "@/sections/skilllayer/SourceCitePopover";
import * as svc from "@/lib/trustPacket/svc";

jest.mock("@/lib/trustPacket/svc", () => ({
  ...jest.requireActual("@/lib/trustPacket/svc"),
  useSourcePreview: jest.fn(),
  remintSourcePreviewToken: jest.fn(),
}));

const mockedUseSourcePreview = svc.useSourcePreview as jest.Mock;

function source(
  overrides: Partial<CandidateSourceRow> = {}
): CandidateSourceRow {
  return {
    author: null,
    channel: "support",
    date: "1700000000.5",
    approval_state: "approved",
    evidence_ref: "slack__C1__1.0",
    changed_at: null,
    preview_token: "exp.sig",
    preview_token_expires_at: "2099-01-01T00:00:00Z",
    ...overrides,
  };
}

afterEach(() => jest.clearAllMocks());

test("renders the quoted message when loaded", async () => {
  mockedUseSourcePreview.mockReturnValue({
    data: {
      author: "Dana",
      channel: "support",
      source_type: "SLACK",
      timestamp: "1700000000.5",
      quoted_message: "Refunds over $500 need sign-off.",
      permalink: null,
    },
    error: undefined,
    isLoading: false,
    mutate: jest.fn(),
  });
  render(<SourceCitePopover candidateId="cand-1" source={source()} />);
  fireEvent.focus(screen.getByLabelText(/source:/i));
  await waitFor(() =>
    expect(
      screen.getByText("Refunds over $500 need sign-off.")
    ).toBeInTheDocument()
  );
});

test("shows Refresh link on a 401 TOKEN_EXPIRED error", async () => {
  mockedUseSourcePreview.mockReturnValue({
    data: undefined,
    error: { status: 401, info: { error_code: "TOKEN_EXPIRED" } },
    isLoading: false,
    mutate: jest.fn(),
  });
  render(<SourceCitePopover candidateId="cand-1" source={source()} />);
  fireEvent.focus(screen.getByLabelText(/source:/i));
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: /refresh link/i })
    ).toBeInTheDocument()
  );
});

test("shows Try again on a generic fetch failure", async () => {
  mockedUseSourcePreview.mockReturnValue({
    data: undefined,
    error: { status: 500, info: null },
    isLoading: false,
    mutate: jest.fn(),
  });
  render(<SourceCitePopover candidateId="cand-1" source={source()} />);
  fireEvent.focus(screen.getByLabelText(/source:/i));
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: /try again/i })
    ).toBeInTheDocument()
  );
});

test("keeps the popover open while the pointer crosses to the content", async () => {
  jest.useFakeTimers();
  try {
    mockedUseSourcePreview.mockReturnValue({
      data: {
        author: "Dana",
        channel: "support",
        source_type: "SLACK",
        timestamp: "1700000000.5",
        quoted_message: "Refunds over $500 need sign-off.",
        permalink: null,
      },
      error: undefined,
      isLoading: false,
      mutate: jest.fn(),
    });
    render(<SourceCitePopover candidateId="cand-1" source={source()} />);

    // Open the popover, then leave the trigger toward the portalled content.
    const trigger = screen.getByLabelText(/source:/i);
    fireEvent.mouseEnter(trigger);
    fireEvent.focus(trigger);
    const content = await screen.findByText("Refunds over $500 need sign-off.");
    fireEvent.mouseLeave(trigger);

    // Pointer reaches the portalled content within the grace window, which
    // cancels the pending close. Radix portals into document.body, so the
    // quoted message node is reachable via `screen`.
    fireEvent.mouseEnter(content);
    act(() => {
      jest.advanceTimersByTime(200);
    });

    expect(
      screen.getByText("Refunds over $500 need sign-off.")
    ).toBeInTheDocument();
  } finally {
    jest.useRealTimers();
  }
});
