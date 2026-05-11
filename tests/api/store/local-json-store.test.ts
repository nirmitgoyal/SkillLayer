import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { createLocalJsonStore, resetLocalJsonStore } from "../../../apps/api/src/store/local-json-store.js";

describe("local JSON review store", () => {
  let root: string;

  beforeEach(async () => {
    root = await mkdtemp(join(tmpdir(), "skilllayer-store-"));
  });

  afterEach(async () => {
    await rm(root, { recursive: true, force: true });
  });

  it("reset seeds deterministic synthetic users, roles, package, and initial version", async () => {
    const store = createLocalJsonStore({ root });

    await resetLocalJsonStore(store);

    expect((await store.listUsers()).map((user) => user.email).sort()).toEqual([
      "admin@skilllayer.local",
      "dev@skilllayer.local",
      "manager@skilllayer.local"
    ]);

    const reviews = await store.listReviews("org.synthetic");
    expect(reviews).toHaveLength(1);
    expect(reviews[0]?.state).toBe("updated");
    expect(reviews[0]?.currentVersionId).toBeTruthy();
  });

  it("rejects duplicate review IDs inside one org", async () => {
    const store = createLocalJsonStore({ root });

    await resetLocalJsonStore(store);
    const review = (await store.listReviews("org.synthetic"))[0];

    expect(review).toBeDefined();
    await expect(store.insertReviewPackage(review!)).rejects.toThrow("Duplicate review_id");
  });

  it("keeps draft versions immutable after insertion", async () => {
    const store = createLocalJsonStore({ root });

    await resetLocalJsonStore(store);
    const review = (await store.listReviews("org.synthetic"))[0];
    expect(review?.currentVersionId).toBeTruthy();

    const version = await store.getVersion(review!.currentVersionId);
    expect(version).toBeDefined();

    await expect(store.updateVersion(version!.id, { ...version!, versionNumber: 99 })).rejects.toThrow(
      "Review versions are immutable"
    );
  });
});
