import { lstat, readdir, realpath, stat } from "node:fs/promises";
import { dirname, isAbsolute, join, relative, resolve } from "node:path";
import { createValidationError, type ValidationError } from "./report.js";

export const requiredFolderFiles = [
  "README.md",
  "current_flow_audit.md",
  "skill_contract.json",
  "scenarios.json",
  "approval.md"
] as const;

export type RequiredFolderFile = (typeof requiredFolderFiles)[number];

export const fileSizeCaps: Record<RequiredFolderFile, number> = {
  "README.md": 200_000,
  "current_flow_audit.md": 200_000,
  "skill_contract.json": 100_000,
  "scenarios.json": 100_000,
  "approval.md": 200_000
};

export type FolderInspection =
  | { ok: true; folderPath: string; realFolderPath: string; files: Record<RequiredFolderFile, string> }
  | { ok: false; folderPath: string; errors: ValidationError[] };

const unsafeFilenamePatterns = [
  /\b[A-Z0-9._%+-]{1,64}@[A-Z0-9.-]{1,190}\.[A-Z]{2,24}\b/i,
  /(?:\+?\d[\d .()/-]{7,22}\d)/,
  /\b(?:crm|lead|contact)[_-]?[0-9a-z]{6,64}\b/i,
  /\b(?:\d[ -]?){13,19}\b/,
  /\b(raw transcript|verbatim transcript|call recording)\b/i
] as const;

function reportVisibleUnexpectedFileName(entry: string): string {
  return unsafeFilenamePatterns.some((pattern) => pattern.test(entry)) ? "unexpected_file_redacted" : entry;
}

function isInsideOrEqual(parentPath: string, childPath: string): boolean {
  const relativePath = relative(parentPath, childPath);
  return relativePath === "" || (!relativePath.startsWith("..") && !isAbsolute(relativePath));
}

function isAllowedFixturePath(repoRoot: string, realFolderPath: string): boolean {
  return isInsideOrEqual(resolve(repoRoot, "fixtures", "lead-qualification"), realFolderPath);
}

async function findNearestGitRoot(startPath: string): Promise<string | undefined> {
  let currentPath = startPath;

  while (true) {
    try {
      const gitPathStats = await lstat(join(currentPath, ".git"));
      if (gitPathStats.isDirectory() || gitPathStats.isFile()) {
        return currentPath;
      }
    } catch {
      // Keep walking ancestors; absence of .git is the normal case.
    }

    const parentPath = dirname(currentPath);
    if (parentPath === currentPath) {
      return undefined;
    }
    currentPath = parentPath;
  }
}

