import { describe, expect, it } from "vitest";

import {
  downstreamSurfaceIds,
  downstreamSurfaceLabels,
  editableFolderFiles,
  parseSkillListItem,
  parseSkillsTabResponse,
  readOnlyFolderFiles,
  requiredFolderFiles,
  reviewStates,
  skillListItemStatuses,
  submitBlockerCodes,
  type DownstreamSurfaceSummary,
  type ReviewDetail,
  type ReviewQueueItem,
  type SkillListItem
} from "../../packages/contracts/src/index.js";

const files = {
  "README.md": "# Lead Qualification\n",
  "current_flow_audit.md": "# Current flow\n",
  "skill_contract.json": "{}\n",
  "scenarios.json": "{}\n",
  "approval.md": "# Approval\n"
};

describe("impact review read model contracts", () => {
  it("types each downstream surface id to its exact safe label", () => {
    const chatSurface = {
      id: "chat_surface",
      label: "Chat surface",
      coverage: "complete"
    } satisfies DownstreamSurfaceSummary;

    const unsafeSurface = {
      id: "chat_surface",
      // @ts-expect-error Chat surface summaries must use the exact safe display label.
      label: "n8n chatbot",
      coverage: "complete"
    } satisfies DownstreamSurfaceSummary;

    expect(chatSurface.label).toBe(downstreamSurfaceLabels.chat_surface);
    expect(unsafeSurface.label).toBe("n8n chatbot");
  });

  it("keeps folder and downstream registries deterministic", () => {
    expect(requiredFolderFiles).toEqual([
      "README.md",
      "current_flow_audit.md",
      "skill_contract.json",
      "scenarios.json",
      "approval.md"
    ]);
    expect(editableFolderFiles).toEqual(["README.md", "current_flow_audit.md", "skill_contract.json", "scenarios.json"]);
    expect(readOnlyFolderFiles).toEqual(["approval.md"]);
    expect(downstreamSurfaceIds).toEqual(["chat_surface", "voice_surface"]);
    expect(downstreamSurfaceLabels).toEqual({
      chat_surface: "Chat surface",
      voice_surface: "Voice surface"
    });
  });

  it("keeps workflow and blocker registries deterministic", () => {
    expect(reviewStates).toEqual([
      "updated",
      "dev_draft",
      "submitted",
      "changes_requested",
      "approved",
      "stale_after_update"
    ]);
    expect(submitBlockerCodes).toEqual([
      "MissingSavedDraft",
      "ValidationFailed",
      "MissingScenarioCoverage",
      "MappingAmbiguous",
      "MappingUnmapped",
      "StaleContentHash",
      "UnsafeSourceSummary",
      "UnknownReference",
      "WrongRole",
      "WrongState"
    ]);
  });

  it("allows queue DTOs with UI-safe downstream surface labels only", () => {
    const queueItem = {
      reviewId: "review.budget.2026-05-11",
      folderLabel: "Lead_Qualification_Skill",
      state: "updated",
      blockerSummary: "Missing scenario coverage",
      updatedAt: "2026-05-11T04:00:00.000Z",
      roleAction: "edit_draft",
      downstreamSurfaces: [
        { id: "chat_surface", label: downstreamSurfaceLabels.chat_surface, coverage: "incomplete" },
        { id: "voice_surface", label: downstreamSurfaceLabels.voice_surface, coverage: "incomplete" }
      ]
    } satisfies ReviewQueueItem;

    expect(JSON.stringify(queueItem).toLowerCase()).not.toContain("n8n");
    expect(JSON.stringify(queueItem).toLowerCase()).not.toContain("elevenlabs");
  });

  it("allows detail DTOs with editable and read-only file partitions", () => {
    const detail = {
      reviewId: "review.budget.2026-05-11",
      folderLabel: "Lead_Qualification_Skill",
      state: "dev_draft",
      currentVersionId: "version.1",
      versionNumber: 1,
      contentHash: "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
      selectedFile: "skill_contract.json",
      files,
      editableFiles: ["README.md", "current_flow_audit.md", "skill_contract.json", "scenarios.json"],
      readOnlyFiles: [{ file: "approval.md", reason: "Approval file is generated from validated review state." }],
      diff: [{ file: "skill_contract.json", added: 2, removed: 1, changed: true }],
      validation: {
        status: "failed",
        generatedAt: "2026-05-11T04:01:00.000Z",
        blockerCodes: ["MissingScenarioCoverage"]
      },
      submitReadiness: {
        ready: false,
        blockers: [{ code: "MissingScenarioCoverage", message: "Scenario coverage is incomplete." }]
      },
      comments: [
        {
          id: "comment.1",
          authorName: "Dev Reviewer",
          body: "Need to add missing budget scenario coverage.",
          createdAt: "2026-05-11T04:02:00.000Z"
        }
      ],
      approvalDecision: { state: "none" },
      approvalArtifact: { available: false },
      allowedActions: ["save_draft", "submit", "comment"]
    } satisfies ReviewDetail;

    expect(detail.editableFiles).not.toContain("approval.md");
    expect(detail.readOnlyFiles).toEqual([{ file: "approval.md", reason: "Approval file is generated from validated review state." }]);
  });
});

describe("PR-backed skills tab read model contracts", () => {
  const skillListItem = {
    displayName: "Lead_Qualification_Skill",
    status: "update_received",
    updatedAt: "2026-05-12T04:05:00.000Z"
  } satisfies SkillListItem;

  it("accepts names-only skill rows with update status", () => {
    expect(parseSkillListItem(skillListItem)).toEqual(skillListItem);
    expect(parseSkillsTabResponse({ items: [skillListItem] })).toEqual({ items: [skillListItem] });
    expect(skillListItemStatuses).toContain(skillListItem.status);
  });

  it("keeps PR metadata out of Skills tab responses", () => {
    expect(() =>
      parseSkillListItem({
        ...skillListItem,
        agentSkillName: "lead-qualification-skill",
        repoFullName: "skilllayer-synthetic/private-skills"
      })
    ).toThrow();

    expect(() =>
      parseSkillListItem({
        ...skillListItem,
        repoFullName: "skilllayer-synthetic/private-skills"
      })
    ).toThrow();

    expect(() =>
      parseSkillListItem({
        ...skillListItem,
        prNumber: 42,
        prUrl: "https://github.com/skilllayer-synthetic/private-skills/pull/42",
        branchName: "skilllayer/update-update-budget",
        headSha: "1111111111111111111111111111111111111111",
        latestObservedPrHeadSha: "abc1234def5678",
        latestObservedPrBaseSha: "1111111"
      })
    ).toThrow();
  });

  it("rejects raw folder file maps in Skills tab responses", () => {
    expect(() =>
      parseSkillsTabResponse({
        items: [
          {
            ...skillListItem,
            files: {
              "README.md": "# Lead Qualification\n",
              "skill_contract.json": "{}\n"
            }
          }
        ]
      })
    ).toThrow();
  });

  it("does not require role or approval action fields on Skills tab rows", () => {
    expect(parseSkillListItem(skillListItem)).not.toHaveProperty("roleAction");
    expect(parseSkillListItem(skillListItem)).not.toHaveProperty("allowedActions");
    expect(parseSkillListItem(skillListItem)).not.toHaveProperty("approvalDecision");
  });

  it("rejects legacy role and approval fields when they are present", () => {
    expect(() =>
      parseSkillListItem({
        ...skillListItem,
        roleAction: "edit_draft"
      })
    ).toThrow();

    expect(() =>
      parseSkillListItem({
        ...skillListItem,
        allowedActions: ["approve"]
      })
    ).toThrow();
  });
});
