import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";

const cleanupPaths: string[] = [];

function makeTempRoot(): string {
  const root = mkdtempSync(join(tmpdir(), "sl-customer-artifacts-"));
  cleanupPaths.push(root);
  return root;
}

function runScan(path: string) {
  return spawnSync("npm", ["--silent", "run", "scan:customer-artifacts", "--", path], {
    encoding: "utf8"
  });
}

function runTrackedArtifactAssert() {
  return spawnSync("npm", ["--silent", "run", "assert:no-customer-artifacts"], {
    encoding: "utf8"
  });
}

afterEach(() => {
  for (const path of cleanupPaths.splice(0).reverse()) {
    rmSync(path, { recursive: true, force: true });
  }
});

describe("scan:customer-artifacts CLI", () => {
  it("passes when no customer artifacts are tracked", () => {
    const result = runTrackedArtifactAssert();

    expect(result.status).toBe(0);
    expect(result.stdout).toContain("No tracked customer artifacts found");
  });

  it("passes when the artifact directory is absent", () => {
    const missingPath = join(makeTempRoot(), "missing");
    const result = runScan(missingPath);

    expect(result.status).toBe(0);
    expect(result.stdout).toContain("does not exist");
  });

  it("counts clean nested files", () => {
    const root = makeTempRoot();
    const nested = join(root, "nested");
    mkdirSync(nested, { recursive: true });
    writeFileSync(join(root, "one.md"), "Synthetic source summary only.\n");
    writeFileSync(join(nested, "two.md"), "Sanitized lead class example.\n");

    const result = runScan(root);

    expect(result.status).toBe(0);
    expect(result.stdout).toContain("Scanned 2 customer artifact file(s)");
  });

  it("reports PII-like content without echoing matched values", () => {
    const root = makeTempRoot();
    mkdirSync(root, { recursive: true });
    writeFileSync(join(root, "example.md"), "Email alice.student@example.com for follow-up.\n");

    const result = runScan(root);

    expect(result.status).toBe(1);
    expect(result.stderr).toContain("Unsafe customer data pattern detected");
    expect(result.stderr).not.toContain("alice.student@example.com");
  });

  it("rejects a file used as the scan root", () => {
    const root = makeTempRoot();
    const file = join(root, "artifact.md");
    writeFileSync(file, "Synthetic notes only.\n");

    const result = runScan(file);

    expect(result.status).toBe(1);
    expect(result.stderr).toContain("scan root must be a directory");
  });

  it("rejects nested symlinks without following them", () => {
    const root = makeTempRoot();
    const realFile = join(root, "real.md");
    const linkFile = join(root, "link.md");
    writeFileSync(realFile, "Synthetic notes only.\n");
    symlinkSync(realFile, linkFile);

    const result = runScan(root);

    expect(result.status).toBe(1);
    expect(result.stderr).toContain("Symbolic links are not allowed");
  });

  it("rejects binary and oversized files", () => {
    const root = makeTempRoot();
    mkdirSync(root, { recursive: true });
    writeFileSync(join(root, "binary.bin"), Buffer.from([0, 1, 2]));
    writeFileSync(join(root, "large.md"), "x".repeat(1024 * 1024 + 1));

    const result = runScan(root);

    expect(result.status).toBe(1);
    expect(result.stderr).toContain("Binary or non-text customer artifacts cannot be scanned");
    expect(result.stderr).toContain("larger than the 1 MiB customer artifact scan limit");
  });

  it("redacts unsafe artifact filenames in error output", () => {
    const root = makeTempRoot();
    mkdirSync(root, { recursive: true });
    writeFileSync(join(root, "alice.student@example.com.md"), "Synthetic notes only.\n");

    const result = runScan(root);

    expect(result.status).toBe(1);
    expect(result.stderr).toContain("Customer artifact path contains unsafe customer data");
    expect(result.stderr).toContain("customer_artifact_redacted");
    expect(result.stderr).not.toContain("alice.student@example.com");
  });

  it("rejects a symlinked scan root instead of following it", () => {
    const root = makeTempRoot();
    const realDir = join(root, "real");
    const linkDir = join(root, "link");
    mkdirSync(realDir);
    symlinkSync(realDir, linkDir);

    const result = runScan(linkDir);

    expect(existsSync(linkDir)).toBe(true);
    expect(result.status).toBe(1);
    expect(result.stderr).toContain("scan root cannot be a symbolic link");
  });
});
