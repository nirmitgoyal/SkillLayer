import { expect, test } from "@playwright/test";

test.use({ storageState: "admin_auth.json" });

const EXPECTED_ADMIN_HREFS = [
  "/admin/configuration/language-models",
  "/admin/configuration/chat-preferences",
  "/admin/indexing/status",
  "/admin/add-connector",
  "/admin/configuration/index-settings",
  "/admin/users",
];

const HIDDEN_LABELS = [
  "Web Search",
  "Image Generation",
  "Voice",
  "Code Interpreter",
  "Custom Analytics",
  "Upgrade Plan",
  "Agents",
  "MCP Actions",
  "OpenAPI Actions",
  "Document Sets",
  "Document Index Migration",
  "Service Accounts",
  "Slack Integration",
  "Discord Integration",
  "Hook Extensions",
  "Groups",
  "SCIM",
  "Plans & Billing",
  "Spending Limits",
  "Appearance & Theming",
  "Usage Statistics",
  "Query History",
];

type SidebarMapResult = {
  hrefs: string[];
  sections: string[];
  sectionByHref: Record<string, string | null>;
};

test("admin sidebar shows only restricted links and preserves expected section mapping", async ({
  page,
}) => {
  await page.goto("/admin/configuration/language-models");
  await page.waitForLoadState("networkidle");

  const sidebar = page.locator('[class*="group/SidebarWrapper"]');
  await expect(sidebar).toBeVisible();

  const sidebarData = await sidebar.evaluate((node): SidebarMapResult => {
    const root = node as HTMLElement;
    const headingNames = new Set([
      "Agents & Actions",
      "Documents & Knowledge",
      "Permissions",
    ]);
    const normalize = (text: string) => text.replace(/\s+/g, " ").trim();
    const links = Array.from(
      root.querySelectorAll<HTMLAnchorElement>('a[href^="/admin/"]')
    );
    const hrefs = links
      .map((link) => link.getAttribute("href"))
      .filter((href): href is string => Boolean(href));

    const sectionByHref: Record<string, string | null> = {};
    const sections: string[] = [];
    let currentSection: string | null = null;

    const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT);
    while (walker.nextNode()) {
      const current = walker.currentNode as HTMLElement;

      if (current.tagName === "A") {
        const href = current.getAttribute("href");
        if (href?.startsWith("/admin/")) {
          sectionByHref[href] = currentSection;
        }
        continue;
      }

      const text = normalize(current.textContent ?? "");
      if (headingNames.has(text)) {
        currentSection = text;
        if (sections[sections.length - 1] !== text) {
          sections.push(text);
        }
      }
    }

    return { hrefs, sections, sectionByHref };
  });

  expect(sidebarData.hrefs).toHaveLength(EXPECTED_ADMIN_HREFS.length);
  expect(sidebarData.hrefs).toEqual(EXPECTED_ADMIN_HREFS);

  for (const label of HIDDEN_LABELS) {
    await expect(sidebar.getByText(label, { exact: true })).toHaveCount(0);
  }

  expect(sidebarData.sections).toEqual([
    "Documents & Knowledge",
    "Permissions",
  ]);

  const sectionMap = sidebarData.sectionByHref;

  expect(
    sectionMap["/admin/configuration/language-models"] === null ||
      sectionMap["/admin/configuration/language-models"] === ""
  ).toBeTruthy();
  expect(
    sectionMap["/admin/configuration/chat-preferences"] === null ||
      sectionMap["/admin/configuration/chat-preferences"] === ""
  ).toBeTruthy();

  expect(sectionMap["/admin/indexing/status"]).toBe("Documents & Knowledge");
  expect(sectionMap["/admin/add-connector"]).toBe("Documents & Knowledge");
  expect(sectionMap["/admin/configuration/index-settings"]).toBe(
    "Documents & Knowledge"
  );
  expect(sectionMap["/admin/users"]).toBe("Permissions");

  await expect(
    sidebar.getByText("Users & Requests", { exact: true })
  ).toBeVisible();
  await expect(sidebar.locator('a[href="/admin/users"]')).toHaveAttribute(
    "aria-label",
    "Users & Requests"
  );
});

test("admin agents route remains directly accessible without redirect or authorization block", async ({
  page,
}) => {
  const response = await page.goto("/admin/agents");
  expect(
    response?.ok(),
    "Expected /admin/agents request to succeed"
  ).toBeTruthy();
  await page.waitForLoadState("networkidle");

  await expect(page).toHaveURL(/\/admin\/agents(?:\?|$)/);
  await expect(page).not.toHaveURL(/\/(login|auth|unauthorized|forbidden)/);
  await expect(page.locator('[aria-label="admin-page-title"]')).toContainText(
    "Agents"
  );
});
