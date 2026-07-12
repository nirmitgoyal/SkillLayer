"use client";

import { useEffect, useMemo } from "react";
import {
  ENTERPRISE_CUSTOM_LOGO_URL,
  getDisplayProductName,
  getFaviconUrl,
  hasEnterpriseCustomLogo,
} from "@/lib/brand";
import { useSettingsContext } from "@/providers/SettingsProvider";

export default function DynamicMetadata() {
  const { enterpriseSettings } = useSettingsContext();
  const useCustomLogo = hasEnterpriseCustomLogo(enterpriseSettings);

  useEffect(() => {
    const title = getDisplayProductName(enterpriseSettings);
    if (document.title !== title) {
      document.title = title;
    }
  }, [enterpriseSettings]);

  // useEnterpriseSettings intentionally relies on referential equality so a
  // mutate() after logo upload propagates a fresh object reference even when
  // the settings JSON is unchanged. Without a dedicated logo version field,
  // that reference change is the only reliable signal to refresh the uploaded
  // logo favicon.
  const cacheBuster = useMemo(
    () => (useCustomLogo ? Date.now() : null),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [enterpriseSettings, useCustomLogo]
  );

  const favicon = useCustomLogo
    ? `${ENTERPRISE_CUSTOM_LOGO_URL}?v=${cacheBuster}`
    : getFaviconUrl(enterpriseSettings);

  return <link rel="icon" href={favicon} />;
}
