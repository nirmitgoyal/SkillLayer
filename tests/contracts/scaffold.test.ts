import { describe, expect, it } from "vitest";

import { contractsPackageName } from "../../packages/contracts/src/index.js";

describe("contracts scaffold", () => {
  it("exposes the contracts package boundary", () => {
    expect(contractsPackageName).toBe("@skilllayer/contracts");
  });
});
