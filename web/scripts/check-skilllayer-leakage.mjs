#!/usr/bin/env node

import { readdir, readFile } from "node:fs/promises";
import path from "node:path";
import process from "node:process";
import picomatch from "picomatch";

const REPO_ROOT = path.resolve(import.meta.dirname, "..");
const SOURCE_ROOT = path.join(REPO_ROOT, "src");
const SOURCE_FILE_EXTENSIONS = new Set([".js", ".jsx", ".ts", ".tsx"]);
const PROTECTED_PATH_GLOBS = [
  "src/app/layout.tsx",
  "src/lib/brand.ts",
  "src/providers/DynamicMetadata.tsx",
  "src/app/auth/**/*.{ts,tsx}",
  "src/components/auth/**/*.{ts,tsx}",
  "src/refresh-components/Logo.tsx",
  "src/sections/sidebar/AppSidebar.tsx",
  "src/sections/sidebar/SidebarWrapper.tsx",
  "src/app/app/components/AppPopup.tsx",
  "src/layouts/app-layouts.tsx",
  "src/sections/onboarding/**/*.{ts,tsx}",
  "src/sections/skilllayer/**/*.{ts,tsx}",
  "src/app/ee/admin/theme/Preview.tsx",
  "src/components/errorPages/**/*.{ts,tsx}",
  "src/components/InitializingLoader.tsx",
  "src/sections/input/SharedAppInputBar.tsx",
  "src/sections/LicenseExpiryBanner.tsx",
  "src/sections/AppHealthBanner.tsx",
];
const FORBIDDEN_TOKENS = [
  "Powered by Onyx",
  "SvgOnyxLogoTyped",
  "SvgOnyxLogo",
  "onyx-logo-typed",
  "onyx-logo",
  "onyx-typed",
  "onyx.app",
  "/onyx.ico",
  "Danswer",
  "Onyx",
];
const ALLOWLIST = [
  {
    pathGlob: "src/lib/brand.ts",
    token: "Onyx",
    context: "technical-disclosure",
    matchText: 'TECHNICAL_DISCLOSURE_PRODUCT_NAME = "Onyx"',
    rationale:
      "The technical disclosure constant preserves explicit substrate wording without restoring primary product chrome defaults.",
  },
  {
    pathGlob: "src/sections/sidebar/AppSidebar.tsx",
    token: "Onyx",
    context: "compatibility-export",
    matchText: "isOnyxCraftEnabled",
    rationale:
      "The feature-flag identifier is a non-rendered compatibility reference that should not be broadened into visible product branding.",
  },
];
const globMatcherCache = new Map();

function toPosixPath(filePath) {
  return filePath.split(path.sep).join("/");
}

function matchesGlob(relativePath, pathGlob) {
  let matcher = globMatcherCache.get(pathGlob);
  if (!matcher) {
    matcher = picomatch(pathGlob, { dot: true });
    globMatcherCache.set(pathGlob, matcher);
  }

  return matcher(relativePath);
}

function isProtectedPath(relativePath) {
  return PROTECTED_PATH_GLOBS.some((pathGlob) =>
    matchesGlob(relativePath, pathGlob)
  );
}

function isSourceFile(relativePath) {
  const extension = path.extname(relativePath);
  return (
    SOURCE_FILE_EXTENSIONS.has(extension) &&
    !relativePath.includes(".test.") &&
    !relativePath.includes(".spec.")
  );
}

function validateAllowlist() {
  for (const [index, entry] of ALLOWLIST.entries()) {
    for (const field of ["pathGlob", "token", "context", "rationale"]) {
      if (
        typeof entry[field] !== "string" ||
        entry[field].trim().length === 0
      ) {
        throw new Error(
          `ALLOWLIST[${index}] is missing required string field "${field}".`
        );
      }
    }
  }
}

async function walkDirectory(directoryPath) {
  const entries = await readdir(directoryPath, { withFileTypes: true });
  const nestedPaths = await Promise.all(
    entries.map(async (entry) => {
      const entryPath = path.join(directoryPath, entry.name);
      if (entry.isDirectory()) {
        return walkDirectory(entryPath);
      }
      return [entryPath];
    })
  );

  return nestedPaths.flat();
}

function findMatchingAllowlistEntry(relativePath, token, line) {
  return ALLOWLIST.find((entry) => {
    if (entry.token !== token) {
      return false;
    }

    if (!matchesGlob(relativePath, entry.pathGlob)) {
      return false;
    }

    return !entry.matchText || line.includes(entry.matchText);
  });
}

async function readProtectedFiles() {
  const absolutePaths = await walkDirectory(SOURCE_ROOT);

  return absolutePaths
    .map((absolutePath) => ({
      absolutePath,
      relativePath: toPosixPath(path.relative(REPO_ROOT, absolutePath)),
    }))
    .filter(
      ({ relativePath }) =>
        isSourceFile(relativePath) && isProtectedPath(relativePath)
    )
    .sort((a, b) => a.relativePath.localeCompare(b.relativePath));
}

async function main() {
  validateAllowlist();

  const protectedFiles = await readProtectedFiles();
  const allowlistedMatches = [];
  const violations = [];

  for (const file of protectedFiles) {
    const contents = await readFile(file.absolutePath, "utf8");
    const lines = contents.split(/\r?\n/u);

    lines.forEach((line, index) => {
      for (const token of FORBIDDEN_TOKENS) {
        if (!line.includes(token)) {
          continue;
        }

        const allowlistEntry = findMatchingAllowlistEntry(
          file.relativePath,
          token,
          line
        );
        const match = {
          path: file.relativePath,
          lineNumber: index + 1,
          token,
          line: line.trim(),
        };

        if (allowlistEntry) {
          allowlistedMatches.push({
            ...match,
            context: allowlistEntry.context,
            rationale: allowlistEntry.rationale,
          });
          continue;
        }

        violations.push(match);
      }
    });
  }

  if (violations.length > 0) {
    console.error("SkillLayer brand leakage detected in protected surfaces:");
    for (const violation of violations) {
      console.error(
        `- ${violation.path}:${violation.lineNumber} [${violation.token}] ${violation.line}`
      );
    }
    console.error(
      "Allowed technical references must use a scoped allowlist entry with pathGlob, token, context, and rationale."
    );
    process.exit(1);
  }

  console.log(
    `SkillLayer brand leakage check passed across ${protectedFiles.length} protected files.`
  );

  if (allowlistedMatches.length > 0) {
    console.log("Allowlisted technical references:");
    for (const match of allowlistedMatches) {
      console.log(
        `- ${match.path}:${match.lineNumber} [${match.token}] ${match.context} :: ${match.rationale}`
      );
    }
  }
}

await main();
