import { lstat, readdir, readFile } from "node:fs/promises";
import { basename, join, relative } from "node:path";
import { scanTextForUnsafeCustomerData } from "../lead-qualification/pii.js";
import { readZipStructure, type ZipEntrySummary, type ZipStructure } from "./zip-structure.js";

export type AgentSkillPackageCheckId =
  | "package_path"
  | "zip_structure"
  | "skill_root"
  | "skill_md"
  | "frontmatter"
  | "name"
  | "description"
  | "allowed_entries"
  | "pii_scan"
  | "summary_contract";

export type AgentSkillPackageIssue = {
  code: string;
  check_id: AgentSkillPackageCheckId;
  severity: "error" | "warning";
  file?: string;
  problem: string;
  why: string;
  fix: string;
};

export type AgentSkillPackageCheck = {
  check_id: AgentSkillPackageCheckId;
  status: "passed" | "failed" | "warning" | "skipped";
  message: string;
};

export type AgentSkillPackageSummary = {
  kind: "folder" | "zip";
  skill_folder_name?: string;
  file_count: number;
  directory_count: number;
  validation_check_ids: AgentSkillPackageCheckId[];
};

export type AgentSkillPackageValidationResult = {
  schema_version: "agent_skill_package_validation.v0.1";
  status: "passed" | "failed";
  strict: boolean;
  summary: AgentSkillPackageSummary;
  checks: AgentSkillPackageCheck[];
  issues: AgentSkillPackageIssue[];
};

export type AgentSkillPackageValidationOptions = {
  strict?: boolean;
};

type SkillMdFrontmatter = {
  name?: string;
  description?: string;
};

type FolderEntry = {
  relativePath: string;
  kind: "file" | "directory" | "symlink" | "unsupported";
};

const checkIds: AgentSkillPackageCheckId[] = [
  "package_path",
  "zip_structure",
  "skill_root",
  "skill_md",
  "frontmatter",
  "name",
  "description",
  "allowed_entries",
  "pii_scan",
  "summary_contract"
];

const allowedRootFiles = new Set(["SKILL.md"]);
const allowedOptionalDirectories = new Set(["resources", "scripts", "references", "assets", "templates"]);
const textBearingOptionalDirectories = new Set(["resources", "scripts", "references", "templates"]);
const skillNamePattern = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const maxPackageTextEntryBytes = 1024 * 1024;
const fatalUtf8Decoder = new TextDecoder("utf-8", { fatal: true });

export async function validateAgentSkillFolder(
  folderPath: string,
  options: AgentSkillPackageValidationOptions = {}
): Promise<AgentSkillPackageValidationResult> {
  const strict = options.strict ?? false;
  const issues: AgentSkillPackageIssue[] = [];
  const entries = await inspectFolder(folderPath, issues);
  const folderName = basename(folderPath);

  if (!hasIssueForCheck(issues, "package_path")) {
    validateSkillRootName(folderName, strict, issues);
    await validateFolderSkillMd(folderPath, folderName, strict, issues);
    validateAllowedEntries(entries, issues);
    await scanFolderText(folderPath, entries, issues);
  }

  return buildResult({
    kind: "folder",
    strict,
    skillFolderName: folderName,
    fileCount: entries.filter((entry) => entry.kind === "file").length,
    directoryCount: entries.filter((entry) => entry.kind === "directory").length,
    issues
  });
}

