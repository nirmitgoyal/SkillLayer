import type { SkillListItem } from "@skilllayer/contracts";

type SkillStatusPillProps = {
  status: SkillListItem["status"];
};

const statusLabels: Record<SkillListItem["status"], string> = {
  update_pending: "Update pending",
  update_received: "Update received",
  validation_pending: "Validation pending",
  validation_failed: "Validation failed",
  sync_failed: "Sync failed",
  update_accepted: "Update accepted",
  update_closed: "Update closed"
};

const statusTones: Record<SkillListItem["status"], "amber" | "green" | "red"> = {
  update_pending: "amber",
  update_received: "green",
  validation_pending: "amber",
  validation_failed: "red",
  sync_failed: "red",
  update_accepted: "green",
  update_closed: "red"
};

export function SkillStatusPill({ status }: SkillStatusPillProps) {
  const tone = statusTones[status];

  return <span className={`status-pill status-pill--${tone}`}>{statusLabels[status]}</span>;
}
