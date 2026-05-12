import type { SkillListItem } from "@skilllayer/contracts";

type SkillStatusPillProps = {
  status: SkillListItem["status"];
};

const statusLabels: Record<SkillListItem["status"], string> = {
  validation_pending: "Validation pending",
  validation_failed: "Validation failed",
  validation_passed: "Validation passed",
  pr_open: "PR open",
  updated_from_pr: "Updated from PR",
  merged: "Merged",
  closed: "Closed"
};

const statusTones: Record<SkillListItem["status"], "amber" | "green" | "red"> = {
  validation_pending: "amber",
  validation_failed: "red",
  validation_passed: "green",
  pr_open: "amber",
  updated_from_pr: "green",
  merged: "green",
  closed: "red"
};

export function SkillStatusPill({ status }: SkillStatusPillProps) {
  const tone = statusTones[status];

  return <span className={`status-pill status-pill--${tone}`}>{statusLabels[status]}</span>;
}
