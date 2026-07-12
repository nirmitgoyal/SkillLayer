"use client";

import { useState } from "react";
import { Button } from "@opal/components";
import { SvgArrowRightCircle } from "@opal/icons";
import { toast } from "@/hooks/useToast";
import { requestLoginCode, verifyLoginCode } from "@/lib/user";
import { useCaptcha } from "@/lib/hooks/useCaptcha";
import { validateInternalRedirect } from "@/lib/auth/redirectValidation";
import { FormField } from "@/refresh-components/form/FormField";
import InputTypeIn from "@/refresh-components/inputs/InputTypeIn";

interface EmailOtpFormProps {
  nextUrl?: string | null;
}

const OTP_ERROR_MESSAGES: Record<string, string> = {
  OTP_INVALID_OR_EXPIRED: "That code is invalid or expired. Request a new one.",
  OTP_TOO_MANY_ATTEMPTS: "Too many attempts. Request a new code.",
  OTP_RATE_LIMITED: "Too many requests. Please wait and try again.",
};

export default function EmailOtpForm({ nextUrl }: EmailOtpFormProps) {
  const { getCaptchaToken } = useCaptcha();
  const [step, setStep] = useState<"email" | "code">("email");
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [isWorking, setIsWorking] = useState(false);
  const [error, setError] = useState("");

  async function onRequest() {
    setIsWorking(true);
    setError("");
    const normalized = email.trim().toLowerCase();
    const captchaToken = await getCaptchaToken("login");
    const res = await requestLoginCode(normalized, captchaToken);
    setIsWorking(false);
    if (res.status === 429) {
      setError(
        OTP_ERROR_MESSAGES.OTP_RATE_LIMITED ??
          "Too many requests. Please wait and try again."
      );
      return;
    }
    // Generic success: always advance to the code step (anti-enumeration).
    setEmail(normalized);
    setStep("code");
    toast.success("If your account is eligible, a code is on its way.");
  }

  async function onVerify() {
    setIsWorking(true);
    setError("");
    const res = await verifyLoginCode(email, code.trim());
    if (res.ok) {
      const validated = validateInternalRedirect(nextUrl ?? null);
      window.location.href = validated ? validated : "/app/skills";
      return;
    }
    setIsWorking(false);
    const body: { error_code?: string } = await res.json().catch(() => ({}));
    setError(
      (body.error_code && OTP_ERROR_MESSAGES[body.error_code]) ||
        "Something went wrong. Please try again."
    );
  }

  return (
    <div className="flex flex-col w-full gap-3">
      {step === "email" ? (
        <FormField name="otp-email" className="w-full">
          <FormField.Label>Email Address</FormField.Label>
          <FormField.Control>
            <InputTypeIn
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="email@yourcompany.com"
              data-testid="otp-email"
              showClearButton={false}
            />
          </FormField.Control>
          <Button
            disabled={isWorking || !email.trim()}
            onClick={onRequest}
            width="full"
            rightIcon={SvgArrowRightCircle}
          >
            Email me a login code
          </Button>
        </FormField>
      ) : (
        <FormField name="otp-code" className="w-full">
          <FormField.Label>Enter the 6-digit code</FormField.Label>
          <FormField.Control>
            <InputTypeIn
              value={code}
              onChange={(e) => setCode(e.target.value)}
              placeholder="000000"
              data-testid="otp-code"
              showClearButton={false}
            />
          </FormField.Control>
          <Button
            disabled={isWorking || code.trim().length !== 6}
            onClick={onVerify}
            width="full"
            rightIcon={SvgArrowRightCircle}
          >
            Sign In
          </Button>
          <button
            type="button"
            className="text-xs text-action-link-05 mx-auto"
            onClick={() => {
              setStep("email");
              setCode("");
              setError("");
            }}
          >
            Use a different email
          </button>
        </FormField>
      )}
      {error && <p className="text-sm text-status-error-05">{error}</p>}
    </div>
  );
}
