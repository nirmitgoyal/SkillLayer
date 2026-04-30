import { resolveRefundReviewConflict } from "@/lib/runtime/demo-state";

export async function POST(request: Request): Promise<Response> {
  const body = (await request.json()) as { resolution?: string };
  if (body.resolution !== "keep_doc_rule") {
    return Response.json(
      { error: "Only keep_doc_rule is supported for the MVP refund conflict." },
      { status: 400 },
    );
  }
  return Response.json({ item: resolveRefundReviewConflict() });
}
