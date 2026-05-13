import { mkdir, mkdtemp, rm, symlink, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { deflateRawSync } from "node:zlib";
import { afterEach, describe, expect, it } from "vitest";
import { validateAgentSkillFolder, validateAgentSkillZip } from "../../src/agent-skills/package-validator.js";

const cleanupPaths: string[] = [];

afterEach(async () => {
  for (const path of cleanupPaths.splice(0).reverse()) {
    await rm(path, { recursive: true, force: true });
  }
});

describe("agent skill package validator", () => {
  it("passes the synthetic lead-qualification-skill fixture", async () => {
    const result = await validateAgentSkillFolder("fixtures/agent-skills/valid/lead-qualification-skill");

    expect(result.status).toBe("passed");
    expect(result.issues).toEqual([]);
    expect(result.summary).toMatchObject({
      kind: "folder",
      skill_folder_name: "lead-qualification-skill",
      file_count: 2,
      directory_count: 1
    });
    expect(result.summary.validation_check_ids).toContain("summary_contract");
    expect(JSON.stringify(result)).not.toContain("Updates and validates University Living");
  });

  it("fails an existing empty folder because SKILL.md is required at the root", async () => {
    const root = await mkdtemp(join(tmpdir(), "agent-skill-empty-"));
    cleanupPaths.push(root);
    const folder = join(root, "empty-skill");
    await mkdir(folder);

    const result = await validateAgentSkillFolder(folder);

    expect(result.status).toBe("failed");
    expect(result.issues.some((issue) => issue.code === "MissingSkillMd" && issue.check_id === "skill_md")).toBe(true);
    expect(result.checks.find((check) => check.check_id === "skill_md")?.status).toBe("failed");
  });

  it("returns spec warnings for legacy Lead_Qualification_Skill outside strict mode", async () => {
    const result = await validateAgentSkillFolder("fixtures/agent-skills/legacy/Lead_Qualification_Skill");

    expect(result.status).toBe("passed");
    expect(result.issues.map((issue) => [issue.code, issue.severity])).toEqual([
      ["LegacySkillFolderName", "warning"],
      ["InvalidSkillName", "warning"]
    ]);
    expect(result.checks.find((check) => check.check_id === "skill_root")?.status).toBe("warning");
    expect(result.checks.find((check) => check.check_id === "name")?.status).toBe("warning");
  });

  it("fails legacy Lead_Qualification_Skill in strict mode", async () => {
    const result = await validateAgentSkillFolder("fixtures/agent-skills/legacy/Lead_Qualification_Skill", { strict: true });

    expect(result.status).toBe("failed");
    expect(result.issues.map((issue) => [issue.code, issue.severity])).toEqual([
      ["LegacySkillFolderName", "error"],
      ["InvalidSkillName", "error"]
    ]);
  });

  it("rejects nested symlinks inside allowed directories", async () => {
    const root = await mkdtemp(join(tmpdir(), "agent-skill-symlink-"));
    cleanupPaths.push(root);
    const folder = join(root, "lead-qualification-skill");
    await mkdir(join(folder, "resources"), { recursive: true });
    await writeFile(join(folder, "SKILL.md"), validSkillMd());
    await symlink(join("..", "SKILL.md"), join(folder, "resources", "linked.md"));

    const result = await validateAgentSkillFolder(folder);

    expect(result.status).toBe("failed");
    expect(result.summary).toMatchObject({
      kind: "folder",
      skill_folder_name: "lead-qualification-skill",
      file_count: 1,
      directory_count: 1
    });
    expect(result.issues).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          code: "AgentSkillSymlinkRejected",
          check_id: "allowed_entries",
          file: "resources/linked.md"
        })
      ])
    );
  });

  it("fails ZIP archives with loose root files", () => {
    const zip = createStoredZip([
      { path: "SKILL.md", content: "synthetic loose root file\n" },
      { path: "resources/policy.md", content: "synthetic policy\n" }
    ]);

    const result = validateAgentSkillZip(zip);

    expect(result.status).toBe("failed");
    expect(result.issues.some((issue) => issue.code === "LooseRootSkillMd")).toBe(true);
    expect(result.issues.some((issue) => issue.code === "InvalidZipSkillRoot")).toBe(true);
  });

  it("passes ZIP archives that contain the skill folder root", () => {
    const zip = createStoredZip([
      { path: "lead-qualification-skill/SKILL.md", content: validSkillMd() },
      { path: "lead-qualification-skill/resources/lead-qualification-policy.md", content: "synthetic policy\n" }
    ]);

    const result = validateAgentSkillZip(zip);

    expect(result.status).toBe("passed");
    expect(result.issues).toEqual([]);
    expect(result.summary).toMatchObject({
      kind: "zip",
      skill_folder_name: "lead-qualification-skill",
      file_count: 2,
      directory_count: 0
    });
  });

  it("fails ZIP archives with duplicate normalized entry paths", () => {
    const zip = createStoredZip([
      { path: "lead-qualification-skill/SKILL.md", content: validSkillMd() },
      { path: "lead-qualification-skill/SKILL.md", content: "not the validated skill metadata\n" },
      { path: "lead-qualification-skill/resources/lead-qualification-policy.md", content: "synthetic policy\n" }
    ]);

    const result = validateAgentSkillZip(zip);

    expect(result.status).toBe("failed");
    expect(result.issues.some((issue) => issue.code === "DuplicateZipEntryPath" && issue.check_id === "zip_structure")).toBe(true);
    expect(JSON.stringify(result)).not.toContain("not the validated skill metadata");
  });

  it("fails empty ZIP archives", () => {
    const result = validateAgentSkillZip(createStoredZip([]));

    expect(result.status).toBe("failed");
    expect(result.issues.some((issue) => issue.code === "EmptyZipArchive" && issue.check_id === "skill_root")).toBe(true);
  });

  it("fails ZIP archives when SKILL.md frontmatter is invalid", () => {
    const zip = createStoredZip([
      { path: "lead-qualification-skill/SKILL.md", content: "synthetic skill metadata\n" },
      { path: "lead-qualification-skill/resources/lead-qualification-policy.md", content: "synthetic policy\n" }
    ]);

    const result = validateAgentSkillZip(zip);

    expect(result.status).toBe("failed");
    expect(result.issues.some((issue) => issue.code === "MissingSkillMdFrontmatter" && issue.check_id === "frontmatter")).toBe(true);
    expect(JSON.stringify(result)).not.toContain("synthetic skill metadata");
  });

  it("fails ZIP archives with unsupported entries inside the skill folder", () => {
    const zip = createStoredZip([
      { path: "lead-qualification-skill/SKILL.md", content: validSkillMd() },
      { path: "lead-qualification-skill/raw-notes.md", content: "synthetic notes in an unsupported root file\n" }
    ]);

    const result = validateAgentSkillZip(zip);

    expect(result.status).toBe("failed");
    expect(result.issues.some((issue) => issue.code === "UnexpectedPackageEntry" && issue.check_id === "allowed_entries")).toBe(true);
  });

  it("fails ZIP archives with path traversal inside an allowed directory", () => {
    const zip = createStoredZip([
      { path: "lead-qualification-skill/SKILL.md", content: validSkillMd() },
      { path: "lead-qualification-skill/resources/../../outside.md", content: "synthetic escaped notes\n" }
    ]);

    const result = validateAgentSkillZip(zip);

    expect(result.status).toBe("failed");
    expect(result.issues.some((issue) => issue.code === "UnsafeZipEntryPath" && issue.check_id === "zip_structure")).toBe(true);
  });

  it("fails ZIP archives when the local header path disagrees with the central directory", () => {
    const zip = createStoredZip([
      { path: "lead-qualification-skill/SKILL.md", content: validSkillMd() },
      {
        path: "lead-qualification-skill/resources/lead-qualification-policy.md",
        localPath: "lead-qualification-skill/resources/../../outside.md",
        content: "synthetic policy\n"
      }
    ]);

    const result = validateAgentSkillZip(zip);

    expect(result.status).toBe("failed");
    expect(result.issues.some((issue) => issue.code === "UnreadableZipEntry" && issue.check_id === "zip_structure")).toBe(true);
  });

  it("passes ZIP archives with binary-looking files in allowed asset directories", () => {
    const zip = createStoredZip([
      { path: "lead-qualification-skill/SKILL.md", content: validSkillMd() },
      { path: "lead-qualification-skill/assets/logo.bin", content: Buffer.from([0, 1, 2, 3]) }
    ]);

    const result = validateAgentSkillZip(zip);

    expect(result.status).toBe("passed");
    expect(result.issues).toEqual([]);
  });

  it("fails text-bearing ZIP entries with malformed UTF-8 bytes", () => {
    const zip = createStoredZip([
      { path: "lead-qualification-skill/SKILL.md", content: validSkillMd() },
      { path: "lead-qualification-skill/resources/malformed-policy.md", content: Buffer.from([0xc3, 0x28]) }
    ]);

    const result = validateAgentSkillZip(zip);

    expect(result.status).toBe("failed");
    expect(result.issues.some((issue) => issue.code === "BinaryZipEntry" && issue.check_id === "pii_scan")).toBe(true);
  });

  it("skips malformed UTF-8 bytes in allowed asset files", () => {
    const zip = createStoredZip([
      { path: "lead-qualification-skill/SKILL.md", content: validSkillMd() },
      { path: "lead-qualification-skill/assets/logo.bin", content: Buffer.from([0xc3, 0x28]) }
    ]);

    const result = validateAgentSkillZip(zip);

    expect(result.status).toBe("passed");
    expect(result.issues).toEqual([]);
  });

  it("fails closed for oversized text-bearing ZIP entries", () => {
    const zip = createStoredZip([
      { path: "lead-qualification-skill/SKILL.md", content: validSkillMd() },
      { path: "lead-qualification-skill/resources/large-policy.md", content: "x".repeat(1024 * 1024 + 1) }
    ]);

    const result = validateAgentSkillZip(zip);

    expect(result.status).toBe("failed");
    expect(result.issues.some((issue) => issue.code === "ZipEntryTooLarge" && issue.check_id === "zip_structure")).toBe(true);
  });

  it("fails safely when deflated content exceeds the output cap despite understated metadata", () => {
    const zip = createStoredZip([
      { path: "lead-qualification-skill/SKILL.md", content: validSkillMd() },
      {
        path: "lead-qualification-skill/resources/expanded-policy.md",
        content: "x".repeat(1024 * 1024 + 2),
        compression: "deflate",
        centralUncompressedSize: 1
      }
    ]);

    const result = validateAgentSkillZip(zip);

    expect(result.status).toBe("failed");
    expect(result.issues.some((issue) => issue.code === "UnreadableZipEntry" && issue.check_id === "zip_structure")).toBe(true);
    expect(JSON.stringify(result)).not.toContain("xxxxx");
  });

  it("blocks raw customer data patterns in ZIP text entries without echoing content", () => {
    const zip = createStoredZip([
      { path: "lead-qualification-skill/SKILL.md", content: validSkillMd() },
      { path: "lead-qualification-skill/resources/lead-qualification-policy.md", content: "Contact test.student@example.com for raw follow-up.\n" }
    ]);

    const result = validateAgentSkillZip(zip);
    const serialized = JSON.stringify(result);

    expect(result.status).toBe("failed");
    expect(result.issues.some((issue) => issue.code === "UnsafeCustomerData" && issue.check_id === "pii_scan")).toBe(true);
    expect(serialized).not.toContain("test.student@example.com");
  });

  it("blocks raw customer data patterns without echoing content", async () => {
    const root = await mkdtemp(join(tmpdir(), "agent-skill-package-"));
    cleanupPaths.push(root);
    const folder = join(root, "lead-qualification-skill");
    await mkdir(join(folder, "resources"), { recursive: true });
    await writeFile(
      join(folder, "SKILL.md"),
      [
        "---",
        "name: lead-qualification-skill",
        "description: Synthetic package used for privacy scanner validation.",
        "---",
        "",
        "# Synthetic Skill"
      ].join("\n")
    );
    await writeFile(join(folder, "resources", "lead-qualification-policy.md"), "Contact test.student@example.com for raw follow-up.\n");

    const result = await validateAgentSkillFolder(folder);
    const serialized = JSON.stringify(result);

    expect(result.status).toBe("failed");
    expect(result.issues.some((issue) => issue.code === "UnsafeCustomerData" && issue.check_id === "pii_scan")).toBe(true);
    expect(serialized).not.toContain("test.student@example.com");
  });

  it("fails malformed UTF-8 in folder text entries", async () => {
    const root = await mkdtemp(join(tmpdir(), "agent-skill-folder-binary-"));
    cleanupPaths.push(root);
    const folder = join(root, "lead-qualification-skill");
    await mkdir(join(folder, "resources"), { recursive: true });
    await writeFile(join(folder, "SKILL.md"), validSkillMd());
    await writeFile(join(folder, "resources", "malformed-policy.md"), Buffer.from([0xc3, 0x28]));

    const result = await validateAgentSkillFolder(folder);

    expect(result.status).toBe("failed");
    expect(result.issues.some((issue) => issue.code === "BinaryFolderEntry" && issue.check_id === "pii_scan")).toBe(true);
  });
});