export function validateAgentSkillZip(
  input: Uint8Array,
  options: AgentSkillPackageValidationOptions = {}
): AgentSkillPackageValidationResult {
  const strict = options.strict ?? false;
  const issues: AgentSkillPackageIssue[] = [];
  let entries: ZipEntrySummary[] = [];
  let structure: ZipStructure | undefined;
  let skillFolderName: string | undefined;

  try {
    structure = readZipStructure(input);
    entries = structure.entries;
  } catch {
    issues.push(
      issue({
        code: "InvalidZipStructure",
        check_id: "zip_structure",
        severity: "error",
        problem: "ZIP archive structure could not be read.",
        why: "The validator needs the ZIP central directory to inspect archive paths safely.",
        fix: "Create a valid ZIP archive that contains the skill folder at the archive root."
      })
    );
  }

  if (structure !== undefined && entries.length === 0) {
    issues.push(
      issue({
        code: "EmptyZipArchive",
        check_id: "skill_root",
        severity: "error",
        problem: "ZIP archive is empty.",
        why: "Agent Skills ZIP archives must contain exactly one skill folder root with SKILL.md.",
        fix: "Create a ZIP containing the skill folder itself."
      })
    );
  }

  if (entries.length > 0) {
    validateZipEntryPaths(entries, issues);
    validateUniqueZipEntryPaths(entries, issues);
    const rootResult = validateZipRoot(entries, strict, issues);
    skillFolderName = rootResult.skillFolderName;
    if (skillFolderName !== undefined && structure !== undefined) {
      validateZipSkillPackage(structure, skillFolderName, strict, issues);
    }
  }

  const resultInput = {
    kind: "zip" as const,
    strict,
    fileCount: entries.filter((entry) => !entry.isDirectory).length,
    directoryCount: entries.filter((entry) => entry.isDirectory).length,
    issues
  };

  return skillFolderName === undefined ? buildResult(resultInput) : buildResult({ ...resultInput, skillFolderName });
}

async function inspectFolder(folderPath: string, issues: AgentSkillPackageIssue[]): Promise<FolderEntry[]> {
  try {
    const stat = await lstat(folderPath);
    if (!stat.isDirectory()) {
      issues.push(
        issue({
          code: "PackagePathNotDirectory",
          check_id: "package_path",
          severity: "error",
          problem: "Agent skill package path is not a directory.",
          why: "Folder validation expects the skill folder itself.",
          fix: "Pass a directory that contains SKILL.md at its root."
        })
      );
      return [];
    }
  } catch {
    issues.push(
      issue({
        code: "PackagePathNotFound",
        check_id: "package_path",
        severity: "error",
        problem: "Agent skill package path was not found.",
        why: "The validator cannot inspect a missing folder.",
        fix: "Pass an existing skill folder path."
      })
    );
    return [];
  }

  return collectFolderEntries(folderPath, folderPath);
}

async function collectFolderEntries(root: string, current: string): Promise<FolderEntry[]> {
  const entries: FolderEntry[] = [];

  for (const dirent of await readdir(current, { withFileTypes: true })) {
    const fullPath = join(current, dirent.name);
    const relativePath = relative(root, fullPath).replaceAll("\\", "/");

    if (dirent.isSymbolicLink()) {
      entries.push({ relativePath, kind: "symlink" });
    } else if (dirent.isDirectory()) {
      entries.push({ relativePath, kind: "directory" });
      entries.push(...(await collectFolderEntries(root, fullPath)));
    } else if (dirent.isFile()) {
      entries.push({ relativePath, kind: "file" });
    } else {
      entries.push({ relativePath, kind: "unsupported" });
    }
  }

  return entries.sort((left, right) => left.relativePath.localeCompare(right.relativePath));
}

async function validateFolderSkillMd(
  folderPath: string,
  folderName: string,
  strict: boolean,
  issues: AgentSkillPackageIssue[]
): Promise<void> {
  const text = await readFolderTextEntry(folderPath, "SKILL.md", issues, {
    binaryPolicy: "fail_skill_md",
    failOversized: true,
    missingSkillMd: true
  });
  if (text === undefined) {
    return;
  }

  validateSkillMdText(text, folderName, strict, "SKILL.md", issues);
}

