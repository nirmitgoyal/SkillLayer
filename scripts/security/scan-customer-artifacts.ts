import { existsSync, lstatSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { scanTextForUnsafeCustomerData } from "../../src/lead-qualification/index.js";

type Finding = {
  file: string;
  message: string;
};

const targetDir = process.argv[2] ?? "artifacts/customers";
const maxScannableBytes = 1024 * 1024;
const findings: Finding[] = [];
const scannedFiles: string[] = [];
const redactedArtifactPath = "customer_artifact_redacted";

function rawDisplayPath(file: string): string {
  return relative(process.cwd(), file).replaceAll("\\", "/");
}

function containsUnsafeCustomerData(value: string): boolean {
  return scanTextForUnsafeCustomerData("artifact_path", value).length > 0;
}

function displayPath(file: string): string {
  const path = rawDisplayPath(file);
  return containsUnsafeCustomerData(path) ? redactedArtifactPath : path;
}

function addFinding(file: string, message: string): void {
  findings.push({ file: displayPath(file), message });
}

function collectFiles(dir: string): string[] {
  const files: string[] = [];

  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const fullPath = join(dir, entry.name);

    if (entry.isSymbolicLink()) {
      addFinding(fullPath, "Symbolic links are not allowed under artifacts/customers/.");
      continue;
    }

    if (entry.isDirectory()) {
      files.push(...collectFiles(fullPath));
      continue;
    }

    if (entry.isFile()) {
      files.push(fullPath);
    }
  }

  return files;
}

function scanFile(file: string): void {
  if (containsUnsafeCustomerData(rawDisplayPath(file))) {
    addFinding(file, "Customer artifact path contains unsafe customer data.");
  }

  const stat = statSync(file);

  if (stat.size > maxScannableBytes) {
    addFinding(file, "File is larger than the 1 MiB customer artifact scan limit.");
    return;
  }

  const bytes = readFileSync(file);

  if (bytes.includes(0)) {
    addFinding(file, "Binary or non-text customer artifacts cannot be scanned for PII.");
    return;
  }

  scannedFiles.push(file);

  for (const error of scanTextForUnsafeCustomerData(displayPath(file), bytes.toString("utf8"))) {
    addFinding(file, `${error.problem} ${error.fix}`);
  }
}

if (!existsSync(targetDir)) {
  process.stdout.write(`${targetDir} does not exist; no customer artifacts to scan.\n`);
} else {
  const targetStat = lstatSync(targetDir);

  if (targetStat.isSymbolicLink()) {
    addFinding(targetDir, "Customer artifact scan root cannot be a symbolic link.");
  } else if (!targetStat.isDirectory()) {
    addFinding(targetDir, "Customer artifact scan root must be a directory.");
  } else {
    for (const file of collectFiles(targetDir)) {
      scanFile(file);
    }
  }

  if (findings.length === 0) {
    process.stdout.write(`Scanned ${scannedFiles.length} customer artifact file(s); no obvious PII patterns found.\n`);
  } else {
    for (const finding of findings) {
      process.stderr.write(`::error file=${finding.file}::${finding.message} Use synthetic or anonymized data only; see SECURITY.md.\n`);
    }
    process.exitCode = 1;
  }
}
