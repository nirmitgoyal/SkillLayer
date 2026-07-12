import type { EnterpriseSettings } from "@/interfaces/settings";

export const DEFAULT_PRODUCT_NAME = "skiLLLayer";
export const TECHNICAL_DISCLOSURE_PRODUCT_NAME = "Onyx";

export const DEFAULT_FAVICON_URL = "/skilllayer/skilllayer-favicon.ico";
export const DEFAULT_LOGO_URL = "/skilllayer/skilllayer-logo.svg";
export const DEFAULT_LOGO_DARK_URL = "/skilllayer/skilllayer-logo-dark.svg";
export const DEFAULT_LOGOTYPE_URL = "/skilllayer/skilllayer-logotype.svg";
export const DEFAULT_LOGOTYPE_DARK_URL =
  "/skilllayer/skilllayer-logotype-dark.svg";

export const ENTERPRISE_CUSTOM_LOGO_URL = "/api/enterprise-settings/logo";

export function getCustomApplicationName(
  enterpriseSettings: EnterpriseSettings | null | undefined
): string | null {
  const applicationName = enterpriseSettings?.application_name?.trim();
  return applicationName || null;
}

export function getDisplayProductName(
  enterpriseSettings: EnterpriseSettings | null | undefined
): string {
  const applicationName = getCustomApplicationName(enterpriseSettings);
  return applicationName || DEFAULT_PRODUCT_NAME;
}

export function hasEnterpriseCustomLogo(
  enterpriseSettings: EnterpriseSettings | null | undefined
): boolean {
  return Boolean(enterpriseSettings?.use_custom_logo);
}

export function getFaviconUrl(
  enterpriseSettings: EnterpriseSettings | null | undefined
): string {
  return hasEnterpriseCustomLogo(enterpriseSettings)
    ? ENTERPRISE_CUSTOM_LOGO_URL
    : DEFAULT_FAVICON_URL;
}

export function getLogoUrl(
  enterpriseSettings: EnterpriseSettings | null | undefined
): string {
  return hasEnterpriseCustomLogo(enterpriseSettings)
    ? ENTERPRISE_CUSTOM_LOGO_URL
    : DEFAULT_LOGO_URL;
}
