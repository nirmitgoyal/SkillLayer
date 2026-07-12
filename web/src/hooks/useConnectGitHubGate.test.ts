/**
 * @jest-environment jsdom
 */

import { act, renderHook } from "@testing-library/react";

import { useConnectGitHubGate } from "@/hooks/useConnectGitHubGate";

const mockRouterPush = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockRouterPush }),
}));

type StatusData = {
  connected: boolean;
  account_login: string | null;
  target_repo: string | null;
  publish_state: null;
};

let mockStatusData: StatusData | undefined;
jest.mock("@/lib/trustPacket/githubConnect", () => ({
  useGitHubConnectStatus: () => ({ data: mockStatusData }),
}));

function connected(): StatusData {
  return {
    connected: true,
    account_login: "acme",
    target_repo: "acme/Skills",
    publish_state: null,
  };
}

function disconnected(): StatusData {
  return {
    connected: false,
    account_login: null,
    target_repo: null,
    publish_state: null,
  };
}

beforeEach(() => {
  mockRouterPush.mockClear();
  mockStatusData = undefined;
});

describe("useConnectGitHubGate", () => {
  it("is not known-disconnected when GitHub is connected", () => {
    mockStatusData = connected();
    const { result } = renderHook(() => useConnectGitHubGate());
    expect(result.current.isKnownDisconnected).toBe(false);
  });

  it("is known-disconnected when the status says connected: false", () => {
    mockStatusData = disconnected();
    const { result } = renderHook(() => useConnectGitHubGate());
    expect(result.current.isKnownDisconnected).toBe(true);
  });

  it("fails open while status is still loading (undefined)", () => {
    mockStatusData = undefined;
    const { result } = renderHook(() => useConnectGitHubGate());
    expect(result.current.isKnownDisconnected).toBe(false);
  });

  it("requestGate opens the modal and proceedAnyway runs the stashed action", () => {
    mockStatusData = disconnected();
    const proceed = jest.fn();
    const { result } = renderHook(() => useConnectGitHubGate());

    act(() => result.current.requestGate(proceed));
    expect(result.current.isGateOpen).toBe(true);

    act(() => result.current.proceedAnyway());
    expect(proceed).toHaveBeenCalledTimes(1);
    expect(result.current.isGateOpen).toBe(false);
  });

  it("connectGitHub routes to the connect panel and drops the stashed action", () => {
    mockStatusData = disconnected();
    const proceed = jest.fn();
    const { result } = renderHook(() => useConnectGitHubGate());

    act(() => result.current.requestGate(proceed));
    act(() => result.current.connectGitHub());

    expect(mockRouterPush).toHaveBeenCalledWith("/admin/skills/github");
    expect(proceed).not.toHaveBeenCalled();
    expect(result.current.isGateOpen).toBe(false);
  });

  it("closeGate dismisses without running the stashed action", () => {
    mockStatusData = disconnected();
    const proceed = jest.fn();
    const { result } = renderHook(() => useConnectGitHubGate());

    act(() => result.current.requestGate(proceed));
    act(() => result.current.closeGate());

    expect(proceed).not.toHaveBeenCalled();
    expect(result.current.isGateOpen).toBe(false);
  });
});
