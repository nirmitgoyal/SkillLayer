import { runIncrementalSync } from "@/lib/runtime/demo-state";

export async function POST(_request: Request): Promise<Response> {
  return Response.json({ job: runIncrementalSync() });
}
