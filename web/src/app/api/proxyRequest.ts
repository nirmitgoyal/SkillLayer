import { INTERNAL_URL } from "@/lib/constants";
import { NextRequest, NextResponse } from "next/server";

export async function proxyApiRequest(request: NextRequest, path: string[]) {
  try {
    const backendUrl = new URL(`${INTERNAL_URL}/${path.join("/")}`);

    // Get the URL parameters from the request
    const urlParams = new URLSearchParams(request.url.split("?")[1]);

    // Append the URL parameters to the backend URL
    urlParams.forEach((value, key) => {
      backendUrl.searchParams.append(key, value);
    });

    // Build headers, optionally injecting debug auth cookie
    const headers = new Headers(request.headers);
    if (
      process.env.DEBUG_AUTH_COOKIE &&
      process.env.NODE_ENV === "development"
    ) {
      // Inject the debug auth cookie for local development against remote backend
      // Get from cloud site: DevTools -> Application -> Cookies -> fastapiusersauth
      const existingCookies = headers.get("cookie") || "";
      const debugCookie = `fastapiusersauth=${process.env.DEBUG_AUTH_COOKIE}`;
      headers.set(
        "cookie",
        existingCookies ? `${existingCookies}; ${debugCookie}` : debugCookie
      );
    }

    const response = await fetch(backendUrl, {
      method: request.method,
      headers: headers,
      body: request.body,
      signal: request.signal,
      redirect: "manual",
      // @ts-ignore
      duplex: "half",
    });

    const setCookies =
      // @ts-ignore - undici provides getSetCookie in Node.
      response.headers.getSetCookie?.() ??
      (response.headers.get("set-cookie")
        ? [response.headers.get("set-cookie")]
        : []);

    const responseHeaders = new Headers(response.headers);
    responseHeaders.delete("set-cookie");

    // Check if the response is a stream
    if (
      response.headers.get("Transfer-Encoding") === "chunked" ||
      response.headers.get("Content-Type")?.includes("stream")
    ) {
      // If it's a stream, create a TransformStream to pass the data through
      const { readable, writable } = new TransformStream();
      response.body?.pipeTo(writable);

      const proxyResponse = new NextResponse(readable, {
        status: response.status,
        headers: responseHeaders,
      });
      for (const cookie of setCookies) {
        if (cookie) {
          proxyResponse.headers.append("set-cookie", cookie);
        }
      }
      return proxyResponse;
    } else {
      const proxyResponse = new NextResponse(response.body, {
        status: response.status,
        headers: responseHeaders,
      });
      for (const cookie of setCookies) {
        if (cookie) {
          proxyResponse.headers.append("set-cookie", cookie);
        }
      }
      return proxyResponse;
    }
  } catch (error: unknown) {
    console.error("Proxy error:", error);
    return NextResponse.json(
      {
        message: "Proxy error",
        error:
          error instanceof Error ? error.message : "An unknown error occurred",
      },
      { status: 500 }
    );
  }
}
