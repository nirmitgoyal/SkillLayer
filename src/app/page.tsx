import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { SkillLayerApp } from "@/components/skilllayer/SkillLayerApp";
import { getAuth } from "@/lib/auth/server";
import { authorizedSessionUser } from "@/lib/auth/authorization";
import { requiredAllowedEmails } from "@/lib/auth/config";
import { E2E_AUTH_USER_HEADER, e2eAuthorizedSessionUser } from "@/lib/auth/e2e";

export const dynamic = "force-dynamic";

export default async function Home(): Promise<React.ReactElement> {
  const allowedEmails = requiredAllowedEmails(process.env);
  const requestHeaders = await headers();
  const e2eUser = e2eAuthorizedSessionUser(
    process.env,
    requestHeaders.get(E2E_AUTH_USER_HEADER),
    allowedEmails,
  );
  if (e2eUser) {
    return <SkillLayerApp user={e2eUser} />;
  }
  const { data: session, error } = await getAuth().getSession();
  if (error) {
    throw new Error(error.message ?? "Failed to load auth session");
  }
  if (!session?.user) {
    redirect("/auth/sign-in");
  }
  const user = authorizedSessionUser(session.user, allowedEmails);
  if (!user) {
    redirect("/auth/sign-in?error=unauthorized");
  }
  return <SkillLayerApp user={user} />;
}
