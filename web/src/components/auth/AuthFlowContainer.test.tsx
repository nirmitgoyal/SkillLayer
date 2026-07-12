import type {
  CombinedSettings,
  EnterpriseSettings,
  Settings,
} from "@/interfaces/settings";
import { ApplicationStatus, QueryHistoryType } from "@/interfaces/settings";
import LoginText from "@/app/auth/login/LoginText";
import AuthFlowContainer from "@/components/auth/AuthFlowContainer";
import { SettingsContext } from "@/providers/SettingsProvider";
import { render, screen } from "@tests/setup/test-utils";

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

function buildSettings(overrides: Partial<Settings> = {}): Settings {
  return {
    anonymous_user_enabled: false,
    invite_only_enabled: false,
    notifications: [],
    needs_reindexing: false,
    gpu_enabled: false,
    application_status: ApplicationStatus.ACTIVE,
    auto_scroll: true,
    temperature_override_enabled: false,
    query_history_type: QueryHistoryType.DISABLED,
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

function renderLoginChrome(
  enterpriseSettings: EnterpriseSettings | null = null
) {
  return render(
    <SettingsContext.Provider value={buildSettingsValue(enterpriseSettings)}>
      <AuthFlowContainer authState="login">
        <LoginText />
      </AuthFlowContainer>
    </SettingsContext.Provider>
  );
}

describe("AuthFlowContainer", () => {
  it("shows skiLLLayer login chrome by default", () => {
    renderLoginChrome();

    expect(screen.getByText("Welcome to skiLLLayer")).toBeInTheDocument();
    expect(screen.getByText("New to skiLLLayer?")).toBeInTheDocument();
  });

  it("keeps enterprise application names consistent across login copy", () => {
    renderLoginChrome(
      buildEnterpriseSettings({ application_name: "Acme Assistant" })
    );

    expect(screen.getByText("Welcome to Acme Assistant")).toBeInTheDocument();
    expect(screen.getByText("New to Acme Assistant?")).toBeInTheDocument();
  });
});
