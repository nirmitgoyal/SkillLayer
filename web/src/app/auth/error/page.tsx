"use client";

import AuthErrorContent from "./AuthErrorContent";
import { useSearchParams } from "next/navigation";

function Page() {
  const searchParams = useSearchParams();
  const error = searchParams?.get("error") || null;
  const errorCode = searchParams?.get("error_code") || null;

  return <AuthErrorContent message={error} errorCode={errorCode} />;
}

export default Page;
