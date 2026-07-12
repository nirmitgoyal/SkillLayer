import { expect, test, type Page } from "@playwright/test";

import {
  DRAFT_PROJECTION_RESPONSE,
  GITHUB_UNAVAILABLE_PROJECTION_RESPONSE,
  mockTrustPacketApi,
  PERMISSION_DENIED_PROJECTION_RESPONSE,
  PILOT_READY_PROJECTION_RESPONSE,
  SEND_DISCOUNT_ELIGIBLE_PROJECTION_RESPONSE,
  SEND_DISCOUNT_LOCKED_PROJECTION_RESPONSE,
  STALE_PROJECTION_RESPONSE,
  UNSAFE_PR_PROJECTION_RESPONSE,
  VALIDATION_FAILED_PROJECTION_RESPONSE,
} from "@tests/e2e/fixtures/trustPacket";
import { ReadinessStatus } from "@/lib/trustPacket/types";

test.use({ storageState: "admin_auth.json" });
test.describe.configure({ mode: "parallel" });

async function expectNoPageHorizontalOverflow(page: Page): Promise<void> {
  const overflow = await page.evaluate(() => ({
    clientWidth: document.documentElement.clientWidth,
    scrollWidth: document.documentElement.scrollWidth,
  }));

  expect(overflow.scrollWidth).toBeLessThanOrEqual(overflow.clientWidth + 1);
}

test("Skills index shows only refund_eligibility with secondary search", async ({
  page,
}) => {
  await mockTrustPacketApi(page);

  await page.goto("/app/skills");

  await expect(page.getByRole("heading", { name: "Skills" })).toBeVisible();

  const skillLink = page.getByRole("link", { name: "/refund_eligibility" });
  await expect(skillLink).toBeVisible();
  await expect(skillLink).toHaveAttribute(
    "href",
    "/app/skills/refund_eligibility?source_bundle_hash=sha256%3A" +
      "6154ba14aaf4daed2c40e0d8a1f040efe83cb107fda495d23c6defb1df6131fe" +
      "&run_id=22222222-2222-4222-8222-222222222222"
  );
  await expect(page.getByText("Ready", { exact: true })).toBeVisible();
  await expect(page.getByText("PR #17 linked", { exact: true })).toBeVisible();
  await expect(
    page.getByText("sha256:6154ba14", { exact: true })
  ).toBeVisible();
  await expect(page.getByText("22222222", { exact: true })).toBeVisible();
  await expect(page.getByText("Last refreshed May 19, 2026")).toBeVisible();
  await expect(page.getByRole("button", { name: /filter/i })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /sort/i })).toHaveCount(0);

  const search = page.getByPlaceholder("Search skills...");
  await expect(search).toBeVisible();
  await search.fill("chargeback");

  await expect(
    page.getByRole("heading", { name: "No matching skills" })
  ).toBeVisible();
  await expect(skillLink).toBeHidden();

  await page.getByRole("button", { name: "Clear search" }).click();

  await expect(skillLink).toBeVisible();
});

test("Skill detail shows status, skill link, and directory overview", async ({
  page,
}) => {
  await mockTrustPacketApi(page);

  await page.goto("/app/skills/refund_eligibility");

  await expect(
    page.getByRole("heading", { name: "/refund_eligibility" })
  ).toBeVisible();
  await expect(
    page.getByText(
      "Decide whether a Swish customer is eligible, ineligible, or needs escalation for a refund request."
    )
  ).toBeVisible();
  await expect(
    page.getByText(
      "Read-only trust-packet projection. GitHub remains the approval source of truth."
    )
  ).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Status" })).toBeVisible();
  await expect(page.getByText("Ready", { exact: true })).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Directory overview" })
  ).toBeVisible();
  await expect(page.getByText("SKILL.md", { exact: true })).toBeVisible();
  await expect(
    page.getByText("runtimes/elevenlabs.md", { exact: true })
  ).toBeVisible();
  await expect(
    page.getByText("tests/test_refund_eligibility.py", { exact: true })
  ).toBeVisible();
  await expect(page.getByText("Source snapshot", { exact: true })).toHaveCount(
    0
  );
  await expect(page.getByText("Review blockers", { exact: true })).toHaveCount(
    0
  );
  await expect(page.getByText("Runtime locked", { exact: true })).toHaveCount(
    0
  );
  await expect(
    page.getByRole("heading", { name: "Skill behavior" })
  ).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Review matrix" })).toHaveCount(
    0
  );

  const skillPagePromise = page.waitForEvent("popup");
  await page.getByRole("link", { name: "View skill" }).click();
  const skillPage = await skillPagePromise;

  await expect(skillPage).toHaveURL(
    "https://github.com/swish/agent-skills/tree/main/refund_eligibility"
  );
});

