import { rejectUnauthorizedApiRequest } from "@/lib/auth/api-route";
import { retrieveContext } from "@/lib/retrieval/retrieve";
import { loadOperationalRuntimeConfig } from "@/lib/runtime/config";
import { errorToResponse } from "@/lib/runtime/http";
import { createOperationalRepository } from "@/lib/runtime/repository";
import type { SkillLayerRepository } from "@/lib/storage/repository";

interface RetrieveHandlerArgs {
  repository: SkillLayerRepository;
}

export async function POST(request: Request): Promise<Response> {
  try {
    const authResponse = await rejectUnauthorizedApiRequest(request);
    if (authResponse) {
      return authResponse;
    }
    const config = loadOperationalRuntimeConfig(process.env);
    return await handleRetrieveContextPOST(request, {
      repository: createOperationalRepository(config),
    });
  } catch (error) {
    return errorToResponse(error);
  }
}

export async function handleRetrieveContextPOST(
  request: Request,
  args: RetrieveHandlerArgs,
): Promise<Response> {
  const body = (await request.json()) as unknown;
  const result = await retrieveContext(args.repository, body as never);
  return Response.json(result, { status: result.status === "matched" ? 200 : 403 });
}
