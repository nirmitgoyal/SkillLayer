import { accessSync } from "node:fs";
import { describe, expect, it } from "vitest";

describe("read-model scaffold", () => {
  it("keeps a read-model test target available for unit scripts", () => {
    expect(() => accessSync("packages/contracts/tsconfig.json")).not.toThrow();
  });
});
