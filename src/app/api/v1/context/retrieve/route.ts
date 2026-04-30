import { retrieveContext } from "@/lib/retrieval/retrieve";
import { createDemoRepository } from "@/lib/storage/demo-repository";

export async function POST(request: Request): Promise<Response> {
  const body = (await request.json()) as unknown;
  const repository = createDemoRepository();
  const result = await retrieveContext(repository, body as never);
  return Response.json(result, { status: result.status === "matched" ? 200 : 403 });
}
