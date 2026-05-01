import { rejectUnauthorizedApiRequest } from "@/lib/auth/api-route";
import { resolveRefundReviewConflict } from "@/lib/runtime/demo-state";
import { errorToResponse } from "@/lib/runtime/http";

export async function POST(request: Request): Promise<Response> {
  try {
    const authResponse = await rejectUnauthorizedApiRequest(request);
    if (authResponse) {
      return authResponse;
    }
    const body = (await request.json()) as { resolution?: string };
    if (body.resolution !== "keep_doc_rule") {
      return Response.json(
        { error: "Only keep_doc_rule is supported for the MVP refund conflict." },
        { status: 400 },
      );
    }
    return Response.json({ item: resolveRefundReviewConflict() });
  } catch (error) {
    return errorToResponse(error);
  }
}