async function readFolderTextEntry(
  folderPath: string,
  relativePath: string,
  issues: AgentSkillPackageIssue[],
  options: {
    binaryPolicy: "fail_skill_md" | "fail_text_entry" | "skip_binary";
    failOversized: boolean;
    missingSkillMd?: boolean;
  }
): Promise<string | undefined> {
  try {
    const fullPath = join(folderPath, relativePath);
    const stat = await lstat(fullPath);
    if (!stat.isFile()) {
      addBinaryFolderEntryIssue(relativePath, issues, options.binaryPolicy);
      return undefined;
    }

    if (stat.size > maxPackageTextEntryBytes) {
      if (!options.failOversized) {
        return undefined;
      }
      issues.push(
        issue({
          code: "FolderEntryTooLarge",
          check_id: relativePath === "SKILL.md" ? "skill_md" : "pii_scan",
          severity: "error",
          file: relativePath,
          problem: "Folder entry is too large for package validation.",
          why: "The validator reads text entries to validate metadata and privacy, and caps entry size to avoid unsafe package expansion.",
          fix: "Keep package text entries at or below 1 MiB."
        })
      );
      return undefined;
    }

    const bytes = await readFile(fullPath);
    if (bytes.includes(0)) {
      addBinaryFolderEntryIssue(relativePath, issues, options.binaryPolicy);
      return undefined;
    }

    try {
      return fatalUtf8Decoder.decode(bytes);
    } catch {
      addBinaryFolderEntryIssue(relativePath, issues, options.binaryPolicy);
      return undefined;
    }
  } catch {
    if (options.missingSkillMd === true) {
      issues.push(
        issue({
          code: "MissingSkillMd",
          check_id: "skill_md",
          severity: "error",
          file: "SKILL.md",
          problem: "SKILL.md is missing from the skill folder root.",
          why: "Agent Skills packages require SKILL.md at the skill folder root.",
          fix: "Add SKILL.md at the skill folder root."
        })
      );
    }
    return undefined;
  }
}

function addBinaryFolderEntryIssue(
  relativePath: string,
  issues: AgentSkillPackageIssue[],
  binaryPolicy: "fail_skill_md" | "fail_text_entry" | "skip_binary"
): void {
  if (binaryPolicy === "skip_binary") {
    return;
  }

  const skillMdBinary = binaryPolicy === "fail_skill_md";
  issues.push(
    issue({
      code: "BinaryFolderEntry",
      check_id: skillMdBinary ? "skill_md" : "pii_scan",
      severity: "error",
      file: relativePath,
      problem: skillMdBinary ? "SKILL.md is binary or non-text." : "Text-bearing folder entry is binary or non-text.",
      why: skillMdBinary
        ? "Agent Skills packages require SKILL.md to be readable UTF-8 text with YAML frontmatter."
        : "Resources, references, scripts, and templates must be readable UTF-8 text so unsafe customer data cannot be hidden.",
      fix: skillMdBinary
        ? "Replace SKILL.md with a UTF-8 text file containing valid frontmatter."
        : "Move binary content into assets/ or replace it with readable text."
    })
  );
}

function validateSkillMdText(
  text: string,
  folderName: string,
  strict: boolean,
  file: string,
  issues: AgentSkillPackageIssue[]
): void {
  const frontmatter = parseSkillMdFrontmatter(text);
  if (!frontmatter) {
    issues.push(
      issue({
        code: "MissingSkillMdFrontmatter",
        check_id: "frontmatter",
        severity: "error",
        file,
        problem: "SKILL.md does not start with YAML frontmatter.",
        why: "Agent Skills packages require frontmatter so tools can identify the skill safely.",
        fix: "Add frontmatter containing name and description."
      })
    );
    return;
  }

  validateFrontmatterName(frontmatter.name, folderName, strict, file, issues);
  validateFrontmatterDescription(frontmatter.description, file, issues);
}

