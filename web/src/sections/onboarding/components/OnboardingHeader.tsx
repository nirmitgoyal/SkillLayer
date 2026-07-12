import React from "react";
import { STEP_CONFIG } from "@/sections/onboarding/constants";
import {
  OnboardingActions,
  OnboardingState,
  OnboardingStep,
} from "@/interfaces/onboarding";
import Text from "@/refresh-components/texts/Text";
import { Button, Text as DisplayText } from "@opal/components";
import { SvgProgressCircle, SvgX } from "@opal/icons";
import { Card } from "@/refresh-components/cards";
import { Section } from "@/layouts/general-layouts";

interface OnboardingHeaderProps {
  state: OnboardingState;
  actions: OnboardingActions;
  handleHideOnboarding: () => void;
  handleFinishOnboarding: () => void;
}
const OnboardingHeader = React.memo(
  ({
    state: onboardingState,
    actions: onboardingActions,
    handleHideOnboarding,
    handleFinishOnboarding,
  }: OnboardingHeaderProps) => {
    const iconPercentage =
      STEP_CONFIG[onboardingState.currentStep].iconPercentage;
    const stepButtonText = STEP_CONFIG[onboardingState.currentStep].buttonText;
    const isWelcomeStep =
      onboardingState.currentStep === OnboardingStep.Welcome;
    const isCompleteStep =
      onboardingState.currentStep === OnboardingStep.Complete;

    function handleButtonClick() {
      if (isCompleteStep) handleFinishOnboarding();
      else onboardingActions.nextStep();
    }

    return (
      <Card padding={0.5} data-label="onboarding-header">
        <div className="flex items-center justify-between gap-2 p-2">
          <div className="flex min-w-0 items-center gap-2">
            <SvgProgressCircle
              value={iconPercentage}
              className="h-5 w-5 shrink-0 stroke-text-04"
            />
            <DisplayText as="p" font="display" color="text-05">
              {STEP_CONFIG[onboardingState.currentStep].title}
            </DisplayText>
          </div>
          {stepButtonText ? (
            <Section flexDirection="row">
              {!isWelcomeStep && (
                <Text as="p" text03 mainUiBody>
                  Step {onboardingState.stepIndex} of{" "}
                  {onboardingState.totalSteps}
                </Text>
              )}
              <Button
                disabled={!onboardingState.isButtonActive}
                onClick={handleButtonClick}
              >
                {stepButtonText}
              </Button>
            </Section>
          ) : (
            <Button
              prominence="tertiary"
              size="sm"
              icon={SvgX}
              onClick={handleHideOnboarding}
            />
          )}
        </div>
      </Card>
    );
  }
);
OnboardingHeader.displayName = "OnboardingHeader";

export default OnboardingHeader;
