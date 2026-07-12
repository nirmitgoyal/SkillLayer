/**
 * Tests for errorHandlingFetcher — the shared SWR fetcher.
 *
 * Regression focus: a backend that answers an HTTP error (or even a 2xx) with a
 * non-JSON body — e.g. a 503 HTML proxy page during a no-preboot redeploy window
 * — must NOT leak a raw `SyntaxError: Unexpected token '<', "<!DOCTYPE "...`.
 * It must surface as a status-carrying FetchError so SWR's auth-retry guard and
 * downstream banners (trustPacketErrorDetail) still work.
 *
 * NOTE: assertions duck-type `.status` / `.message` rather than `instanceof
 * FetchError`. ts-jest transpiles the Error subclasses such that `instanceof`
 * is unreliable across the realm boundary — the same reason the production code
 * (SkilllayerFloor, skipRetryOnAuthError) reads `.status` instead of
 * `instanceof FetchError`.
 */

import { errorHandlingFetcher } from "./fetcher";
import { trustPacketErrorDetail } from "@/lib/trustPacket/errors";

const HTML_503_BODY =
  "<!DOCTYPE html><html><head><title>Application Error</title></head>" +
  "<body><p>An error occurred in the application...</p></body></html>";

function mockFetchResponse(init: {
  status: number;
  ok: boolean;
  body: string;
}): Response {
  return {
    status: init.status,
    ok: init.ok,
    text: async () => init.body,
    json: async () => JSON.parse(init.body),
  } as Response;
}

// What the fetcher's FetchError/RedirectError carry — the shape SWR consumers
// (SkilllayerFloor, skipRetryOnAuthError, trustPacketErrorDetail) actually read.
type CaughtError = Error & { status?: number; info?: unknown };

describe("errorHandlingFetcher", () => {
  let fetchSpy: jest.SpyInstance;

  beforeEach(() => {
    fetchSpy = jest.spyOn(global, "fetch");
  });

  afterEach(() => {
    fetchSpy.mockRestore();
  });

  test("503 with an HTML body throws a status-carrying error, not a SyntaxError", async () => {
    fetchSpy.mockResolvedValueOnce(
      mockFetchResponse({ status: 503, ok: false, body: HTML_503_BODY })
    );

    const err = (await errorHandlingFetcher(
      "/api/trust-packet/suggestions"
    ).catch((e) => e)) as CaughtError;

    expect(err).not.toBeInstanceOf(SyntaxError);
    expect(err.name).not.toBe("SyntaxError");
    expect(err.status).toBe(503);
    // The message is the clean default, never the raw "Unexpected token" parse error.
    expect(err.message).not.toMatch(/Unexpected token/);
  });

  test("the floor banner path renders a clean detail via trustPacketErrorDetail", async () => {
    fetchSpy.mockResolvedValueOnce(
      mockFetchResponse({ status: 503, ok: false, body: HTML_503_BODY })
    );

    const caught = (await errorHandlingFetcher(
      "/api/trust-packet/suggestions"
    ).catch((e) => e)) as CaughtError;

    // SkilllayerFloor derives composeError.message from trustPacketErrorDetail.
    const detail = trustPacketErrorDetail(
      caught,
      "Couldn't load grounding for this catalog."
    );
    expect(detail).not.toMatch(/Unexpected token/);
    expect(detail).not.toMatch(/<!DOCTYPE/);
    // recoverable derives from the carried status (503 is not 401/403 → retryable).
    expect(caught.status).toBe(503);
  });

  test("502/504 HTML bodies also produce a status-carrying error", async () => {
    for (const status of [502, 504]) {
      fetchSpy.mockResolvedValueOnce(
        mockFetchResponse({ status, ok: false, body: HTML_503_BODY })
      );
      const err = (await errorHandlingFetcher("/api/x").catch(
        (e) => e
      )) as CaughtError;
      expect(err.name).not.toBe("SyntaxError");
      expect(err.status).toBe(status);
      expect(err.message).not.toMatch(/Unexpected token/);
    }
  });

  test("403 with an HTML body throws a RedirectError(status=403), not a SyntaxError", async () => {
    fetchSpy.mockResolvedValueOnce(
      mockFetchResponse({ status: 403, ok: false, body: HTML_503_BODY })
    );

    const err = (await errorHandlingFetcher("/api/x").catch(
      (e) => e
    )) as CaughtError;
    expect(err).not.toBeInstanceOf(SyntaxError);
    expect(err.name).not.toBe("SyntaxError");
    expect(err.status).toBe(403);
    // RedirectError carries the auth-specific default message, not a parse error.
    expect(err.message).toMatch(/authentication/);
  });

  test("error JSON body is preserved as .info.detail for the banner", async () => {
    fetchSpy.mockResolvedValueOnce(
      mockFetchResponse({
        status: 500,
        ok: false,
        body: JSON.stringify({ detail: "Grounding worker is down" }),
      })
    );

    const err = (await errorHandlingFetcher("/api/x").catch(
      (e) => e
    )) as CaughtError;
    expect(err.status).toBe(500);
    expect(trustPacketErrorDetail(err)).toBe("Grounding worker is down");
  });

  test("a 2xx with a non-JSON body throws a clean error, not a SyntaxError", async () => {
    fetchSpy.mockResolvedValueOnce(
      mockFetchResponse({ status: 200, ok: true, body: HTML_503_BODY })
    );

    const err = (await errorHandlingFetcher("/api/x").catch(
      (e) => e
    )) as CaughtError;
    expect(err).not.toBeInstanceOf(SyntaxError);
    expect(err.name).not.toBe("SyntaxError");
    expect(err.status).toBe(200);
    expect(err.message).toBe("Service temporarily unavailable");
  });

  test("a valid JSON success body is returned parsed", async () => {
    fetchSpy.mockResolvedValueOnce(
      mockFetchResponse({
        status: 200,
        ok: true,
        body: JSON.stringify({ rows: [], catalog_version: "v1" }),
      })
    );

    const data = await errorHandlingFetcher<{ catalog_version: string }>(
      "/api/x"
    );
    expect(data.catalog_version).toBe("v1");
  });
});