function validateFrontmatterName(
  name: string | undefined,
  folderName: string,
  strict: boolean,
  file: string,
  issues: AgentSkillPackageIssue[]
): void {
  if (name === undefined || name.trim() === "") {
    issues.push(
      issue({
        code: "MissingSkillName",
        check_id: "name",
        severity: "error",
        file,
        problem: "SKILL.md frontmatter is missing a name.",
        why: "Agent Skills packages need a stable skill name for routing.",
        fix: "Set name to the lowercase hyphenated skill folder name."
      })
    );
    return;
  }

  if (!skillNamePattern.test(name)) {
    issues.push(
      issue({
        code: "InvalidSkillName",
        check_id: "name",
        severity: strict ? "error" : "warning",
        file,
        problem: "SKILL.md frontmatter name is not lowercase hyphenated.",
        why: "Skill names must use lowercase letters, numbers, and hyphens.",
        fix: "Rename the skill using lowercase letters, numbers, and hyphens only."
      })
    );
  }

  if (name !== folderName) {
    issues.push(
      issue({
        code: "SkillNameFolderMismatch",
        check_id: "name",
        severity: "error",
        file,
        problem: "SKILL.md frontmatter name does not match the parent folder.",
        why: "The skill folder name and declared skill name must be identical for package routing.",
        fix: "Make the frontmatter name exactly match the skill folder name."
      })
    );
  }
}

function validateFrontmatterDescription(description: string | undefined, file: string, issues: AgentSkillPackageIssue[]): void {
  if (description === undefined || description.trim() === "") {
    issues.push(
      issue({
        code: "MissingSkillDescription",
        check_id: "description",
        severity: "error",
        file,
        problem: "SKILL.md frontmatter is missing a non-empty description.",
        why: "Agent Skills packages need a use-case specific description for routing.",
        fix: "Add a non-empty description that names when the skill should be used."
      })
    );
  }
}

function validateSkillRootName(folderName: string, strict: boolean, issues: AgentSkillPackageIssue[]): void {
  if (skillNamePattern.test(folderName)) {
    return;
  }

  issues.push(
    issue({
      code: "LegacySkillFolderName",
      check_id: "skill_root",
      severity: strict ? "error" : "warning",
      problem: "Skill folder name is not lowercase hyphenated.",
      why: "Legacy skill folder names are tolerated only outside strict package validation.",
      fix: "Rename the folder to lowercase letters, numbers, and hyphens."
    })
  );
}

function validateAllowedEntries(entries: readonly FolderEntry[], issues: AgentSkillPackageIssue[]): void {
  for (const entry of entries) {
    if (entry.kind === "symlink") {
      issues.push(
        issue({
          code: "AgentSkillSymlinkRejected",
          check_id: "allowed_entries",
          severity: "error",
          file: entry.relativePath,
          problem: "Agent skill package contains a symlink.",
          why: "Symlinks can point outside the package root or make validation inspect different content than downstream tools consume.",
          fix: "Replace the symlink with a regular file or directory inside the skill package."
        })
      );
      continue;
    }

    const [rootEntry] = entry.relativePath.split("/");
    if (rootEntry === undefined) {
      continue;
    }

    const isAllowedRootFile = entry.kind === "file" && allowedRootFiles.has(entry.relativePath);
    const isAllowedDirectory = allowedOptionalDirectories.has(rootEntry) && (entry.kind === "directory" || entry.relativePath.includes("/"));
    const allowed = isAllowedRootFile || isAllowedDirectory;
    if (!allowed) {
      issues.push(
        issue({
          code: entry.kind === "unsupported" ? "UnsupportedPackageEntry" : "UnexpectedPackageEntry",
          check_id: "allowed_entries",
          severity: "error",
          file: entry.relativePath,
          problem: "Agent skill package contains an unsupported root entry.",
          why: "Only SKILL.md and optional resources, scripts, references, assets, and templates directories are allowed.",
          fix: "Move unsupported files into an allowed directory or remove them from the package."
        })
      );
    }
  }
}

