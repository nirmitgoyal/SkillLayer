import React from "react";
import { DEFAULT_LOGOTYPE_URL, DEFAULT_PRODUCT_NAME } from "@/lib/brand";

interface ErrorPageLayoutProps {
  children: React.ReactNode;
}

export default function ErrorPageLayout({ children }: ErrorPageLayoutProps) {
  return (
    <div className="flex flex-col items-center justify-center w-full h-screen gap-4">
      <img
        src={DEFAULT_LOGOTYPE_URL}
        alt={DEFAULT_PRODUCT_NAME}
        className="h-auto w-[120px]"
      />
      <div className="max-w-160 w-full border bg-background-neutral-00 shadow-02 rounded-08 p-6 flex flex-col gap-4">
        {children}
      </div>
    </div>
  );
}
