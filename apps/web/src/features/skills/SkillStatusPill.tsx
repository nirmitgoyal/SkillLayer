import type { SkillListItem } from "@skilllayer/contracts";

type SkillStatusPillProps = {
  status: SkillListItem["status"];
};

const statusLabels: Record<SkillListItem["status"], string> = {
  update_pending: "Update pending",
  update_received: "Update received",
  update_accepted: "Update accepted",
  update_closed: "Update closed"
};

const statusTones: Record<SkillListItem["status"], "amber" | "green" | "red"> = {
  update_pending: "amber",
  update_received: "green",
  update_accepted: "green",
  update_closed: "red"
};

export function SkillStatusPill({ status }: SkillStatusPillProps) {
  const tone = statusTones[status];

  return <span className={`status-pill status-pill--${tone}`}>{statusLabels[status]}</span>;
}
