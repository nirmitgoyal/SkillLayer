"use client";

import { useContext } from "react";
import Logo from "@/refresh-components/Logo";
import { SettingsContext } from "@/providers/SettingsProvider";
import { getDisplayProductName } from "@/lib/brand";

export default function InitializingLoader() {
  const settings = useContext(SettingsContext);
  const displayProductName = getDisplayProductName(
    settings?.enterpriseSettings
  );

  return (
    <div className="mx-auto my-auto animate-pulse">
      <Logo folded size={96} className="mx-auto mb-3" />
      <p className="text-lg text-text font-semibold">
        Initializing {displayProductName}
      </p>
    </div>
  );
}