async function scanFolderText(folderPath: string, entries: readonly FolderEntry[], issues: AgentSkillPackageIssue[]): Promise<void> {
  const files = entries.filter((entry) => entry.kind === "file");

  await Promise.all(
    files.map(async (entry) => {
      const text = await readFolderTextEntry(folderPath, entry.relativePath, issues, readPolicyForFolderEntry(entry.relativePath));
      if (text === undefined) {
        return;
      }

      for (const unsafe of scanTextForUnsafeCustomerData(entry.relativePath, textForUnsafeCustomerDataScan(text))) {
        issues.push(
          issue({
            code: unsafe.error_code,
            check_id: "pii_scan",
            severity: "error",
            file: entry.relativePath,
            problem: unsafe.problem,
            why: unsafe.why,
            fix: unsafe.fix
          })
        );
      }
    })
  );
}

function readPolicyForFolderEntry(
  relativePath: string
): { binaryPolicy: "fail_skill_md" | "fail_text_entry" | "skip_binary"; failOversized: boolean } {
  if (relativePath === "SKILL.md") {
    return { binaryPolicy: "fail_skill_md", failOversized: true };
  }

  const [rootEntry] = relativePath.split("/");
  if (rootEntry !== undefined && textBearingOptionalDirectories.has(rootEntry)) {
    return { binaryPolicy: "fail_text_entry", failOversized: true };
  }

  return { binaryPolicy: "skip_binary", failOversized: false };
}

function textForUnsafeCustomerDataScan(text: string): string {
  return text.replace(/\blead[-_]qualification(?:[-_]skill)?\b/gi, "synthetic-skill-name");
}

function validateZipRoot(
  entries: readonly ZipEntrySummary[],
  strict: boolean,
  issues: AgentSkillPackageIssue[]
): { skillFolderName: string | undefined } {
  const safeEntries = entries.filter((entry) => isSafeZipPath(entry.path));
  const looseRootFiles = safeEntries.filter((entry) => !entry.isDirectory && !entry.path.includes("/"));
  for (const entry of looseRootFiles) {
    issues.push(
      issue({
        code: entry.path === "SKILL.md" ? "LooseRootSkillMd" : "LooseRootFile",
        check_id: "zip_structure",
        severity: "error",
        file: entry.path,
        problem: "ZIP archive contains a loose file at the archive root.",
        why: "Agent Skills ZIP archives must contain the skill folder itself at the archive root.",
        fix: "Zip the skill folder instead of zipping the folder contents."
      })
    );
  }

  const rootFolders = new Set<string>();
  for (const entry of safeEntries) {
    const [root] = entry.path.split("/");
    if (root !== undefined && root !== "") {
      rootFolders.add(root);
    }
  }

  if (rootFolders.size !== 1) {
    issues.push(
      issue({
        code: "InvalidZipSkillRoot",
        check_id: "skill_root",
        severity: "error",
        problem: "ZIP archive does not contain exactly one skill folder root.",
        why: "Agent Skills ZIP archives must have one top-level skill folder.",
        fix: "Create a ZIP with exactly one skill folder at the archive root."
      })
    );
    return { skillFolderName: undefined };
  }

  const skillFolderName = [...rootFolders][0];
  if (skillFolderName === undefined) {
    return { skillFolderName: undefined };
  }
  validateSkillRootName(skillFolderName, strict, issues);

  if (!safeEntries.some((entry) => !entry.isDirectory && entry.path === `${skillFolderName}/SKILL.md`)) {
    issues.push(
      issue({
        code: "MissingZipSkillMd",
        check_id: "skill_md",
        severity: "error",
        file: `${skillFolderName}/SKILL.md`,
        problem: "ZIP archive is missing SKILL.md inside the skill folder root.",
        why: "Agent Skills packages require SKILL.md at the skill folder root.",
        fix: "Add SKILL.md inside the top-level skill folder."
      })
    );
  }

  return { skillFolderName };
}

