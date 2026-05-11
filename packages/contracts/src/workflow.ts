import type { SubmitBlockerCode } from "./blockers.js";
import type { RoleName } from "./roles.js";

export const reviewStates = [
  "updated",
  "dev_draft",
  "submitted",
  "changes_requested",
  "approved",
  "stale_after_update"
] as const;
export type ReviewState = (typeof reviewStates)[number];

export const commandFailureCodes = [
  "Unauthenticated",
  "Forbidden",
  "InvalidInput",
  "NotFound",
  "Conflict",
  "SubmitBlocked",
  "UnsafeInput"
] as const;

export type CommandFailureCode = (typeof commandFailureCodes)[number];

export type AuthContext = {
  userId: string;
  orgId: string;
  roles: RoleName[];
};

export type SubmitBlocker = {
  code: SubmitBlockerCode;
  message: string;
};

export type ReviewAuditEvent = {
  id: string;
  reviewId: string;
  actorUserId: string;
  action:
    | "import_update"
    | "save_draft"
    | "submit"
    | "comment"
    | "approve"
    | "request_changes"
    | "export_approval_artifact"
    | "role_change"
    | "security_reject";
  createdAt: string;
  summary: string;
};

export type CommandResult<T> =
  | { ok: true; value: T; auditEvent: ReviewAuditEvent }
  | { ok: false; code: CommandFailureCode; message: string; auditEvent?: ReviewAuditEvent };
