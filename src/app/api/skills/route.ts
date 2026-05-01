import { rejectUnauthorizedApiRequest } from "@/lib/auth/api-route";
import { loadOperationalRuntimeConfig } from "@/lib/runtime/config";
import { errorToResponse } from "@/lib/runtime/http";
import { createOperationalRepository } from "@/lib/runtime/repository";
import { listSkillRegistryRows } from "@/lib/skills/registry";
import type { SkillLayerRepository } from "@/lib/storage/repository";

interface SkillsHandlerArgs {
  repository: SkillLayerRepository;
}

export async function GET(request: Request): Promise<Response> {
  try {
    const authResponse = await rejectUnauthorizedApiRequest(request);
    if (authResponse) {
      return authResponse;
    }
    const config = loadOperationalRuntimeConfig(process.env);
    return await handleSkillsGET({
      repository: createOperationalRepository(config),
    });
  } catch (error) {
    return errorToResponse(error);
  }
}

export async function handleSkillsGET(args: SkillsHandlerArgs): Promise<Response> {
  const skills = await listSkillRegistryRows(args.repository);
  return Response.json({ skills });
}
