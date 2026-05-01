import { rejectUnauthorizedApiRequest } from "@/lib/auth/api-route";
import { listReviewItems } from "@/lib/runtime/demo-state";
import { errorToResponse } from "@/lib/runtime/http";

export async function GET(request: Request): Promise<Response> {
  try {
    const authResponse = await rejectUnauthorizedApiRequest(request);
    if (authResponse) {
      return authResponse;
    }
    return Response.json({ items: listReviewItems() });
  } catch (error) {
    return errorToResponse(error);
  }
}
