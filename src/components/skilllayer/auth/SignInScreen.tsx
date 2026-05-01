"use client";

import { useState } from "react";
import { authClient } from "@/lib/auth/client";

interface SignInScreenProps {
  errorMessage: string | null;
}

function GoogleIcon(): React.ReactElement {
  return (
    <svg aria-hidden="true" height="18" viewBox="0 0 18 18" width="18" xmlns="http://www.w3.org/2000/svg">
      <path
        d="M17.64 9.2c0-.637-.057-1.251-.164-1.84H9v3.481h4.844a4.14 4.14 0 0 1-1.796 2.717v2.258h2.908c1.702-1.567 2.684-3.874 2.684-6.615z"
        fill="#4285F4"
      />
      <path
        d="M9 18c2.43 0 4.467-.806 5.956-2.184l-2.908-2.258c-.806.54-1.837.86-3.048.86-2.344 0-4.328-1.584-5.036-3.711H.957v2.332A8.997 8.997 0 0 0 9 18z"
        fill="#34A853"
      />
      <path
        d="M3.964 10.707A5.41 5.41 0 0 1 3.682 9c0-.593.102-1.17.282-1.707V4.961H.957A8.996 8.996 0 0 0 0 9c0 1.452.348 2.827.957 4.039l3.007-2.332z"
        fill="#FBBC05"
      />
      <path
        d="M9 3.58c1.321 0 2.508.454 3.44 1.345l2.582-2.58C13.463.891 11.426 0 9 0A8.997 8.997 0 0 0 .957 4.961L3.964 7.293C4.672 5.166 6.656 3.58 9 3.58z"
        fill="#EA4335"
      />
    </svg>
  );
}

export function SignInScreen(props: SignInScreenProps): React.ReactElement {
  const [pending, setPending] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(props.errorMessage);

  async function signInWithGoogle(): Promise<void> {
    setPending(true);
    setErrorMessage(null);
    try {
      const response = await authClient.signIn.social({
        provider: "google",
        callbackURL: "/",
      });
      if (response.error) {
        throw new Error(response.error.message ?? "Google sign-in failed.");
      }
      const redirectUrl = response.data && "url" in response.data ? response.data.url : undefined;
      if (typeof redirectUrl === "string" && redirectUrl.length > 0) {
        window.location.assign(redirectUrl);
      }
    } catch (error) {
      setPending(false);
      setErrorMessage(error instanceof Error ? error.message : "Google sign-in failed.");
    }
  }

  return (
    <main
      className="flex min-h-screen w-full items-center justify-center px-6"
      style={{
        background:
          "radial-gradient(1200px 600px at 10% -10%, #EDE4FF 0%, transparent 60%), radial-gradient(900px 500px at 100% 110%, #DCEBFF 0%, transparent 55%), #FAFAFE",
      }}
    >
      <section
        aria-labelledby="sign-in-title"
        className="flex w-full max-w-md flex-col gap-6 rounded-2xl border bg-white p-8"
        style={{ borderColor: "#E7E2F5", boxShadow: "0 20px 60px rgba(20, 24, 80, 0.08)" }}
      >
        <div className="flex flex-col items-center gap-3">
          <div
            aria-hidden="true"
            className="flex h-12 w-12 items-center justify-center rounded-xl text-[20px] text-white"
            style={{ background: "linear-gradient(135deg, #6E56CF 0%, #4A6CF7 100%)" }}
          >
            SL
          </div>
          <h1 className="m-0 text-center text-[22px] font-normal text-[#000E38]" id="sign-in-title">
            Welcome to SkillLayer
          </h1>
          <p className="m-0 text-center text-[13px] text-[#46507A]">
            Sign in to manage your AI agent skills, sources, and review workflows.
          </p>
        </div>

        <button
          className="inline-flex w-full items-center justify-center gap-3 rounded-lg border bg-white px-4 py-2.5 text-[14px] text-[#000E38] transition-colors hover:bg-[#F7F5FF] disabled:opacity-70"
          disabled={pending}
          onClick={signInWithGoogle}
          style={{ borderColor: "#E7E2F5" }}
          type="button"
        >
          <GoogleIcon />
          {pending ? "Opening Google..." : "Continue with Google"}
        </button>

        {errorMessage ? (
          <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-center text-[12px] text-rose-700">
            {errorMessage}
          </div>
        ) : null}

        <div className="flex items-center gap-3 text-[11px] text-[#9098B8]">
          <div className="h-px flex-1 bg-[#E7E2F5]" />
          <span>Secure sign-in</span>
          <div className="h-px flex-1 bg-[#E7E2F5]" />
        </div>

        <p className="m-0 text-center text-[11px] text-[#46507A]">
          By continuing, you agree to SkillLayer&apos;s Terms of Service and Privacy Policy.
        </p>
      </section>
    </main>
  );
}
