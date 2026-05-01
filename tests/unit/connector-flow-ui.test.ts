// @vitest-environment jsdom

import { act, createElement } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SkillLayerApp } from "@/components/skilllayer/SkillLayerApp";
import type { AuthorizedSessionUser } from "@/lib/auth/authorization";

interface OpenedWindowRecord {
  features: string | undefined;
  target: string | undefined;
  window: Window;
}

type ReactActGlobal = typeof globalThis & {
  IS_REACT_ACT_ENVIRONMENT: boolean;
};

let container: HTMLDivElement;
let root: Root;

const testUser: AuthorizedSessionUser = {
  email: "support-ops@example.com",
  id: "user_support_ops_lead",
  image: null,
  initials: "SO",
  name: "Support Ops Lead",
};

function normalizedText(element: Element): string {
  return (element.textContent ?? "").replace(/\s+/g, " ").trim();
}

function findButton(name: string): HTMLButtonElement | null {
  const buttons = Array.from(container.querySelectorAll("button"));
  const button = buttons.find((item) => normalizedText(item) === name);
  if (!button) {
    return null;
  }
  if (!(button instanceof HTMLButtonElement)) {
    throw new Error(`Element with text ${name} is not a button.`);
  }
  return button;
}

function buttonByName(name: string): HTMLButtonElement {
  const button = findButton(name);
  if (!button) {
    throw new Error(`Button not found: ${name}`);
  }
  return button;
}

async function flushClientWork(): Promise<void> {
  await act(async () => {
    await new Promise<void>((resolve): void => {
      window.setTimeout(resolve, 0);
    });
  });
}

async function waitForButton(name: string): Promise<HTMLButtonElement> {
  for (let attempt = 0; attempt < 25; attempt += 1) {
    const button = findButton(name);
    if (button) {
      return button;
    }
    await flushClientWork();
  }
  throw new Error(`Button did not render: ${name}`);
}

function createAuthWindow(url: string | URL | undefined): Window {
  const location = {
    href: String(url ?? "about:blank"),
    assign(nextUrl: string | URL): void {
      location.href = String(nextUrl);
    },
  };
  return {
    close: vi.fn(),
    location,
    opener: window,
  } as unknown as Window;
}

describe("connector auth UI", () => {
  beforeEach(() => {
    (globalThis as ReactActGlobal).IS_REACT_ACT_ENVIRONMENT = true;
    container = document.createElement("div");
    document.body.append(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => {
      root.unmount();
    });
    container.remove();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("opens a fresh auth window before a re-connect start request resolves", async () => {
    let startRequested = false;
    let releaseStartResponse: () => void = () => {
      throw new Error("Connector start response was released before the request started.");
    };
    const startResponseReleased = new Promise<void>((resolve): void => {
      releaseStartResponse = resolve;
    });
    const openedWindows: OpenedWindowRecord[] = [];
    const fetchMock = vi.fn(
      async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
        const url = input instanceof URL ? input.toString() : String(input);
        if (url === "/api/sources") {
          return Response.json({
            sources: [
              {
                id: "src_slack_support",
                type: "slack",
                displayName: "Slack",
                status: "connected",
                scope: ["#support"],
                objectCount: 312,
                permissionsMode: "source_acl",
                lastSyncAt: "2026-04-29T09:42:00Z",
                rateLimitedUntil: null,
              },
            ],
          });
        }
        if (url === "/api/skills") {
          return Response.json({ skills: [] });
        }
        if (url === "/api/connectors/slack/start" && init?.method === "POST") {
          startRequested = true;
          await startResponseReleased;
          return Response.json({
            authorizationUrl: "https://auth.example/slack/oauth/start?state=state_slack_restart",
            sessionId: "session_slack_restart",
            state: "state_slack_restart",
          });
        }
        return new Response(`Unhandled request: ${url}`, { status: 500 });
      },
    );
    vi.stubGlobal("fetch", fetchMock);
    vi.spyOn(window, "open").mockImplementation(
      (url?: string | URL, target?: string, features?: string): Window | null => {
        const authWindow = createAuthWindow(url);
        openedWindows.push({
          features,
          target,
          window: authWindow,
        });
        return authWindow;
      },
    );

    await act(async () => {
      root.render(createElement(SkillLayerApp, { user: testUser }));
    });
    await flushClientWork();

    const currentWorkspace = container.querySelector('[aria-label="Current workspace"]');
    expect(currentWorkspace).toBeInstanceOf(HTMLDivElement);
    expect(normalizedText(currentWorkspace as HTMLDivElement)).toBe("Pilot Workspace 1");
    expect(container.querySelector('select[aria-label="Workspace"]')).toBeNull();

    await act(async () => {
      buttonByName("Sources").click();
    });
    const reconnectButton = await waitForButton("Re-connect");

    await act(async () => {
      reconnectButton.click();
    });

    expect(startRequested).toBe(true);
    expect(openedWindows).toHaveLength(1);
    expect(openedWindows[0]?.window.location.href).toBe("about:blank");

    releaseStartResponse();
    await waitForButton("Check Slack");

    expect(openedWindows[0]?.target).toBe("_blank");
    expect(openedWindows[0]?.window.location.href).toBe(
      "https://auth.example/slack/oauth/start?state=state_slack_restart",
    );
  });
});