function validateZipSkillPackage(
  structure: ZipStructure,
  skillFolderName: string,
  strict: boolean,
  issues: AgentSkillPackageIssue[]
): void {
  const packageEntries = structure.entries.filter(
    (entry) => isSafeZipPath(entry.path) && (entry.path === `${skillFolderName}/` || entry.path.startsWith(`${skillFolderName}/`))
  );
  validateAllowedZipEntries(packageEntries, skillFolderName, issues);

  const skillMdPath = `${skillFolderName}/SKILL.md`;
  const skillMdEntry = packageEntries.find((entry) => !entry.isDirectory && entry.path === skillMdPath);
  if (skillMdEntry !== undefined) {
    const text = readZipTextEntry(structure, skillMdEntry, issues, { binaryPolicy: "fail_skill_md", failOversized: true });
    if (text !== undefined) {
      validateSkillMdText(text, skillFolderName, strict, skillMdPath, issues);
    }
  }

  for (const entry of packageEntries) {
    if (entry.isDirectory) {
      continue;
    }
    if (entry.path === skillMdPath) {
      continue;
    }
    const text = readZipTextEntry(structure, entry, issues, readPolicyForZipEntry(entry, skillFolderName));
    if (text === undefined) {
      continue;
    }
    for (const unsafe of scanTextForUnsafeCustomerData(entry.path, textForUnsafeCustomerDataScan(text))) {
      issues.push(
        issue({
          code: unsafe.error_code,
          check_id: "pii_scan",
          severity: "error",
          file: entry.path,
          problem: unsafe.problem,
          why: unsafe.why,
          fix: unsafe.fix
        })
      );
    }
  }
}

function readPolicyForZipEntry(
  entry: ZipEntrySummary,
  skillFolderName: string
): { binaryPolicy: "fail_text_entry" | "skip_binary"; failOversized: boolean } {
  const relativePath = entry.path.slice(skillFolderName.length + 1);
  const [rootEntry] = relativePath.split("/");
  if (rootEntry !== undefined && textBearingOptionalDirectories.has(rootEntry)) {
    return { binaryPolicy: "fail_text_entry", failOversized: true };
  }
  return { binaryPolicy: "skip_binary", failOversized: false };
}

function validateZipEntryPaths(entries: readonly ZipEntrySummary[], issues: AgentSkillPackageIssue[]): void {
  for (const entry of entries) {
    if (isSafeZipPath(entry.path)) {
      continue;
    }

    issues.push(
      issue({
        code: "UnsafeZipEntryPath",
        check_id: "zip_structure",
        severity: "error",
        file: entry.path,
        problem: "ZIP entry path is unsafe.",
        why: "Agent skill ZIP entries must stay inside the single skill folder root and cannot use traversal, absolute paths, backslashes, drive prefixes, or empty path segments.",
        fix: "Recreate the ZIP with normalized relative paths under the skill folder root."
      })
    );
  }
}

function validateUniqueZipEntryPaths(entries: readonly ZipEntrySummary[], issues: AgentSkillPackageIssue[]): void {
  const seen = new Set<string>();

  for (const entry of entries) {
    if (!isSafeZipPath(entry.path)) {
      continue;
    }
    if (!seen.has(entry.path)) {
      seen.add(entry.path);
      continue;
    }

    issues.push(
      issue({
        code: "DuplicateZipEntryPath",
        check_id: "zip_structure",
        severity: "error",
        file: entry.path,
        problem: "ZIP archive contains duplicate entry paths.",
        why: "Duplicate paths let one entry pass validation while another entry is used by extractors or downstream tools.",
        fix: "Create a ZIP with each package path appearing exactly once."
      })
    );
  }
}

function isSafeZipPath(path: string): boolean {
  if (path === "" || path.startsWith("/") || path.startsWith("\\") || path.includes("\\") || /^[A-Za-z]:/.test(path)) {
    return false;
  }

  const trimmedPath = path.endsWith("/") ? path.slice(0, -1) : path;
  if (trimmedPath === "") {
    return false;
  }

  return trimmedPath.split("/").every((segment) => segment !== "" && segment !== "." && segment !== "..");
}

