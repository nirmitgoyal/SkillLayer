import { test, expect } from "@tests/e2e/chat/fixtures";

type AccessibilityNode = {
  role?: string;
  name?: string;
  children?: AccessibilityNode[];
};

function collectUnnamedButtons(
  node: AccessibilityNode | null,
  path: string[] = []
): string[] {
  if (!node) return [];

  const current = `${node.role ?? "unknown"}${node.name ? `:${node.name}` : ""}`;
  const nextPath = [...path, current];
  const matches =
    node.role === "button" && !node.name ? [nextPath.join(" > ")] : [];

  return [
    ...matches,
    ...(node.children ?? []).flatMap((child) =>
      collectUnnamedButtons(child, nextPath)
    ),
  ];
}

test("app shell and composer icon-only buttons have accessible names", async ({
  chatPage,
}) => {
  await chatPage.goto();

  const snapshot = (await chatPage.page.accessibility.snapshot({
    interestingOnly: false,
  })) as AccessibilityNode | null;
  const unnamedButtons = collectUnnamedButtons(snapshot);

  expect(unnamedButtons).toEqual([]);
  await expect(
    chatPage.page.getByRole("button", { name: "Close Sidebar" })
  ).toBeVisible();
  await expect(
    chatPage.page.getByRole("button", { name: "Attach Files" })
  ).toBeVisible();
  await expect(
    chatPage.page.getByRole("button", { name: "Manage Actions" })
  ).toBeVisible();
  await expect(
    chatPage.page.getByRole("button", { name: "Send message" })
  ).toBeVisible();
});
