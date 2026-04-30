import { commitSkillVersion } from "@/lib/runtime/demo-state";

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
  };
  const skill = await commitSkillVersion(params.skillId, {
    title: body.title ?? "Untitled skill",
    owner: body.owner ?? "Unassigned",
    domain: body.domain ?? "Customer Operations",
  });
  return Response.json({
    skill,
    retrievable: true,
  });
}
