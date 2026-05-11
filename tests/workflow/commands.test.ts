import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { createLocalJsonStore, resetLocalJsonStore } from "../../apps/api/src/store/local-json-store.js";
import { saveDraft, submitForManagerReview } from "../../apps/api/src/workflow/commands.js";

const devAuth = { userId: "user.dev", orgId: "org.synthetic", roles: ["dev" as const] };
const managerAuth = { userId: "user.manager", orgId: "org.synthetic", roles: ["manager" as const] };
const reviewId = "review.budget.2026-05-11";

describe("workflow commands", () => {
  let root: string;
  let store: ReturnType<typeof createLocalJsonStore>;

  beforeEach(async () => {
    root = await mkdtemp(join(tmpdir(), "skilllayer-workflow-"));
    store = createLocalJsonStore({ root });
    await resetLocalJsonStore(store);
  });

  afterEach(async () => {
    await rm(root, { recursive: true, force: true });
  });

  it("saveDraft saves an editable file as a new immutable draft version", async () => {
    const current = await store.getReviewWithCurrentVersion(devAuth.orgId, reviewId);
    expect(current?.version?.versionNumber).toBe(1);

    const result = await saveDraft(store, devAuth, {
      reviewId,
      file: "README.md",
      content: `${current!.version!.folderSnapshot["README.md"]}\nDraft note: validate the budget rule update.\n`
    });

    expect(result).toMatchObject({
      ok: true,
      value: {
        state: "dev_draft",
        versionNumber: 2
      },
      auditEvent: {
        action: "save_draft"
      }
    });

    if (!result.ok) {
      throw new Error(result.message);
    }

    const updated = await store.getReviewWithCurrentVersion(devAuth.orgId, reviewId);
    expect(updated?.review.state).toBe("dev_draft");
    expect(updated?.review.currentVersionId).toBe(result.value.versionId);
    expect(updated?.version?.versionNumber).toBe(2);
    expect(updated?.version?.folderSnapshot["README.md"]).toContain("Draft note");
    expect(updated?.version?.folderSnapshot["approval.md"]).toBe(current?.version?.folderSnapshot["approval.md"]);

    await expect(store.updateVersion(result.value.versionId, { ...updated!.version!, versionNumber: 99 })).rejects.toThrow(
      "Review versions are immutable"
    );
  });

  it("saveDraft rejects edits to approval.md", async () => {
    const result = await saveDraft(store, devAuth, {
      reviewId,
      file: "approval.md",
      content: "# Manually edited approval\n"
    });

    expect(result).toMatchObject({ ok: false, code: "Forbidden" });
  });

  it("submitForManagerReview blocks while validation or coverage blockers remain", async () => {
    const draftResult = await saveDraft(store, devAuth, {
      reviewId,
      file: "README.md",
      content: "# Draft with missing approval lock update\n"
    });
    expect(draftResult.ok).toBe(true);

    const result = await submitForManagerReview(store, devAuth, { reviewId });

    expect(result).toMatchObject({ ok: false, code: "SubmitBlocked" });
  });

  it("manager submit attempts are forbidden", async () => {
    const result = await submitForManagerReview(store, managerAuth, { reviewId });

    expect(result).toMatchObject({ ok: false, code: "Forbidden" });
  });
});
