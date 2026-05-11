import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { parseSkillFolderUpdate, type SkillFolderUpdate } from "../../../../packages/contracts/src/index.js";
import { requiredFolderFiles } from "../../../../packages/contracts/src/folder-files.js";
import { sha256NormalizedText } from "../../../../src/lead-qualification/hash.js";

const __filename = fileURLToPath(import.meta.url);
const __dirname = dirname(__filename);

function readSyntheticFixture(fileName: (typeof requiredFolderFiles)[number]): string {
  return readFileSync(resolve(__dirname, "../../../../fixtures", "lead-qualification", "valid", fileName), "utf8");
}

export function buildSyntheticSkillFolderUpdate(): SkillFolderUpdate {
  const files = {
    "README.md": readSyntheticFixture("README.md"),
    "current_flow_audit.md": readSyntheticFixture("current_flow_audit.md"),
    "skill_contract.json": readSyntheticFixture("skill_contract.json"),
    "scenarios.json": readSyntheticFixture("scenarios.json"),
    "approval.md": readSyntheticFixture("approval.md")
  };
  const changedFiles = ["skill_contract.json", "scenarios.json"] as const;
  const mapping = {
    state: "mapped_with_warnings" as const,
    affected_rule_ids: ["budget.monthly_gbp"],
    warnings: ["missing_edge_case" as const]
  };
  const coverage = {
    chat_surface: "incomplete" as const,
    voice_surface: "incomplete" as const
  };
  const scenarioEvidence = [
    {
      scenario_id: "scenario.invalid_budget.chat",
      title: "Chat invalid budget response",
      state: "updated_expected_outcome" as const,
      reason: "Chat budget scenario covers the updated monthly budget rule."
    },
    {
      scenario_id: "scenario.invalid_budget.voice",
      title: "Voice invalid budget response",
      state: "updated_expected_outcome" as const,
      reason: "Voice budget scenario covers the updated monthly budget rule."
    }
  ];

  return parseSkillFolderUpdate({
    schema_version: "skill_folder_update.v0",
    org_id: "org.synthetic",
    review_id: "review.budget.2026-05-11",
    folder_label: "Lead_Qualification_Skill",
    source_summary: {
      source_summary_id: "source.summary.budget.2026-05-11",
      source_system: "CRM",
      change_kind: "budget_rule_update",
      received_at: "2026-05-11T04:00:00.000Z",
      affected_business_area: "lead_qualification",
      sanitized_reason: "Accommodation budget rule changed upstream"
    },
    previous_hash: sha256NormalizedText("org.synthetic:lead_qualification:budget.monthly_gbp:previous"),
    update_hash: sha256NormalizedText(
      JSON.stringify({ files, changed_files: changedFiles, mapping, coverage, scenario_evidence: scenarioEvidence })
    ),
    files,
    changed_files: changedFiles,
    mapping,
    coverage,
    scenario_evidence: scenarioEvidence
  });
}