test("Skill detail mobile viewport shows directory overview without horizontal page overflow", async ({
  page,
}) => {
  await page.setViewportSize({ width: 375, height: 667 });
  await mockTrustPacketApi(page);

  await page.goto("/app/skills/refund_eligibility");

  const heading = page.getByRole("heading", { name: "/refund_eligibility" });
  const directoryOverview = page.getByRole("region", {
    name: "Directory overview",
  });

  await expect(heading).toBeVisible();
  await expect(directoryOverview).toBeVisible();
  await expectNoPageHorizontalOverflow(page);
});

test("Skill detail hides the skill link while the skill is not ready", async ({
  page,
}) => {
  await mockTrustPacketApi(page, UNSAFE_PR_PROJECTION_RESPONSE);

  await page.goto("/app/skills/refund_eligibility");

  await expect(page.getByText("Blocked", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "View skill" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Open PR" })).toHaveCount(0);
});

const projectionStateCases = [
  {
    name: "blocked",
    response: UNSAFE_PR_PROJECTION_RESPONSE,
    heading: "Blocked",
  },
  {
    name: "permission denied",
    response: PERMISSION_DENIED_PROJECTION_RESPONSE,
    heading: "Permission denied",
  },
  {
    name: "validation failed",
    response: VALIDATION_FAILED_PROJECTION_RESPONSE,
    heading: "Validation failed",
  },
  {
    name: "stale",
    response: STALE_PROJECTION_RESPONSE,
    heading: "Stale",
  },
  {
    name: "draft",
    response: DRAFT_PROJECTION_RESPONSE,
    heading: "Draft",
  },
  {
    name: "github unavailable",
    response: GITHUB_UNAVAILABLE_PROJECTION_RESPONSE,
    heading: "Stale",
  },
];

for (const stateCase of projectionStateCases) {
  test(`Skill detail shows dominant ${stateCase.name} projection state`, async ({
    page,
  }) => {
    await mockTrustPacketApi(page, stateCase.response);

    await page.goto("/app/skills/refund_eligibility");

    await expect(page.getByRole("heading", { name: "Status" })).toBeVisible();
    await expect(
      page.getByText(stateCase.heading, { exact: true }).first()
    ).toBeVisible();
    await expect(page.getByRole("link", { name: "View skill" })).toHaveCount(0);
  });
}

test("Detail page keeps keyboard focus visible through directory and skill link", async ({
  page,
}) => {
  await mockTrustPacketApi(page);

  await page.goto("/app/skills/refund_eligibility");

  await expect(
    page.getByRole("region", { name: "Directory overview" })
  ).toBeVisible();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");

  await expect(page.locator(":focus")).toBeVisible();
  await expect(page.getByRole("link", { name: "View skill" })).toBeVisible();
});

test("Final pilot reviewer flow shows compact ready state and directory overview", async ({
  page,
}) => {
  await mockTrustPacketApi(page, PILOT_READY_PROJECTION_RESPONSE);

  await page.goto("/app/skills/refund_eligibility");

  await expect(page.getByRole("heading", { name: "Status" })).toBeVisible();
  await expect(page.getByText("Ready", { exact: true })).toBeVisible();
  await expect(
    page.getByText(
      "Decide whether a Swish customer is eligible, ineligible, or needs escalation for a refund request."
    )
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Directory overview" })
  ).toBeVisible();
  await expect(page.getByText("PR head", { exact: true })).toHaveCount(0);
  await expect(page.getByText("Validated head", { exact: true })).toHaveCount(
    0
  );
  await expect(page.getByText("Check status", { exact: true })).toHaveCount(0);
  await expect(page.getByText("Install target", { exact: true })).toHaveCount(
    0
  );
  await expect(page.getByRole("link", { name: "View skill" })).toBeEnabled();
  await expect(page.getByRole("button", { name: /approve/i })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /reject/i })).toHaveCount(0);
  await expectNoPageHorizontalOverflow(page);
});

