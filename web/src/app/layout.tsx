import "./globals.css";

import { DEFAULT_FAVICON_URL, DEFAULT_PRODUCT_NAME } from "@/lib/brand";
import { GTM_ENABLED, MODAL_ROOT_ID } from "@/lib/constants";
import { Metadata } from "next";

import AppProvider from "@/providers/AppProvider";
import DynamicMetadata from "@/providers/DynamicMetadata";
import { PHProvider } from "./providers";
import { Suspense } from "react";
import PostHogPageView from "./PostHogPageView";
import Script from "next/script";
import { Fraunces, Inter_Tight, JetBrains_Mono } from "next/font/google";
import { WebVitals } from "./web-vitals";
import { ThemeProvider } from "next-themes";
import { TooltipProvider } from "@radix-ui/react-tooltip";
import StatsOverlayLoader from "@/components/dev/StatsOverlayLoader";
import { cn } from "@opal/utils";
import AppHealthBanner from "@/sections/AppHealthBanner";
import LicenseExpiryBanner from "@/sections/LicenseExpiryBanner";
import CustomAnalyticsScript from "@/providers/CustomAnalyticsScript";
import ProductGatingWrapper from "@/providers/ProductGatingWrapper";
import SWRConfigProvider from "@/providers/SWRConfigProvider";

const interTight = Inter_Tight({
  subsets: ["latin"],
  weight: ["300", "400", "500", "600", "700"],
  variable: "--font-inter-tight",
  display: "swap",
  fallback: [
    "-apple-system",
    "BlinkMacSystemFont",
    "Segoe UI",
    "Roboto",
    "sans-serif",
  ],
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "700"],
  variable: "--font-jetbrains-mono",
  display: "swap",
  fallback: [
    "SF Mono",
    "Monaco",
    "Cascadia Code",
    "Roboto Mono",
    "Consolas",
    "Courier New",
    "monospace",
  ],
});

const fraunces = Fraunces({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  style: ["normal", "italic"],
  variable: "--font-fraunces",
  display: "swap",
  fallback: ["Georgia", "serif"],
});

export const metadata: Metadata = {
  title: DEFAULT_PRODUCT_NAME,
  description: "Replace Workflows->Skills",
  icons: {
    icon: DEFAULT_FAVICON_URL,
  },
};

// force-dynamic prevents Next.js from statically prerendering pages at build
// time — many child routes use cookies() which requires dynamic rendering.
// This is safe because the layout itself has no server-side data fetching;
// all data is fetched client-side via SWR in the provider tree.
export const dynamic = "force-dynamic";

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html
      lang="en"
      className={cn(
        interTight.variable,
        jetbrainsMono.variable,
        fraunces.variable
      )}
      suppressHydrationWarning
    >
      <head>
        <meta
          name="viewport"
          content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=0, interactive-widget=resizes-content"
        />

        {GTM_ENABLED && (
          <Script
            id="google-tag-manager"
            strategy="afterInteractive"
            dangerouslySetInnerHTML={{
              __html: `
               (function(w,d,s,l,i){w[l]=w[l]||[];w[l].push({'gtm.start':
               new Date().getTime(),event:'gtm.js'});var f=d.getElementsByTagName(s)[0],
               j=d.createElement(s),dl=l!='dataLayer'?'&l='+l:'';j.async=true;j.src=
               'https://www.googletagmanager.com/gtm.js?id='+i+dl;f.parentNode.insertBefore(j,f);
               })(window,document,'script','dataLayer','GTM-PZXS36NG');
             `,
            }}
          />
        )}
      </head>

      <body className={`relative font-inter-tight`}>
        <ThemeProvider
          attribute="class"
          forcedTheme="light"
          disableTransitionOnChange
        >
          <div className="text-text min-h-screen bg-background">
            <TooltipProvider>
              <PHProvider>
                <SWRConfigProvider>
                  <AppHealthBanner />
                  <LicenseExpiryBanner />
                  <AppProvider>
                    <DynamicMetadata />
                    <CustomAnalyticsScript />
                    <Suspense fallback={null}>
                      <PostHogPageView />
                    </Suspense>
                    <div id={MODAL_ROOT_ID} className="h-screen w-screen">
                      <ProductGatingWrapper>{children}</ProductGatingWrapper>
                    </div>
                    {process.env.NEXT_PUBLIC_POSTHOG_KEY && <WebVitals />}
                    {process.env.NEXT_PUBLIC_ENABLE_STATS === "true" && (
                      <StatsOverlayLoader />
                    )}
                  </AppProvider>
                </SWRConfigProvider>
              </PHProvider>
            </TooltipProvider>
          </div>
        </ThemeProvider>
      </body>
    </html>
  );
}