function validSkillMd(): string {
  return [
    "---",
    "name: lead-qualification-skill",
    "description: Updates and validates synthetic lead qualification behavior for skill-compatible agents. Use when reviewing lead qualification policy, routing, budget, handoff, or scenario changes.",
    "---",
    "",
    "# Lead Qualification Skill",
    ""
  ].join("\n");
}

type ZipInputEntry = {
  path: string;
  localPath?: string;
  content: string | Buffer;
  compression?: "stored" | "deflate";
  centralUncompressedSize?: number;
};

function createStoredZip(entries: ZipInputEntry[]): Uint8Array {
  const localHeaders: Buffer[] = [];
  const centralHeaders: Buffer[] = [];
  let offset = 0;

  for (const entry of entries) {
    const name = Buffer.from(entry.path, "utf8");
    const localName = Buffer.from(entry.localPath ?? entry.path, "utf8");
    const content = typeof entry.content === "string" ? Buffer.from(entry.content, "utf8") : entry.content;
    const compression = entry.compression ?? "stored";
    const storedContent = compression === "deflate" ? deflateRawSync(content) : content;
    const compressionMethod = compression === "deflate" ? 8 : 0;
    const centralUncompressedSize = entry.centralUncompressedSize ?? content.length;
    const localHeader = Buffer.alloc(30 + localName.length);
    localHeader.writeUInt32LE(0x04034b50, 0);
    localHeader.writeUInt16LE(20, 4);
    localHeader.writeUInt16LE(0, 6);
    localHeader.writeUInt16LE(compressionMethod, 8);
    localHeader.writeUInt32LE(0, 10);
    localHeader.writeUInt32LE(0, 14);
    localHeader.writeUInt32LE(storedContent.length, 18);
    localHeader.writeUInt32LE(content.length, 22);
    localHeader.writeUInt16LE(localName.length, 26);
    localHeader.writeUInt16LE(0, 28);
    localName.copy(localHeader, 30);
    localHeaders.push(localHeader, storedContent);

    const centralHeader = Buffer.alloc(46 + name.length);
    centralHeader.writeUInt32LE(0x02014b50, 0);
    centralHeader.writeUInt16LE(20, 4);
    centralHeader.writeUInt16LE(20, 6);
    centralHeader.writeUInt16LE(0, 8);
    centralHeader.writeUInt16LE(compressionMethod, 10);
    centralHeader.writeUInt32LE(0, 12);
    centralHeader.writeUInt32LE(0, 16);
    centralHeader.writeUInt32LE(storedContent.length, 20);
    centralHeader.writeUInt32LE(centralUncompressedSize, 24);
    centralHeader.writeUInt16LE(name.length, 28);
    centralHeader.writeUInt16LE(0, 30);
    centralHeader.writeUInt16LE(0, 32);
    centralHeader.writeUInt16LE(0, 34);
    centralHeader.writeUInt16LE(0, 36);
    centralHeader.writeUInt32LE(0, 38);
    centralHeader.writeUInt32LE(offset, 42);
    name.copy(centralHeader, 46);
    centralHeaders.push(centralHeader);

    offset += localHeader.length + storedContent.length;
  }

  const centralDirectoryOffset = offset;
  const centralDirectory = Buffer.concat(centralHeaders);
  const endOfCentralDirectory = Buffer.alloc(22);
  endOfCentralDirectory.writeUInt32LE(0x06054b50, 0);
  endOfCentralDirectory.writeUInt16LE(0, 4);
  endOfCentralDirectory.writeUInt16LE(0, 6);
  endOfCentralDirectory.writeUInt16LE(entries.length, 8);
  endOfCentralDirectory.writeUInt16LE(entries.length, 10);
  endOfCentralDirectory.writeUInt32LE(centralDirectory.length, 12);
  endOfCentralDirectory.writeUInt32LE(centralDirectoryOffset, 16);
  endOfCentralDirectory.writeUInt16LE(0, 20);

  return Buffer.concat([...localHeaders, centralDirectory, endOfCentralDirectory]);
}
