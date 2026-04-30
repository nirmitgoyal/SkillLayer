import { loadOperationalRuntimeConfig } from "@/lib/runtime/config";
import { errorToResponse } from "@/lib/runtime/http";
import { createOperationalRepository } from "@/lib/runtime/repository";
import type { SkillLayerRepository } from "@/lib/storage/repository";

interface SourcesHandlerArgs {
  repository: SkillLayerRepository;
}

export async function GET(): Promise<Response> {
  try {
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
