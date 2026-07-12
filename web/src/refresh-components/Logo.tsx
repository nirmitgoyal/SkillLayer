"use client";

import {
  getCustomApplicationName,
  getDisplayProductName,
  DEFAULT_LOGO_URL,
  DEFAULT_PRODUCT_NAME,
  ENTERPRISE_CUSTOM_LOGO_URL,
  hasEnterpriseCustomLogo,
} from "@/lib/brand";
import { useSettingsContext } from "@/providers/SettingsProvider";
import { DEFAULT_LOGO_SIZE_PX } from "@/lib/constants";
import { cn } from "@opal/utils";
import Text from "@/refresh-components/texts/Text";
import Truncated from "@/refresh-components/texts/Truncated";
import { useMemo } from "react";

export interface LogoProps {
  folded?: boolean;
  size?: number;
  className?: string;
}

function DefaultBrandAsset({
  src,
  alt,
  width,
  height,
  contained,
  ariaHidden,
  className,
}: {
  src: string;
  alt: string;
  width: number;
  height: number;
  contained?: boolean;
  ariaHidden?: boolean;
  className?: string;
}) {
  return (
    <span
      className={cn("inline-flex shrink-0", className)}
      style={{ width, height }}
    >
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        alt={alt}
        aria-hidden={ariaHidden}
        src={src}
        width={width}
        height={height}
        className={
          contained ? "block h-full w-full object-contain" : "block shrink-0"
        }
      />
    </span>
  );
}

export default function Logo({ folded, size, className }: LogoProps) {
  const resolvedSize = size ?? DEFAULT_LOGO_SIZE_PX;
  const settings = useSettingsContext();
  const enterpriseSettings = settings.enterpriseSettings;
  const logoDisplayStyle = enterpriseSettings?.logo_display_style;
  const applicationName = getCustomApplicationName(enterpriseSettings);
  const displayProductName = getDisplayProductName(enterpriseSettings);
  const useCustomLogo = hasEnterpriseCustomLogo(enterpriseSettings);

  // useEnterpriseSettings relies on referential equality so a mutate() after
  // logo upload propagates a fresh settings object even when the payload is
  // otherwise unchanged. Without a dedicated logo version field, that
  // reference change is the only reliable signal to refresh the uploaded logo.
  const logoBuster = useMemo(
    () => (useCustomLogo ? Date.now() : null),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [enterpriseSettings, useCustomLogo]
  );

  const customLogo = useCustomLogo ? (
    <div
      className={cn(
        "aspect-square rounded-full overflow-hidden relative shrink-0",
        className
      )}
      style={{ height: resolvedSize, width: resolvedSize }}
    >
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        alt="Logo"
        src={`${ENTERPRISE_CUSTOM_LOGO_URL}?v=${logoBuster}`}
        width={resolvedSize}
        height={resolvedSize}
        className="object-cover object-center w-full h-full"
      />
    </div>
  ) : null;

  const foldedDefaultLogo = (
    <DefaultBrandAsset
      src={DEFAULT_LOGO_URL}
      alt={`${DEFAULT_PRODUCT_NAME} logo`}
      width={resolvedSize}
      height={resolvedSize}
      className={className}
    />
  );

  const fullDefaultLogo = (
    <span
      aria-label={DEFAULT_PRODUCT_NAME}
      className={cn(
        "inline-flex min-w-0 shrink-0 items-center gap-2",
        className
      )}
      style={{ height: resolvedSize, width: resolvedSize * 4 }}
    >
      <DefaultBrandAsset
        src={DEFAULT_LOGO_URL}
        alt=""
        ariaHidden
        width={resolvedSize}
        height={resolvedSize}
      />
      <Text headingH3 text05 nowrap className="min-w-0 leading-none">
        {DEFAULT_PRODUCT_NAME}
      </Text>
    </span>
  );

  const logo = customLogo ?? foldedDefaultLogo;

  const renderLogoIdentity = (opts: {
    includeLogo: boolean;
    includeName: boolean;
  }) => {
    return (
      <div className="flex min-w-0 gap-2">
        {opts.includeLogo && logo}
        {!folded && (
          /* H3 text is 4px larger (28px) than the Logo icon (24px), so negative margin hack. */
          <div className="flex flex-1 flex-col -mt-0.5">
            {opts.includeName && (
              <Truncated headingH3>{displayProductName}</Truncated>
            )}
          </div>
        )}
      </div>
    );
  };

  // Handle "logo_only" display style
  if (logoDisplayStyle === "logo_only") {
    return renderLogoIdentity({ includeLogo: true, includeName: false });
  }

  // Handle "name_only" display style
  if (logoDisplayStyle === "name_only") {
    return renderLogoIdentity({ includeLogo: false, includeName: true });
  }

  // Handle "logo_and_name" or default behavior
  return applicationName
    ? renderLogoIdentity({ includeLogo: true, includeName: true })
    : folded
      ? logo
      : (customLogo ?? fullDefaultLogo);
}
