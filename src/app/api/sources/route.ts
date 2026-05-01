import { rejectUnauthorizedApiRequest } from "@/lib/auth/api-route";
import { loadOperationalRuntimeConfig } from "@/lib/runtime/config";
import { errorToResponse } from "@/lib/runtime/http";
import { createOperationalRepository } from "@/lib/runtime/repository";
import type { SkillLayerRepository } from "@/lib/storage/repository";

interface SourcesHandlerArgs {
  repository: SkillLayerRepository;
}

export async function GET(request: Request): Promise<Response> {
  try {
    const authResponse = await rejectUnauthorizedApiRequest(request);
    if (authResponse) {
      return authResponse;
    }
    const config = loadOperationalRuntimeConfig(process.env);
    return await handleSourcesGET({
      repository: createOperationalRepository(config),
    });
  } catch (error) {
    return errorToResponse(error);
  }
}

export async function handleSourcesGET(args: SourcesHandlerArgs): Promise<Response> {
  const sources = await args.repository.listSources();
  return Response.json({ sources });
}
