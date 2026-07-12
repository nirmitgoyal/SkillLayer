import "server-only";

import { getDomain } from "@/lib/redirectSS";
import { NextRequest, NextResponse } from "next/server";

export async function authErrorRedirect(
  request: NextRequest,
  response: Response,
  redirectStatus?: number
): Promise<NextResponse> {
  const errorUrl = new URL("/auth/error", getDomain(request));
  try {
    const body = await response.json();
    const detail = body?.detail;
    const errorCode = body?.error_code;
    if (typeof detail === "string" && detail) {
      errorUrl.searchParams.set("error", detail);
    }
    if (typeof errorCode === "string" && errorCode) {
      errorUrl.searchParams.set("error_code", errorCode);
    }
  } catch {
    // response may not be JSON
  }
  return NextResponse.redirect(errorUrl, redirectStatus);
}