function validateAllowedZipEntries(entries: readonly ZipEntrySummary[], skillFolderName: string, issues: AgentSkillPackageIssue[]): void {
  for (const entry of entries) {
    const relativePath = entry.path === `${skillFolderName}/` ? "" : entry.path.slice(skillFolderName.length + 1);
    if (relativePath === "") {
      continue;
    }

    const [rootEntry] = relativePath.split("/");
    if (rootEntry === undefined) {
      continue;
    }

    const isAllowedRootFile = !entry.isDirectory && relativePath === "SKILL.md";
    const isAllowedDirectory = allowedOptionalDirectories.has(rootEntry) && (entry.isDirectory || relativePath.includes("/"));
    if (isAllowedRootFile || isAllowedDirectory) {
      continue;
    }

    issues.push(
      issue({
        code: "UnexpectedPackageEntry",
        check_id: "allowed_entries",
        severity: "error",
        file: entry.path,
        problem: "Agent skill ZIP contains an unsupported entry inside the skill folder.",
        why: "Only SKILL.md and optional resources, scripts, references, assets, and templates directories are allowed.",
        fix: "Move unsupported files into an allowed directory or remove them from the package."
      })
    );
  }
}

function readZipTextEntry(
  structure: ZipStructure,
  entry: ZipEntrySummary,
  issues: AgentSkillPackageIssue[],
  options: { binaryPolicy: "fail_skill_md" | "fail_text_entry" | "skip_binary"; failOversized: boolean }
): string | undefined {
  if (entry.uncompressedSize > maxPackageTextEntryBytes) {
    if (!options.failOversized) {
      return undefined;
    }
    issues.push(
      issue({
        code: "ZipEntryTooLarge",
        check_id: "zip_structure",
        severity: "error",
        file: entry.path,
        problem: "ZIP entry is too large for package validation.",
        why: "The validator reads text entries to validate metadata and privacy, and caps entry size to avoid unsafe archive expansion.",
        fix: "Keep package text entries at or below 1 MiB."
      })
    );
    return undefined;
  }

  try {
    const bytes = structure.readEntryBytes(entry, { maxOutputLength: maxPackageTextEntryBytes + 1 });
    if (bytes.length > maxPackageTextEntryBytes) {
      if (!options.failOversized) {
        return undefined;
      }
      issues.push(
        issue({
          code: "ZipEntryTooLarge",
          check_id: "zip_structure",
          severity: "error",
          file: entry.path,
          problem: "ZIP entry is too large for package validation.",
          why: "The validator reads text entries to validate metadata and privacy, and caps entry size to avoid unsafe archive expansion.",
          fix: "Keep package text entries at or below 1 MiB."
        })
      );
      return undefined;
    }

    if (bytes.includes(0)) {
      addBinaryZipEntryIssue(entry, issues, options.binaryPolicy);
      return undefined;
    }

    try {
      return fatalUtf8Decoder.decode(bytes);
    } catch {
      addBinaryZipEntryIssue(entry, issues, options.binaryPolicy);
      return undefined;
    }
  } catch {
    if (options.binaryPolicy === "skip_binary") {
      return undefined;
    }
    issues.push(
      issue({
        code: "UnreadableZipEntry",
        check_id: "zip_structure",
        severity: "error",
        file: entry.path,
        problem: "ZIP entry content could not be read safely.",
        why: "The validator reads stored or deflated text entries to validate package metadata and privacy.",
        fix: "Create a ZIP with readable stored or deflated text entries."
      })
    );
    return undefined;
  }
}

