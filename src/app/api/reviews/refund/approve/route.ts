import { rejectUnauthorizedApiRequest } from "@/lib/auth/api-route";
import { SkillLayerError } from "@/lib/domain/errors";
import { approveRefundSkill } from "@/lib/runtime/demo-state";
import { errorToResponse } from "@/lib/runtime/http";

export async function POST(request: Request): Promise<Response> {
  try {
    const authResponse = await rejectUnauthorizedApiRequest(request);
    if (authResponse) {
      return authResponse;
    }
    const version = await approveRefundSkill();
    return Response.json({
      message: "Approved skill v1 is now available to agents.",
      skill: {
        id: version.skillId,
        version: version.version,
        status: version.status,
      },
    });
  } catch (error) {
    if (error instanceof SkillLayerError) {
      return errorToResponse(error);
    }
    return Response.json(
      {
        error: error instanceof Error ? error.message : "Approval failed.",
      },
      { status: 409 },
    );
  }
}