test("send_discount_offer detail hides runtime internals before reviewed import", async ({
  page,
}) => {
  await mockTrustPacketApi(
    page,
    SEND_DISCOUNT_LOCKED_PROJECTION_RESPONSE,
    {
      skills: [
        {
          skill_slug: "send_discount_offer",
          source_bundle_hash:
            "sha256:8888888888888888888888888888888888888888888888888888888888888888",
          run_id: "22222222-2222-4222-8222-222222222222",
          readiness: ReadinessStatus.READY,
          pr_url: "https://github.com/parthgupta812/Skills/pull/21",
          last_refreshed_at: "2026-05-19T12:00:00Z",
          stale_after: "2026-05-19T12:01:00Z",
          blocker_count: 0,
          ui_copy: "Trust packet is ready for review",
        },
      ],
    },
    "send_discount_offer"
  );

  await page.goto("/app/skills/send_discount_offer");

  await expect(
    page.getByRole("heading", { name: "/send_discount_offer" })
  ).toBeVisible();
  await expect(page.getByText("Runtime locked")).toHaveCount(0);
  await expect(
    page.getByText(
      "WhatsApp import/use remains locked until reviewed/import verification passes."
    )
  ).toHaveCount(0);
  await expect(page.getByText("runtimes/whatsapp.md")).toBeVisible();
  await expect(page.getByText("Install target", { exact: true })).toHaveCount(
    0
  );
  await expect(page.getByRole("button", { name: /import/i })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /activate/i })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /run/i })).toHaveCount(0);
  await expectNoPageHorizontalOverflow(page);
});

test("send_discount_offer detail hides reviewed import eligibility controls", async ({
  page,
}) => {
  await mockTrustPacketApi(
    page,
    SEND_DISCOUNT_ELIGIBLE_PROJECTION_RESPONSE,
    {
      skills: [
        {
          skill_slug: "send_discount_offer",
          source_bundle_hash:
            "sha256:8888888888888888888888888888888888888888888888888888888888888888",
          run_id: "22222222-2222-4222-8222-222222222222",
          readiness: ReadinessStatus.READY,
          pr_url: "https://github.com/parthgupta812/Skills/pull/21",
          last_refreshed_at: "2026-05-19T12:00:00Z",
          stale_after: "2026-05-19T12:01:00Z",
          blocker_count: 0,
          ui_copy: "Trust packet is ready for review",
        },
      ],
    },
    "send_discount_offer"
  );

  await page.goto(
    "/app/skills/send_discount_offer?source_bundle_hash=sha256:8888888888888888888888888888888888888888888888888888888888888888&run_id=22222222-2222-4222-8222-222222222222"
  );

  await expect(page.getByText("Reviewed/import eligible")).toHaveCount(0);
  await expect(
    page.getByText("this read-only projection still does not install")
  ).toHaveCount(0);
  await expect(page.getByRole("link", { name: "View skill" })).toBeVisible();
  await expect(page.getByRole("button", { name: /import/i })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /activate/i })).toHaveCount(0);
  await expectNoPageHorizontalOverflow(page);
});
