import type {
  CombinedSettings,
  EnterpriseSettings,
  Settings,
} from "@/interfaces/settings";
import { ApplicationStatus, QueryHistoryType } from "@/interfaces/settings";
import AccessRestrictedPage from "@/components/errorPages/AccessRestrictedPage";
import { SettingsContext } from "@/providers/SettingsProvider";
import { render, screen } from "@tests/setup/test-utils";

jest.mock("@stripe/stripe-js", () => ({
  loadStripe: jest.fn(),
}));

jest.mock("@/hooks/useLicense", () => ({
  useLicense: jest.fn(() => ({
    data: { has_license: true },
    isLoading: false,
    error: undefined,
    refresh: jest.fn(),
  })),
}));

jest.mock("@/lib/user", () => ({
  logout: jest.fn(),
}));

function buildSettings(overrides: Partial<Settings> = {}): Settings {
  return {
    anonymous_user_enabled: false,
    invite_only_enabled: false,
    notifications: [],
    needs_reindexing: false,
    gpu_enabled: false,
    application_status: ApplicationStatus.GATED_ACCESS,
    auto_scroll: true,
    temperature_override_enabled: false,
    query_history_type: QueryHistoryType.DISABLED,
    ...overrides,
  };
}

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
    settings: buildSettings(),
    enterpriseSettings,
    customAnalyticsScript: null,
    webVersion: null,
    webDomain: null,
    isMobile: false,
    isSearchModeAvailable: false,
    settingsLoading: false,
  };
}

function renderAccessRestricted(
  enterpriseSettings: EnterpriseSettings | null = null
) {
  return render(
    <SettingsContext.Provider value={buildSettingsValue(enterpriseSettings)}>
      <AccessRestrictedPage />
    </SettingsContext.Provider>
  );
}

describe("AccessRestrictedPage", () => {
  it("uses the enterprise application name in restricted-access copy", () => {
    renderAccessRestricted(
      buildEnterpriseSettings({ application_name: "Acme Assistant" })
    );

    expect(
      screen.getByText(
        "Your access to Acme Assistant has been temporarily suspended due to a lapse in your license."
      )
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "To reinstate your access and continue using Acme Assistant, please contact your system administrator to renew your license."
      )
    ).toBeInTheDocument();
  });
});