function addBinaryZipEntryIssue(
  entry: ZipEntrySummary,
  issues: AgentSkillPackageIssue[],
  binaryPolicy: "fail_skill_md" | "fail_text_entry" | "skip_binary"
): void {
  if (binaryPolicy === "skip_binary") {
    return;
  }

  const skillMdBinary = binaryPolicy === "fail_skill_md";
  issues.push(
    issue({
      code: "BinaryZipEntry",
      check_id: skillMdBinary ? "skill_md" : "pii_scan",
      severity: "error",
      file: entry.path,
      problem: skillMdBinary ? "SKILL.md is binary or non-text." : "Text-bearing ZIP entry is binary or non-text.",
      why: skillMdBinary
        ? "Agent Skills packages require SKILL.md to be readable text with YAML frontmatter."
        : "Resources, references, scripts, and templates must be readable text so unsafe customer data cannot be hidden.",
      fix: skillMdBinary ? "Replace SKILL.md with a UTF-8 text file containing valid frontmatter." : "Move binary content into assets/ or replace it with readable text."
    })
  );
}

function parseSkillMdFrontmatter(text: string): SkillMdFrontmatter | null {
  // Normalize CRLF to LF for cross-platform compatibility
  const normalizedText = text.replace(/\r\n/g, "\n");

  if (!normalizedText.startsWith("---\n")) {
    return null;
  }

  const end = normalizedText.indexOf("\n---", 4);
  if (end === -1) {
    return null;
  }

  const frontmatterText = normalizedText.slice(4, end);
  const frontmatter: SkillMdFrontmatter = {};

  for (const line of frontmatterText.split("\n")) {
    const separator = line.indexOf(":");
    if (separator === -1) {
      continue;
    }

    const key = line.slice(0, separator).trim();
    const value = line.slice(separator + 1).trim().replace(/^["']|["']$/g, "");
    if (key === "name") {
      frontmatter.name = value;
    }
    if (key === "description") {
      frontmatter.description = value;
    }
  }

  return frontmatter;
}

function buildResult(input: {
  kind: "folder" | "zip";
  strict: boolean;
  skillFolderName?: string;
  fileCount: number;
  directoryCount: number;
  issues: AgentSkillPackageIssue[];
}): AgentSkillPackageValidationResult {
  const checks = checkIds.map((checkId) => buildCheck(checkId, input.issues));
  const hasErrors = input.issues.some((issue) => issue.severity === "error");

  const summary: AgentSkillPackageSummary = {
    kind: input.kind,
    file_count: input.fileCount,
    directory_count: input.directoryCount,
    validation_check_ids: checkIds
  };

  if (input.skillFolderName !== undefined) {
    summary.skill_folder_name = safeDisplayPath(input.skillFolderName);
  }

  return {
    schema_version: "agent_skill_package_validation.v0.1",
    status: hasErrors ? "failed" : "passed",
    strict: input.strict,
    summary,
    checks,
    issues: input.issues
  };
}

function buildCheck(checkId: AgentSkillPackageCheckId, issues: readonly AgentSkillPackageIssue[]): AgentSkillPackageCheck {
  const relevantIssues = issues.filter((issue) => issue.check_id === checkId);
  if (relevantIssues.some((issue) => issue.severity === "error")) {
    return { check_id: checkId, status: "failed", message: `${checkId} failed.` };
  }
  if (relevantIssues.some((issue) => issue.severity === "warning")) {
    return { check_id: checkId, status: "warning", message: `${checkId} has warnings.` };
  }
  return { check_id: checkId, status: "passed", message: `${checkId} passed.` };
}

function hasIssueForCheck(issues: readonly AgentSkillPackageIssue[], checkId: AgentSkillPackageCheckId): boolean {
  return issues.some((issue) => issue.check_id === checkId);
}

function issue(input: AgentSkillPackageIssue): AgentSkillPackageIssue {
  if (input.file === undefined) {
    return input;
  }

  return {
    ...input,
    file: safeDisplayPath(input.file)
  };
}

function safeDisplayPath(path: string): string {
  return scanTextForUnsafeCustomerData("package_path", textForUnsafeCustomerDataScan(path)).length > 0 ? "[redacted-package-path]" : path;
}
