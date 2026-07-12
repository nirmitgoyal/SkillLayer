import { redirect } from "next/navigation";
import type { Route } from "next";
import { requireOperatorAuth } from "@/lib/auth/requireAuth";
import ClientLayout from "@/layouts/admin/ClientLayout";
import { AnnouncementBanner } from "@/components/header/AnnouncementBanner";

export interface LayoutProps {
  children: React.ReactNode;
}

export default async function Layout({ children }: LayoutProps) {
  // Check authentication and operator role - data fetching is done client-side via SWR hooks
  const authResult = await requireOperatorAuth();

  // If auth check returned a redirect, redirect immediately
  if (authResult.redirect) {
    return redirect(authResult.redirect as Route);
  }

  return (
    <ClientLayout>
      <AnnouncementBanner />
      {children}
    </ClientLayout>
  );
}
