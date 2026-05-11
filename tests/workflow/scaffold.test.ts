import { accessSync } from "node:fs";
import { describe, expect, it } from "vitest";

describe("workflow scaffold", () => {
  it("keeps a workflow test target available for unit scripts", () => {
    expect(() => accessSync("DESIGN.md")).not.toThrow();
  });
});
