"use client";

import { useState } from "react";
import { Button } from "@opal/components";
import { SvgArrowRightCircle, SvgCheckCircle } from "@opal/icons";
import Text from "@/refresh-components/texts/Text";
import InputTypeIn from "@/refresh-components/inputs/InputTypeIn";
import { toast } from "@/hooks/useToast";

type Status = "ready" | "submitting" | "submitted" | "error";

interface RequestAccessPanelProps {
  // Pre-filled rejected email. Pass an empty string when the rejected email
  // cannot be recovered (e.g. OAuth redirect did not carry it); the panel
  // then renders an editable email field so the user can type it in.
  email: string;
  onChangeEmail?: () => void;
}

export default function RequestAccessPanel({
  email,
  onChangeEmail,
}: RequestAccessPanelProps) {
  const [status, setStatus] = useState<Status>("ready");
  const [editableEmail, setEditableEmail] = useState<string>("");
  const [errorMsg, setErrorMsg] = useState<string>("");

  const editing = !email;
  const submittedEmail = (email || editableEmail).trim().toLowerCase();
  const canSubmit =
    status !== "submitting" &&
    submittedEmail.length > 0 &&
    submittedEmail.includes("@");

  async function submit() {
    setStatus("submitting");
    setErrorMsg("");
    try {
      const res = await fetch("/api/auth/request-access", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: submittedEmail }),
      });
      if (res.ok) {
        setStatus("submitted");
        toast.success("Access request sent.");
        return;
      }
      const body = await res.json().catch(() => ({}));
      if (res.status === 429) {
        setErrorMsg("Too many requests. Please try again later.");
      } else if (typeof body?.detail === "string" && body.detail) {
        setErrorMsg(body.detail);
      } else {
        setErrorMsg("Could not send your request. Please try again.");
      }
      setStatus("error");
    } catch {
      setErrorMsg("Network error. Please try again.");
      setStatus("error");
    }
  }

  if (status === "submitted") {
    return (
      <div className="flex flex-col gap-3 items-start w-full">
        <div className="flex items-center gap-2">
          <SvgCheckCircle className="text-status-success-05" />
          <Text mainUiAction text05>
            Your request has been sent.
          </Text>
        </div>
        <Text secondaryBody text03>
          An administrator will follow up with you shortly.
        </Text>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3 w-full">
      {editing ? (
        <>
          <Text mainUiBody text05>
            This email is not on the allow-list for this workspace.
          </Text>
          <Text secondaryBody text03>
            Enter the email you tried to sign up with and an administrator will
            follow up.
          </Text>
          <InputTypeIn
            value={editableEmail}
            onChange={(e) => setEditableEmail(e.target.value)}
            placeholder="email@yourcompany.com"
            type="email"
            data-testid="request-access-email"
          />
        </>
      ) : (
        <>
          <Text mainUiBody text05>
            <strong>{email}</strong> is not on the allow-list for this
            workspace.
          </Text>
          <Text secondaryBody text03>
            Request access and an administrator will follow up.
          </Text>
        </>
      )}

      <Button
        onClick={submit}
        disabled={!canSubmit}
        width="full"
        rightIcon={SvgArrowRightCircle}
        data-testid="request-access-submit"
      >
        {status === "submitting" ? "Sending..." : "Request Access"}
      </Button>

      {onChangeEmail && !editing && (
        <Button onClick={onChangeEmail} width="full" prominence="tertiary">
          Use a different email
        </Button>
      )}

      {status === "error" && (
        <Text secondaryBody className="text-status-error-05">
          {errorMsg}
        </Text>
      )}
    </div>
  );
}
