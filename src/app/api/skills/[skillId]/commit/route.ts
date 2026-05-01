import { rejectUnauthorizedApiRequest } from "@/lib/auth/api-route";
import { ValidationFailureError } from "@/lib/domain/errors";
import { loadOperationalRuntimeConfig } from "@/lib/runtime/config";
import { errorToResponse } from "@/lib/runtime/http";
import { createOperationalRepository } from "@/lib/runtime/repository";
import { commitSkillDraft } from "@/lib/skills/registry";
import type { SkillLayerRepository } from "@/lib/storage/repository";

interface RouteContext {
  params: Promise<{
    skillId: string;
  }>;
}

interface CommitHandlerArgs {
  now: () => Date;
  repository: SkillLayerRepository;
}

function optionalString(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

function requestBodyRecord(value: unknown): Record<string, unknown> {
  if (typeof value === "object" && value !== null && !Array.isArray(value)) {
    return value as Record<string, unknown>;
  }
  throw new ValidationFailureError("Commit request body must be an object", {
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
    return await handleCommitPOST(request, context, {
      now: () => new Date(),
      repository: createOperationalRepository(config),
    });
  } catch (error) {
    return errorToResponse(error);
  }
}

export async function handleCommitPOST(
  request: Request,
  context: RouteContext,
  args: CommitHandlerArgs,
): Promise<Response> {
  const params = await context.params;
  const body = requestBodyRecord(await request.json());
  const skill = await commitSkillDraft(args.repository, {
    skillId: params.skillId,
    title: optionalString(body.title),
    owner: optionalString(body.owner),
    domain: optionalString(body.domain),
    now: args.now,
  });
  return Response.json({
    skill,
    retrievable: true,
  });
}