export async function inspectLeadQualificationFolder(folderArg: string | undefined): Promise<FolderInspection> {
  if (!folderArg) {
    return {
      ok: false,
      folderPath: "",
      errors: [
        createValidationError({
          error_code: "MissingFolderPath",
          check_id: "folder_path",
          problem: "Missing folder path argument.",
          why: "The validator needs the path to a Lead_Qualification_Skill folder.",
          fix: "Run npm run validate:lead-qualification -- fixtures/lead-qualification/valid",
          docs_url: "docs/validator.md#missingfolderpath",
          blocking: true
        })
      ]
    };
  }

  const folderPath = resolve(folderArg);
  const errors: ValidationError[] = [];

  try {
    const folderStats = await lstat(folderPath);
    if (folderStats.isSymbolicLink()) {
      return {
        ok: false,
        folderPath,
        errors: [
          createValidationError({
            error_code: "FolderPathSymlink",
            check_id: "folder_path",
            problem: "Folder path is a symbolic link.",
            why: "The validator rejects symlinked folder roots so customer data cannot escape path checks.",
            fix: "Pass the real Lead_Qualification_Skill folder path instead of a symlink.",
            docs_url: "docs/validator.md#folderpathsymlink",
            blocking: true
          })
        ]
      };
    }
    if (!folderStats.isDirectory()) {
      return {
        ok: false,
        folderPath,
        errors: [
          createValidationError({
            error_code: "FolderNotDirectory",
            check_id: "folder_path",
            problem: "Folder path is not a directory.",
            why: "The validator expects a directory containing the five approved files.",
            fix: "Pass the Lead_Qualification_Skill directory path.",
            docs_url: "docs/validator.md#foldernotdirectory",
            blocking: true
          })
        ]
      };
    }
  } catch {
    return {
      ok: false,
      folderPath,
      errors: [
        createValidationError({
          error_code: "FolderNotFound",
          check_id: "folder_path",
          problem: "Folder path does not exist or is not readable.",
          why: "The validator cannot inspect missing or unreadable folders.",
          fix: "Check the path and permissions, then run validation again.",
          docs_url: "docs/validator.md#foldernotfound",
          blocking: true
        })
      ]
    };
  }

  let realFolderPath: string;
  try {
    realFolderPath = await realpath(folderPath);
  } catch {
    return {
      ok: false,
      folderPath,
      errors: [
        createValidationError({
          error_code: "FolderPathNotReadable",
          check_id: "folder_path",
          problem: "Folder path is not readable.",
          why: "The validator cannot inspect a folder unless it can resolve and list the real path.",
          fix: "Check the folder permissions, then run validation again.",
          docs_url: "docs/validator.md#folderpathnotreadable",
          blocking: true
        })
      ]
    };
  }

  if (folderPath !== realFolderPath) {
    return {
      ok: false,
      folderPath,
      errors: [
        createValidationError({
          error_code: "FolderPathEscapesRealpath",
          check_id: "folder_path",
          problem: "Folder path resolves through a different real path.",
          why: "The validator rejects paths that cross symlinked parents so the inspected folder cannot escape path boundary checks.",
          fix: "Pass the real Lead_Qualification_Skill folder path without symlinked parent segments.",
          docs_url: "docs/validator.md#folderpathescapesrealpath",
          blocking: true
        })
      ]
    };
  }

  const gitRoot = await findNearestGitRoot(realFolderPath);
  if (gitRoot && !isAllowedFixturePath(gitRoot, realFolderPath)) {
    return {
      ok: false,
      folderPath,
      errors: [
        createValidationError({
          error_code: "FolderPathInsideTrackedRepo",
          check_id: "folder_path",
          problem: "Folder path is inside a tracked repository.",
          why: "Real customer folders must stay outside the source repository so raw customer data is not accidentally committed.",
          fix: "Move the folder outside the repository, or use committed synthetic fixtures under fixtures/lead-qualification for local verification.",
          docs_url: "docs/validator.md#folderpathinsidetrackedrepo",
          blocking: true
        })
      ]
    };
  }

  let entries: string[];
  try {
    entries = await readdir(realFolderPath);
  } catch {
    return {
      ok: false,
      folderPath,
      errors: [
        createValidationError({
          error_code: "FolderPathNotReadable",
          check_id: "folder_path",
          problem: "Folder path is not readable.",
          why: "The validator cannot inspect a folder unless it can list the real path.",
          fix: "Check the folder permissions, then run validation again.",
          docs_url: "docs/validator.md#folderpathnotreadable",
          blocking: true
        })
      ]
    };
  }

  const allowed = new Set<string>(requiredFolderFiles);

  for (const entry of entries) {
    if (!allowed.has(entry)) {
      errors.push(
        createValidationError({
          error_code: "UnexpectedFilePresent",
          check_id: "allowed_files",
          file: reportVisibleUnexpectedFileName(entry),
          problem: "Unexpected file is present in the skill folder.",
          why: "The v0.1 customer folder is limited to the five approved files.",
          fix: "Move extra files outside the Lead_Qualification_Skill folder.",
          docs_url: "docs/validator.md#unexpectedfilepresent",
          blocking: true
        })
      );
    }
  }

  const files = {} as Record<RequiredFolderFile, string>;
  for (const file of requiredFolderFiles) {
    const path = resolve(realFolderPath, file);
    try {
      const fileLstat = await lstat(path);
      if (fileLstat.isSymbolicLink()) {
        errors.push(
          createValidationError({
            error_code: "FileSymlinkRejected",
            check_id: "folder_path",
            file,
            problem: "Required file is a symbolic link.",
            why: "The validator reads only regular files inside the supplied folder.",
            fix: "Replace the symlink with a regular file.",
            docs_url: "docs/validator.md#filesymlinkrejected",
            blocking: true
          })
        );
        continue;
      }

      const fileStat = await stat(path);
      if (!fileStat.isFile()) {
        errors.push(
          createValidationError({
            error_code: "NonRegularFile",
            check_id: "folder_path",
            file,
            problem: "Required path is not a regular file.",
            why: "Directories, devices, and other non-regular paths are not valid skill files.",
            fix: `Replace ${file} with a regular file.`,
            docs_url: "docs/validator.md#nonregularfile",
            blocking: true
          })
        );
        continue;
      }

      if (fileStat.size > fileSizeCaps[file]) {
        errors.push(
          createValidationError({
            error_code: "FileTooLarge",
            check_id: "file_size",
            file,
            problem: "Required file exceeds the v0.1 size cap.",
            why: "Large files increase privacy risk and produce noisy validation reports.",
            fix: `Reduce ${file} below ${fileSizeCaps[file]} bytes.`,
            docs_url: "docs/validator.md#filetoolarge",
            blocking: true
          })
        );
      }

      files[file] = path;
    } catch {
      errors.push(
        createValidationError({
          error_code: "MissingRequiredFile",
          check_id: "required_files",
          file,
          problem: "Required file is missing.",
          why: "The Validated Folder Pack requires exactly five customer-readable files.",
          fix: `Create ${file} in the supplied folder.`,
          docs_url: "docs/validator.md#missingrequiredfile",
          blocking: true
        })
      );
    }
  }

  if (errors.length > 0) {
    return { ok: false, folderPath, errors };
  }

  return { ok: true, folderPath, realFolderPath, files };
}
