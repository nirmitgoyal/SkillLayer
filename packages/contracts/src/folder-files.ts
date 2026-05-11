export const requiredFolderFiles = [
  "README.md",
  "current_flow_audit.md",
  "skill_contract.json",
  "scenarios.json",
  "approval.md"
] as const;

export const editableFolderFiles = ["README.md", "current_flow_audit.md", "skill_contract.json", "scenarios.json"] as const;
export const readOnlyFolderFiles = ["approval.md"] as const;

export type RequiredFolderFile = (typeof requiredFolderFiles)[number];
export type EditableFolderFile = (typeof editableFolderFiles)[number];
