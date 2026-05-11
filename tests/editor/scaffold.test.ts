import { accessSync } from "node:fs";
import { describe, expect, it } from "vitest";

describe("editor scaffold", () => {
  it("keeps an editor test target available for unit scripts", () => {
    expect(() => accessSync("apps/web/index.html")).not.toThrow();
  });
});
