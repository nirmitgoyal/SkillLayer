import type {
  CombinedSettings,
  EnterpriseSettings,
} from "@/interfaces/settings";
import {
  DEFAULT_LOGO_URL,
  ENTERPRISE_CUSTOM_LOGO_URL,
  DEFAULT_PRODUCT_NAME,
} from "@/lib/brand";
import Logo from "@/refresh-components/Logo";
import { SettingsContext } from "@/providers/SettingsProvider";
import { DEFAULT_LOGO_SIZE_PX } from "@/lib/constants";
import { render, screen } from "../../tests/setup/test-utils";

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
    isMobile: false,
    isSearchModeAvailable: false,
    settingsLoading: false,
  };
}

function renderLogo({
  enterpriseSettings = null,
  ...props
}: {
  enterpriseSettings?: EnterpriseSettings | null;
  folded?: boolean;
  size?: number;
  className?: string;
} = {}) {
  return render(
    <SettingsContext.Provider value={buildSettingsValue(enterpriseSettings)}>
      <Logo {...props} />
    </SettingsContext.Provider>
  );
}

describe("Logo", () => {
  beforeEach(() => {
    jest.restoreAllMocks();
  });

  it("renders the folded default skiLLLayer mark", () => {
    renderLogo({ folded: true });

    const image = screen.getByAltText("skiLLLayer logo");

    expect(image).toHaveAttribute("src", DEFAULT_LOGO_URL);
    expect(image).toHaveAttribute("width", `${DEFAULT_LOGO_SIZE_PX}`);
    expect(image).toHaveAttribute("height", `${DEFAULT_LOGO_SIZE_PX}`);
  });

  it("renders the full default skiLLLayer identity when unfolded", () => {
    const { container } = renderLogo();

    const fullLogo = container.querySelector(
      `[aria-label="${DEFAULT_PRODUCT_NAME}"]`
    );
    const image = fullLogo?.querySelector(`img[src="${DEFAULT_LOGO_URL}"]`);

    expect(fullLogo).toHaveStyle({
      width: `${DEFAULT_LOGO_SIZE_PX * 4}px`,
      height: `${DEFAULT_LOGO_SIZE_PX}px`,
    });
    expect(image).toHaveAttribute("src", DEFAULT_LOGO_URL);
    expect(image).toHaveAttribute("width", `${DEFAULT_LOGO_SIZE_PX}`);
    expect(image).toHaveAttribute("height", `${DEFAULT_LOGO_SIZE_PX}`);
    expect(screen.getByText(DEFAULT_PRODUCT_NAME)).toBeInTheDocument();
  });

  it("renders the uploaded enterprise logo with cache busting", () => {
    jest.spyOn(Date, "now").mockReturnValue(1234567890);

    renderLogo({
      folded: true,
      enterpriseSettings: buildEnterpriseSettings({
        use_custom_logo: true,
        application_name: "Acme Assistant",
      }),
    });

    const image = screen.getByAltText("Logo");

    expect(image).toHaveAttribute(
      "src",
      `${ENTERPRISE_CUSTOM_LOGO_URL}?v=1234567890`
    );
    expect(image).toHaveAttribute("width", `${DEFAULT_LOGO_SIZE_PX}`);
    expect(image).toHaveAttribute("height", `${DEFAULT_LOGO_SIZE_PX}`);
  });

  it("supports name-only display mode", () => {
    renderLogo({
      enterpriseSettings: buildEnterpriseSettings({
        application_name: "Acme Assistant",
        logo_display_style: "name_only",
      }),
    });

    expect(screen.queryAllByText("Acme Assistant").length).toBeGreaterThan(0);
    expect(screen.queryByAltText("skiLLLayer logo")).not.toBeInTheDocument();
    expect(screen.queryByAltText("Logo")).not.toBeInTheDocument();
  });

  it("does not treat whitespace-only application names as custom branding", () => {
    renderLogo({
      enterpriseSettings: buildEnterpriseSettings({
        application_name: "   ",
        logo_display_style: "name_only",
      }),
    });

    expect(screen.getAllByText(DEFAULT_PRODUCT_NAME).length).toBeGreaterThan(0);
    expect(screen.queryByAltText("skiLLLayer logo")).not.toBeInTheDocument();
    expect(screen.queryByAltText("Logo")).not.toBeInTheDocument();
  });

  it("supports logo-only display mode", () => {
    renderLogo({
      enterpriseSettings: buildEnterpriseSettings({
        application_name: "Acme Assistant",
        logo_display_style: "logo_only",
      }),
    });

    expect(screen.getByAltText("skiLLLayer logo")).toBeInTheDocument();
    expect(screen.queryByText("Acme Assistant")).not.toBeInTheDocument();
  });

  it("renders the default enterprise logo and name branch", () => {
    renderLogo({
      enterpriseSettings: buildEnterpriseSettings({
        application_name: "Acme Assistant",
      }),
    });

    const image = screen.getByAltText("skiLLLayer logo");

    expect(image).toHaveAttribute("src", DEFAULT_LOGO_URL);
    expect(screen.getAllByText("Acme Assistant").length).toBeGreaterThan(0);
    expect(screen.queryByText("Powered by Onyx")).not.toBeInTheDocument();
  });

  it("renders the uploaded enterprise logo and name branch without Onyx copy", () => {
    jest.spyOn(Date, "now").mockReturnValue(1234567890);

    renderLogo({
      enterpriseSettings: buildEnterpriseSettings({
        application_name: "Acme Assistant",
        use_custom_logo: true,
      }),
    });

    const image = screen.getByAltText("Logo");

    expect(image).toHaveAttribute(
      "src",
      `${ENTERPRISE_CUSTOM_LOGO_URL}?v=1234567890`
    );
    expect(screen.getAllByText("Acme Assistant").length).toBeGreaterThan(0);
    expect(screen.queryByText("Powered by Onyx")).not.toBeInTheDocument();
  });

  it("keeps fixed geometry for custom and default logo rendering", () => {
    const { rerender } = render(
      <SettingsContext.Provider value={buildSettingsValue()}>
        <Logo folded size={40} />
      </SettingsContext.Provider>
    );

    const defaultImage = screen.getByAltText("skiLLLayer logo");
    expect(defaultImage).toHaveAttribute("width", "40");
    expect(defaultImage).toHaveAttribute("height", "40");

    rerender(
      <SettingsContext.Provider
        value={buildSettingsValue(
          buildEnterpriseSettings({ use_custom_logo: true })
        )}
      >
        <Logo folded size={40} />
      </SettingsContext.Provider>
    );

    const customImage = screen.getByAltText("Logo");
    expect(customImage).toHaveAttribute("width", "40");
    expect(customImage).toHaveAttribute("height", "40");
    expect(customImage.parentElement).toHaveStyle({
      width: "40px",
      height: "40px",
    });
  });
});
