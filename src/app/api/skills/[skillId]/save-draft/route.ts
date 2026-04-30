import { saveSkillAsDraft } from "@/lib/runtime/demo-state";

interface RouteContext {
  params: Promise<{
    skillId: string;
  }>;
}

export async function POST(request: Request, context: RouteContext): Promise<Response> {
  const params = await context.params;
  const body = (await request.json()) as {
    title?: string;
    owner?: string;
    domain?: string;
    yaml?: string;
  };
  const skill = await saveSkillAsDraft(params.skillId, {
    title: body.title ?? "Untitled skill",
    owner: body.owner ?? "Unassigned",
    domain: body.domain ?? "Customer Operations",
    yaml: body.yaml ?? "",
  });
  return Response.json({
    skill,
    retrievable: false,
  });
}
