import type { FetchError } from "@/lib/fetcher";
import { deleteTrustPacketSkill } from "@/lib/trustPacket/svc";

describe("deleteTrustPacketSkill", () => {
  afterEach(() => {
    jest.restoreAllMocks();
  });

  it("wraps network failures in FetchError", async () => {
    jest
      .spyOn(global, "fetch")
      .mockRejectedValue(new TypeError("network down"));

    await expect(
      deleteTrustPacketSkill("refund_eligibility")
    ).rejects.toMatchObject({
      status: 0,
      info: {
        message: "network down",
        name: "TypeError",
      },
    } satisfies Partial<FetchError>);
  });
});
