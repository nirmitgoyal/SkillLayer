import type { EnterpriseSettings } from "@/interfaces/settings";
import {
  DEFAULT_FAVICON_URL,
  DEFAULT_LOGO_URL,
  DEFAULT_LOGO_DARK_URL,
  DEFAULT_LOGOTYPE_URL,
  DEFAULT_LOGOTYPE_DARK_URL,
  DEFAULT_PRODUCT_NAME,
  ENTERPRISE_CUSTOM_LOGO_URL,
  TECHNICAL_DISCLOSURE_PRODUCT_NAME,
  getDisplayProductName,
  getFaviconUrl,
  getLogoUrl,
  hasEnterpriseCustomLogo,
} from "./brand";

function buildEnterpriseSettings(
  overrides: Partial<EnterpriseSettings> = {}
): EnterpriseSettings {
  return {
    application_name: null,
    use_custom_logo: false,
    use_custom_logotype: false,
    logo_display_style: null,
    custom_nav_items: [],
    custom_lower_disclaimer_content: null,
    custom_header_content: null,
    two_lines_for_chat_header: null,
    custom_popup_header: null,
    custom_popup_content: null,
    enable_consent_screen: null,
    consent_screen_prompt: null,
    show_first_visit_notice: null,
    custom_greeting_message: null,
    ...overrides,
  };
}

describe("brand contract", () => {
  it("exports the default skiLLLayer brand values", () => {
    expect(DEFAULT_PRODUCT_NAME).toBe("skiLLLayer");
    expect(TECHNICAL_DISCLOSURE_PRODUCT_NAME).toBe("Onyx");
    expect(DEFAULT_FAVICON_URL).toBe("/skilllayer/skilllayer-favicon.ico");
    expect(DEFAULT_LOGO_URL).toBe("/skilllayer/skilllayer-logo.svg");
    expect(DEFAULT_LOGO_DARK_URL).toBe("/skilllayer/skilllayer-logo-dark.svg");
    expect(DEFAULT_LOGOTYPE_URL).toBe("/skilllayer/skilllayer-logotype.svg");
    expect(DEFAULT_LOGOTYPE_DARK_URL).toBe(
      "/skilllayer/skilllayer-logotype-dark.svg"
    );
  });

  it("uses skiLLLayer defaults when enterprise settings are absent", () => {
    expect(getDisplayProductName(null)).toBe(DEFAULT_PRODUCT_NAME);
    expect(getFaviconUrl(null)).toBe(DEFAULT_FAVICON_URL);
    expect(getLogoUrl(null)).toBe(DEFAULT_LOGO_URL);
    expect(hasEnterpriseCustomLogo(null)).toBe(false);
  });

  it("lets enterprise application name override skiLLLayer", () => {
    expect(
      getDisplayProductName(
        buildEnterpriseSettings({ application_name: "Acme Assistant" })
      )
    ).toBe("Acme Assistant");
  });

  it("keeps static skiLLLayer asset URLs stable without cache busters", () => {
    expect(DEFAULT_FAVICON_URL).not.toContain("?v=");
    expect(DEFAULT_LOGO_URL).not.toContain("?v=");
    expect(DEFAULT_LOGOTYPE_URL).not.toContain("?v=");
    expect(getFaviconUrl(buildEnterpriseSettings())).not.toContain("?v=");
    expect(getLogoUrl(buildEnterpriseSettings())).not.toContain("?v=");
  });

  it("uses the uploaded enterprise logo endpoint when custom logos are enabled", () => {
    const enterpriseSettings = buildEnterpriseSettings({
      use_custom_logo: true,
    });

    expect(hasEnterpriseCustomLogo(enterpriseSettings)).toBe(true);
    expect(getFaviconUrl(enterpriseSettings)).toBe(ENTERPRISE_CUSTOM_LOGO_URL);
    expect(getLogoUrl(enterpriseSettings)).toBe(ENTERPRISE_CUSTOM_LOGO_URL);
  });
});
