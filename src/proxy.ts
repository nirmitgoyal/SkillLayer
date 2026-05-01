import { NextResponse, type NextRequest } from "next/server";
import { auth } from "@/lib/auth/server";
import {
  E2E_AUTH_COOKIE_NAME,
  E2E_AUTH_QUERY_PARAM,
  E2E_AUTH_REQUEST_HEADER,
  E2E_AUTH_USER_HEADER,
  e2eAuthEmailForRequest,
} from "@/lib/auth/e2e";

const neonAuthProxy = auth.middleware({
  loginUrl: "/auth/sign-in",
});

export default function proxy(request: NextRequest): Promise<NextResponse<unknown>> | NextResponse<unknown> {
  const e2eSignal =
    request.nextUrl.searchParams.get(E2E_AUTH_QUERY_PARAM) ??
    request.cookies.get(E2E_AUTH_COOKIE_NAME)?.value ??
    request.headers.get(E2E_AUTH_REQUEST_HEADER);
  const e2eEmail = e2eAuthEmailForRequest(process.env, e2eSignal);
  if (e2eEmail) {
    const requestHeaders = new Headers(request.headers);
    requestHeaders.set(E2E_AUTH_USER_HEADER, e2eEmail);
    const response = NextResponse.next({ request: { headers: requestHeaders } });
    response.cookies.set(E2E_AUTH_COOKIE_NAME, "1", {
      httpOnly: true,
      path: "/",
      sameSite: "lax",
    });
    return response;
  }
  return neonAuthProxy(request);
}

export const config = {
  matcher: ["/((?!auth/sign-in|api/auth|_next/static|_next/image|favicon.ico|.*\\..*).*)"],
};
