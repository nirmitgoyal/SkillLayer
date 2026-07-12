"use client";

import { memo } from "react";
import OnboardingHeader from "./components/OnboardingHeader";
import NameStep from "./steps/NameStep";
import FinalStep from "./steps/FinalStep";
import {
  OnboardingActions,
  OnboardingState,
  OnboardingStep,
} from "@/interfaces/onboarding";
import { useUser } from "@/providers/UserProvider";
import { UserRole } from "@/lib/types";

type OnboardingFlowProps = {
  showOnboarding: boolean;
  handleHideOnboarding: () => void;
  handleFinishOnboarding: () => void;
  state: OnboardingState;
  actions: OnboardingActions;
};

const OnboardingFlowInner = ({
  showOnboarding,
  handleHideOnboarding,
  handleFinishOnboarding,
  state: onboardingState,
  actions: onboardingActions,
}: OnboardingFlowProps) => {
  const { user } = useUser();

  if (!user) return null;

  const hasStarted = onboardingState.currentStep !== OnboardingStep.Welcome;

  return user.role === UserRole.ADMIN && showOnboarding ? (
    <div
      className="flex flex-col items-center justify-center w-full max-w-(--app-page-main-content-width) gap-2 mb-4"
      aria-label="onboarding-flow"
    >
      <OnboardingHeader
        state={onboardingState}
        actions={onboardingActions}
        handleHideOnboarding={handleHideOnboarding}
        handleFinishOnboarding={handleFinishOnboarding}
      />
      {hasStarted && (
        <div className="relative w-full overflow-hidden">
          <div className="flex flex-col gap-2 animate-in slide-in-from-right duration-500 ease-out">
            <NameStep state={onboardingState} actions={onboardingActions} />
            <div
              className={
                "transition-all duration-500 ease-out " +
                (onboardingState.currentStep === OnboardingStep.Complete
                  ? "opacity-100 translate-x-0"
                  : "opacity-0 translate-x-full")
              }
            >
              {onboardingState.currentStep === OnboardingStep.Complete && (
                <FinalStep />
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  ) : null;
};

const OnboardingFlow = memo(OnboardingFlowInner);
export default OnboardingFlow;
