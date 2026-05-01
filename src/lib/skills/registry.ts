import { ValidationFailureError } from "@/lib/domain/errors";
import type { SkillFile, SkillStatus, SkillVersionRecord } from "@/lib/domain/types";
import { compileSkillToYaml, parseSkillYaml } from "@/lib/skills/schema";
import type { SkillLayerRepository } from "@/lib/storage/repository";

export interface SkillRegistryRow {
  id: string;
  title: string;
  domain: string;
  version: string;
  status: SkillStatus;
  owner: string;
  retrievable: boolean;
  usage: string;
  freshness: "Current" | "Stale";
  compiledYaml: string;
}

export interface SkillMetadataInput {
  title: string | null;
  owner: string | null;
  domain: string | null;
}

export interface SaveSkillDraftArgs extends SkillMetadataInput {
  skillId: string;
  yaml: string;
  ownerId: string | null;
}

export interface CommitSkillDraftArgs extends SkillMetadataInput {
  skillId: string;
  now: () => Date;
}

type SemanticVersion = readonly [number, number, number];

function nonEmptyText(value: string | null): string | null {
  const trimmedValue = value?.trim();
  return trimmedValue && trimmedValue.length > 0 ? trimmedValue : null;
}

function requireMatchingSkillId(routeSkillId: string, skill: SkillFile): void {
  if (skill.skill.id !== routeSkillId) {
    throw new ValidationFailureError("Skill YAML id must match the route skill id", {
      routeSkillId,
      yamlSkillId: skill.skill.id,
    });
  }
}

function updateSkillFile(
  skill: SkillFile,
  args: SkillMetadataInput & { status: SkillStatus; version: string },
): SkillFile {
  const title = nonEmptyText(args.title) ?? skill.skill.title;
  const domain = nonEmptyText(args.domain) ?? skill.skill.domain;
  const ownerName = nonEmptyText(args.owner) ?? skill.skill.owner.name;
  return {
    skill: {
      ...skill.skill,
      title,
      domain,
      version: args.version,
      status: args.status,
      owner: {
        ...skill.skill.owner,
        name: ownerName,
      },
    },
  };
}

function skillVersionRecordId(skillId: string, version: string): string {
  const skillPart = skillId.replace(/[^a-zA-Z0-9]+/gu, "_").replace(/^_+|_+$/gu, "");
  const versionPart = version.replace(/[^a-zA-Z0-9]+/gu, "_").replace(/^_+|_+$/gu, "");
  return `skillver_${skillPart}_${versionPart}`;
}

function parseSemanticVersion(version: string): SemanticVersion | null {
  const match = /^(\d+)\.(\d+)\.(\d+)$/u.exec(version);
  if (!match) {
    return null;
  }
  return [Number(match[1]), Number(match[2]), Number(match[3])];
}

function compareSemanticVersions(left: SemanticVersion, right: SemanticVersion): number {
  for (let index = 0; index < left.length; index += 1) {
    const delta = left[index] - right[index];
    if (delta !== 0) {
      return delta;
    }
  }
  return 0;
}

function nextPatchVersion(versions: SkillVersionRecord[]): string {
  const parsedVersions = versions
    .filter((version) => version.version !== "draft")
    .map((version) => parseSemanticVersion(version.version))
    .filter((version): version is SemanticVersion => version !== null)
    .sort(compareSemanticVersions);
  const latestVersion = parsedVersions.at(-1);
  if (!latestVersion) {
    return "1.0.0";
  }
  return `${latestVersion[0]}.${latestVersion[1]}.${latestVersion[2] + 1}`;
}

function isLatestVersion(left: SkillVersionRecord, right: SkillVersionRecord): number {
  const leftParsed = parseSemanticVersion(left.version);
  const rightParsed = parseSemanticVersion(right.version);
  if (leftParsed && rightParsed) {
    return compareSemanticVersions(leftParsed, rightParsed);
  }
  return left.version.localeCompare(right.version);
}

