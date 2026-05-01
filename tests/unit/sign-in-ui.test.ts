// @vitest-environment jsdom

import { act, createElement } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SignInScreen } from "@/components/skilllayer/auth/SignInScreen";

const signInSocialMock = vi.hoisted(() => vi.fn());

vi.mock("@/lib/auth/client", () => ({
  authClient: {
    signIn: {
      social: signInSocialMock,
    },
  },
}));

type ReactActGlobal = typeof globalThis & {
  IS_REACT_ACT_ENVIRONMENT: boolean;
};

let container: HTMLDivElement;
let root: Root;

function buttonByName(name: string): HTMLButtonElement {
  const button = Array.from(container.querySelectorAll("button")).find(
    (item) => item.textContent?.replace(/\s+/g, " ").trim() === name,
  );
  if (!(button instanceof HTMLButtonElement)) {
    throw new Error(`Button not found: ${name}`);
  }
  return button;
}

describe("sign-in UI", () => {
  beforeEach(() => {
    (globalThis as ReactActGlobal).IS_REACT_ACT_ENVIRONMENT = true;
    signInSocialMock.mockReset();
    container = document.createElement("div");
    document.body.append(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => {
      root.unmount();
    });
    container.remove();
    vi.restoreAllMocks();
  });

  it("renders the Figma Make Google sign-in card", () => {
    act(() => {
      root.render(createElement(SignInScreen, { errorMessage: null }));
    });

    expect(container.textContent).toContain("Welcome to SkillLayer");
    expect(container.textContent).toContain("Sign in to manage your AI agent skills, sources, and review workflows.");
    expect(buttonByName("Continue with Google").disabled).toBe(false);
    expect(container.textContent).toContain("Secure sign-in");
    expect(container.textContent).toContain("SkillLayer's Terms of Service and Privacy Policy.");
  });

  it("starts Google OAuth through Neon Auth", async () => {
    signInSocialMock.mockResolvedValue({ data: null, error: null });
    act(() => {
      root.render(createElement(SignInScreen, { errorMessage: null }));
    });

    await act(async () => {
      buttonByName("Continue with Google").click();
    });

    expect(signInSocialMock).toHaveBeenCalledWith({
      provider: "google",
      callbackURL: "/",
    });
  });
});
