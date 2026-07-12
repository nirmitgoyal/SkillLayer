import { suggestionsApiPath } from "@/lib/trustPacket/suggestionFloor.svc";

describe("suggestionsApiPath", () => {
  it("omits query when no business types (server falls back to persisted)", () => {
    expect(suggestionsApiPath([])).toBe("/api/trust-packet/suggestions");
  });

  it("appends one business_types param per selection", () => {
    expect(suggestionsApiPath(["ecommerce", "saas"])).toBe(
      "/api/trust-packet/suggestions?business_types=ecommerce&business_types=saas"
    );
  });
});
