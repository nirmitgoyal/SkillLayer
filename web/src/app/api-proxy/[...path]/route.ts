import { proxyApiRequest } from "@/app/api/proxyRequest";
import { NextRequest } from "next/server";

type RouteProps = {
  params: Promise<{ path: string[] }>;
};

async function handleRequest(request: NextRequest, props: RouteProps) {
  const params = await props.params;
  return proxyApiRequest(request, params.path);
}

export const GET = handleRequest;
export const POST = handleRequest;
export const PUT = handleRequest;
export const PATCH = handleRequest;
export const DELETE = handleRequest;
export const HEAD = handleRequest;
export const OPTIONS = handleRequest;
