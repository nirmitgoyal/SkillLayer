import { listRegistrySkills } from "@/lib/runtime/demo-state";

export async function GET(): Promise<Response> {
  return Response.json({ skills: listRegistrySkills() });
}
