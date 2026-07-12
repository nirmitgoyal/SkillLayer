import { didConnectorCreationTimeout } from "./connectorCreationTimeout";

describe("didConnectorCreationTimeout", () => {
  it("treats completed connector creation as not timed out", () => {
    // Regression: ISSUE-003 - connector creation failures returned undefined
    // and crashed while checking timeout state.
    expect(didConnectorCreationTimeout(undefined)).toBe(false);
  });

  it("detects timeout marker results", () => {
    expect(didConnectorCreationTimeout({ isTimeout: true })).toBe(true);
  });
});
