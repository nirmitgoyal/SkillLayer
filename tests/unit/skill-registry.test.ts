import { describe, expect, it } from "vitest";
import { ValidationFailureError } from "@/lib/domain/errors";
import { buildRefundSkill, compileSkillToYaml } from "@/lib/skills/schema";
import {
  commitSkillDraft,
  listSkillRegistryRows,
  saveSkillDraft,
} from "@/lib/skills/registry";
import { createDemoRepository } from "@/lib/storage/demo-repository";

const refundSkillId = "customer_ops.refunds.handle_refund_request";

describe("skill registry persistence", () => {
  it("stores one mutable non-retrievable draft row per skill", async () => {
    const repository = createDemoRepository();

    await saveSkillDraft(repository, {
      skillId: refundSkillId,
      yaml: compileSkillToYaml(buildRefundSkill("draft", "draft")),
      title: "Draft refund flow",
      owner: "Support Ops Lead",
      domain: "Customer Operations",
      ownerId: null,
    });
    const updatedDraft = await saveSkillDraft(repository, {
      skillId: refundSkillId,
      yaml: compileSkillToYaml(buildRefundSkill("draft", "draft")),
      title: "Updated draft refund flow",
      owner: "Support Ops Lead",
      domain: "Customer Operations",
      ownerId: null,
    });

    const versions = await repository.listSkillVersions();
    const draftVersions = versions.filter(
      (version) => version.skillId === refundSkillId && version.version === "draft",
    );
    const registryRows = await listSkillRegistryRows(repository);
    const registryRow = registryRows.find((row) => row.id === refundSkillId);

    expect(updatedDraft.retrievable).toBe(false);
    expect(draftVersions).toHaveLength(1);
    expect(registryRow).toMatchObject({
      title: "Updated draft refund flow",
      version: "draft",
      status: "draft",
      retrievable: false,
    });
  });

  it("commits a draft into the next approved DB version and removes the draft", async () => {
    const repository = createDemoRepository();
    await saveSkillDraft(repository, {
      skillId: refundSkillId,
      yaml: compileSkillToYaml(buildRefundSkill("draft", "draft")),
      title: "Handle customer refund request",
      owner: "Support Ops Lead",
      domain: "Customer Operations",
      ownerId: null,
    });

    const committed = await commitSkillDraft(repository, {
      skillId: refundSkillId,
      title: "Handle customer refund request",
      owner: "Support Ops Lead",
      domain: "Customer Operations",
      now: () => new Date("2026-04-30T14:09:04.000Z"),
    });

    const versions = await repository.listSkillVersions();
    const draftVersion = versions.find(
      (version) => version.skillId === refundSkillId && version.version === "draft",
    );
    const approvedVersions = versions.filter(
      (version) => version.skillId === refundSkillId && version.status === "approved",
    );

    expect(committed).toMatchObject({
      version: "1.0.1",
      status: "approved",
      retrievable: true,
    });
    expect(committed.compiledYaml).toContain("1.0.1");
    expect(draftVersion).toBeUndefined();
    expect(approvedVersions.map((version) => version.version)).toEqual(["1.0.0", "1.0.1"]);
  });

  it("rejects YAML whose skill id does not match the route id", async () => {
    const repository = createDemoRepository();
    const skill = buildRefundSkill("draft", "draft");
    const mismatchedSkill = {
      skill: {
        ...skill.skill,
        id: "customer_ops.refunds.other_refund_skill",
      },
    };

    await expect(
      saveSkillDraft(repository, {
        skillId: refundSkillId,
        yaml: compileSkillToYaml(mismatchedSkill),
        title: null,
        owner: null,
        domain: null,
        ownerId: null,
      }),
    ).rejects.toBeInstanceOf(ValidationFailureError);
  });
});
