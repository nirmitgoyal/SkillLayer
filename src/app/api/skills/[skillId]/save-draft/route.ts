import { rejectUnauthorizedApiRequest } from "@/lib/auth/api-route";
import { ValidationFailureError } from "@/lib/domain/errors";
import { loadOperationalRuntimeConfig } from "@/lib/runtime/config";
import { errorToResponse } from "@/lib/runtime/http";
import { createOperationalRepository } from "@/lib/runtime/repository";
import { saveSkillDraft } from "@/lib/skills/registry";
import type { SkillLayerRepository } from "@/lib/storage/repository";

interface RouteContext {
  params: Promise<{
    skillId: string;
  }>;
}

interface SaveDraftHandlerArgs {
  repository: SkillLayerRepository;
}

function optionalString(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

function requestBodyRecord(value: unknown): Record<string, unknown> {
  if (typeof value === "object" && value !== null && !Array.isArray(value)) {
    return value as Record<string, unknown>;
  }
  throw new ValidationFailureError("Save draft request body must be an object", {
    bodyType: typeof value,
  });
}

export async function POST(request: Request, context: RouteContext): Promise<Response> {
  try {
    const authResponse = await rejectUnauthorizedApiRequest(request);
    if (authResponse) {
      return authResponse;
    }
    const config = loadOperationalRuntimeConfig(process.env);
    return await handleSaveDraftPOST(request, context, {
      repository: createOperationalRepository(config),
    });
  } catch (error) {
    return errorToResponse(error);
  }
}

export async function handleSaveDraftPOST(
  request: Request,
  context: RouteContext,
  args: SaveDraftHandlerArgs,
): Promise<Response> {
  const params = await context.params;
  const body = requestBodyRecord(await request.json());
  const yaml = optionalString(body.yaml);
  if (!yaml) {
    throw new ValidationFailureError("Skill YAML is required to save a draft", {
      skillId: params.skillId,
    });
  }
  const skill = await saveSkillDraft(args.repository, {
    skillId: params.skillId,
    yaml,
    title: optionalString(body.title),
    owner: optionalString(body.owner),
    domain: optionalString(body.domain),
    ownerId: null,
  });
  return Response.json({
    skill,
    retrievable: false,
  });
}
