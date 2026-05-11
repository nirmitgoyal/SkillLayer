import { accessSync } from "node:fs";
import { describe, expect, it } from "vitest";

describe("api scaffold", () => {
  it("keeps the API dev entrypoint available for api scripts", () => {
    expect(() => accessSync("apps/api/src/dev.ts")).not.toThrow();
  });
});