function visibleVersionForSkill(versions: SkillVersionRecord[]): SkillVersionRecord {
  const draftVersion = versions.find(
    (version) => version.version === "draft" && version.status === "draft",
  );
  if (draftVersion) {
    return draftVersion;
  }
  const sortedVersions = [...versions].sort(isLatestVersion);
  const visibleVersion = sortedVersions.at(-1);
  if (!visibleVersion) {
    throw new ValidationFailureError("Skill registry row cannot be built without versions", {
      versionCount: versions.length,
    });
  }
  return visibleVersion;
}

export function skillVersionToRegistryRow(version: SkillVersionRecord): SkillRegistryRow {
  return {
    id: version.skillId,
    title: version.skill.skill.title,
    domain: version.skill.skill.domain,
    version: version.version,
    status: version.status,
    owner: version.skill.skill.owner.name,
    retrievable: version.status === "approved",
    usage: version.status === "approved" ? "0 retrievals" : "Not retrievable by agents",
    freshness: version.status === "stale" ? "Stale" : "Current",
    compiledYaml: version.compiledYaml,
  };
}

export async function listSkillRegistryRows(
  repository: SkillLayerRepository,
): Promise<SkillRegistryRow[]> {
  const versions = await repository.listSkillVersions();
  const versionsBySkillId = new Map<string, SkillVersionRecord[]>();
  for (const version of versions) {
    versionsBySkillId.set(version.skillId, [
      ...(versionsBySkillId.get(version.skillId) ?? []),
      version,
    ]);
  }
  return [...versionsBySkillId.values()]
    .map((skillVersions) => skillVersionToRegistryRow(visibleVersionForSkill(skillVersions)))
    .sort((left, right) => left.title.localeCompare(right.title));
}

export async function saveSkillDraft(
  repository: SkillLayerRepository,
  args: SaveSkillDraftArgs,
): Promise<SkillRegistryRow> {
  const parsedSkill = parseSkillYaml(args.yaml);
  requireMatchingSkillId(args.skillId, parsedSkill);
  const draftSkill = updateSkillFile(parsedSkill, {
    title: args.title,
    owner: args.owner,
    domain: args.domain,
    status: "draft",
    version: "draft",
  });
  const compiledYaml = compileSkillToYaml(draftSkill);
  const savedVersion = await repository.saveSkillVersion({
    id: skillVersionRecordId(args.skillId, "draft"),
    skillId: args.skillId,
    version: "draft",
    status: "draft",
    ownerId: args.ownerId,
    compiledYaml,
    approvedAt: null,
    expiresAt: draftSkill.skill.freshness.expires_at,
    skill: draftSkill,
  });
  return skillVersionToRegistryRow(savedVersion);
}

export async function commitSkillDraft(
  repository: SkillLayerRepository,
  args: CommitSkillDraftArgs,
): Promise<SkillRegistryRow> {
  const versions = (await repository.listSkillVersions()).filter(
    (version) => version.skillId === args.skillId,
  );
  const draftVersion = versions.find(
    (version) => version.version === "draft" && version.status === "draft",
  );
  if (!draftVersion) {
    throw new ValidationFailureError("Draft skill version must exist before commit", {
      skillId: args.skillId,
    });
  }
  const approvedVersion = nextPatchVersion(versions);
  const approvedSkill = updateSkillFile(draftVersion.skill, {
    title: args.title,
    owner: args.owner,
    domain: args.domain,
    status: "approved",
    version: approvedVersion,
  });
  const compiledYaml = compileSkillToYaml(approvedSkill);
  const savedVersion = await repository.saveSkillVersion({
    id: skillVersionRecordId(args.skillId, approvedVersion),
    skillId: args.skillId,
    version: approvedVersion,
    status: "approved",
    ownerId: draftVersion.ownerId,
    compiledYaml,
    approvedAt: args.now().toISOString(),
    expiresAt: approvedSkill.skill.freshness.expires_at,
    skill: approvedSkill,
  });
  await repository.deleteSkillVersion(args.skillId, "draft");
  return skillVersionToRegistryRow(savedVersion);
}
