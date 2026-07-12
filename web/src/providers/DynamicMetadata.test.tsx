import type {
  CombinedSettings,
  EnterpriseSettings,
} from "@/interfaces/settings";
import { DEFAULT_FAVICON_URL, ENTERPRISE_CUSTOM_LOGO_URL } from "@/lib/brand";
import DynamicMetadata from "@/providers/DynamicMetadata";
import { SettingsContext } from "@/providers/SettingsProvider";
import { render } from "../../tests/setup/test-utils";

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

function buildSettingsValue(
  enterpriseSettings: EnterpriseSettings | null = null
): CombinedSettings {
  return {
    settings: {} as CombinedSettings["settings"],
    enterpriseSettings,
    customAnalyticsScript: null,
    webVersion: null,
    webDomain: null,
    isSearchModeAvailable: false,
    settingsLoading: false,
  };
}

function renderDynamicMetadata(
  enterpriseSettings: EnterpriseSettings | null = null
) {
  return render(
    <SettingsContext.Provider value={buildSettingsValue(enterpriseSettings)}>
      <DynamicMetadata />
    </SettingsContext.Provider>
  );
}

describe("DynamicMetadata", () => {
  beforeEach(() => {
    document.title = "";
    document.head.innerHTML = "";
    jest.restoreAllMocks();
  });

  it("uses skiLLLayer defaults when enterprise settings are absent", () => {
    renderDynamicMetadata();

    expect(document.title).toBe("skiLLLayer");

    const favicon = document.querySelector('link[rel="icon"]');
    expect(favicon).toHaveAttribute("href", DEFAULT_FAVICON_URL);
  });

  it("uses the enterprise application name when provided", () => {
    renderDynamicMetadata(
      buildEnterpriseSettings({ application_name: "Acme Assistant" })
    );

    expect(document.title).toBe("Acme Assistant");
    expect(document.querySelector('link[rel="icon"]')).toHaveAttribute(
      "href",
      DEFAULT_FAVICON_URL
    );
  });

  it("cache-busts only the uploaded enterprise logo endpoint", () => {
    jest.spyOn(Date, "now").mockReturnValue(1234567890);

    renderDynamicMetadata(buildEnterpriseSettings({ use_custom_logo: true }));

    expect(document.title).toBe("skiLLLayer");
    expect(document.querySelector('link[rel="icon"]')).toHaveAttribute(
      "href",
      `${ENTERPRISE_CUSTOM_LOGO_URL}?v=1234567890`
    );
  });

  it("refreshes the uploaded favicon when enterprise settings mutate", () => {
    const nowSpy = jest.spyOn(Date, "now");
    nowSpy.mockReturnValueOnce(111).mockReturnValueOnce(222);

    const { rerender } = render(
      <SettingsContext.Provider
        value={buildSettingsValue(
          buildEnterpriseSettings({ use_custom_logo: true })
        )}
      >
        <DynamicMetadata />
      </SettingsContext.Provider>
    );

    expect(document.querySelector('link[rel="icon"]')).toHaveAttribute(
      "href",
      `${ENTERPRISE_CUSTOM_LOGO_URL}?v=111`
    );

    rerender(
      <SettingsContext.Provider
        value={buildSettingsValue(
          buildEnterpriseSettings({ use_custom_logo: true })
        )}
      >
        <DynamicMetadata />
      </SettingsContext.Provider>
    );

    expect(document.querySelector('link[rel="icon"]')).toHaveAttribute(
      "href",
      `${ENTERPRISE_CUSTOM_LOGO_URL}?v=222`
    );
  });
});
