import { approveRefundSkill } from "@/lib/runtime/demo-state";

export async function POST(_request: Request): Promise<Response> {
  try {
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
    return Response.json(
      {
        error: error instanceof Error ? error.message : "Approval failed.",
      },
      { status: 409 },
    );
  }
}
