import { SignInScreen } from "@/components/skilllayer/auth/SignInScreen";

interface SignInPageProps {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}

function signInErrorMessage(error: string | string[] | undefined): string | null {
  if (error === "unauthorized") {
    return "Your Google account is not allowed to access SkillLayer.";
  }
  return null;
}

export default async function SignInPage(props: SignInPageProps): Promise<React.ReactElement> {
  const searchParams = await props.searchParams;
  return <SignInScreen errorMessage={signInErrorMessage(searchParams.error)} />;
}
