import { render, screen } from "@testing-library/react";

import {
  OnboardingActions,
  OnboardingState,
  OnboardingStep,
} from "@/interfaces/onboarding";
import { UserRole } from "@/lib/types";
import { useUser } from "@/providers/UserProvider";

import OnboardingFlow from "./OnboardingFlow";

jest.mock("@/providers/UserProvider", () => ({
  useUser: jest.fn(),
}));

const actions: OnboardingActions = {
  nextStep: jest.fn(),
  prevStep: jest.fn(),
  goToStep: jest.fn(),
  setButtonActive: jest.fn(),
  updateName: jest.fn(),
  updateData: jest.fn(),
  setLoading: jest.fn(),
  setError: jest.fn(),
  reset: jest.fn(),
};

const state: OnboardingState = {
  currentStep: OnboardingStep.Welcome,
  stepIndex: 0,
  totalSteps: 2,
  data: {},
  isButtonActive: true,
  isLoading: false,
};

function renderFlow({
  role,
  showOnboarding,
}: {
  role: UserRole;
  showOnboarding: boolean;
}) {
  (useUser as jest.Mock).mockReturnValue({
    user: {
      role,
      personalization: {},
    },
  });

  return render(
    <OnboardingFlow
      showOnboarding={showOnboarding}
      state={state}
      actions={actions}
      handleHideOnboarding={jest.fn()}
      handleFinishOnboarding={jest.fn()}
    />
  );
}

describe("OnboardingFlow", () => {
  it("renders the full onboarding flow for admins when onboarding is active", () => {
    renderFlow({ role: UserRole.ADMIN, showOnboarding: true });

    expect(screen.getByLabelText("onboarding-flow")).toBeVisible();
  });

  it("does not render standalone name onboarding for admins when onboarding is inactive", () => {
    renderFlow({ role: UserRole.ADMIN, showOnboarding: false });

    expect(screen.queryByLabelText("onboarding-flow")).not.toBeInTheDocument();
    expect(
      screen.queryByLabelText("non-admin-name-prompt")
    ).not.toBeInTheDocument();
  });

  it("does not render onboarding for non-admin users", () => {
    renderFlow({ role: UserRole.BASIC, showOnboarding: true });

    expect(screen.queryByLabelText("onboarding-flow")).not.toBeInTheDocument();
    expect(
      screen.queryByLabelText("non-admin-name-prompt")
    ).not.toBeInTheDocument();
  });
});
