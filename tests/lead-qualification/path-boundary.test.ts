import { constants } from "node:fs";
import { spawnSync } from "node:child_process";
import { chmod, link, mkdir, mkdtemp, realpath, rm, symlink, writeFile } from "node:fs/promises";
import { createServer, type Server } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import {
  buildValidationReport,
  fileSizeCaps,
  inspectLeadQualificationFolder,
  readRequiredFileSafely,
  requiredFileOpenFlags,
  requiredFolderFiles,
  type ErrorCode,
  type RequiredFolderFile
} from "../../src/lead-qualification/index.js";

type InspectionResult = Awaited<ReturnType<typeof inspectLeadQualificationFolder>>;

const cleanupPaths: string[] = [];
const hasMkfifo = process.platform !== "win32" && spawnSync("sh", ["-c", "command -v mkfifo >/dev/null 2>&1"]).status === 0;
const hasPosixSpecialPaths = process.platform !== "win32";
const hasPermissionDeniedReads = process.platform !== "win32" && (typeof process.getuid !== "function" || process.getuid() !== 0);

async function createTempRoot(prefix = "sl-path-"): Promise<string> {
  const root = await mkdtemp(join(await realpath(tmpdir()), prefix));
  cleanupPaths.push(root);
  return root;
}

async function writeRequiredFiles(folder: string, files: readonly RequiredFolderFile[] = requiredFolderFiles): Promise<void> {
  await mkdir(folder, { recursive: true });
  await Promise.all(files.map((file) => writeFile(join(folder, file), `${file}\n`)));
}

async function createValidFolder(parent: string): Promise<string> {
  const folder = join(parent, "Lead_Qualification_Skill");
  await writeRequiredFiles(folder);
  return folder;
}

async function replaceRequiredFileWithHardlink(folder: string, file: RequiredFolderFile = "README.md"): Promise<void> {
  const sourcePath = join(folder, "..", `${file}.hardlink-source`);
  const requiredPath = join(folder, file);

  await writeFile(sourcePath, `${file} shared hardlink source\n`);
  await rm(requiredPath);
  await link(sourcePath, requiredPath);
}

async function replaceRequiredFileWithFifo(folder: string, file: RequiredFolderFile = "README.md"): Promise<boolean> {
  const requiredPath = join(folder, file);
  await rm(requiredPath);

  const result = spawnSync("mkfifo", [requiredPath], { encoding: "utf8" });
  return result.status === 0;
}

async function replaceRequiredFileWithSocket(folder: string, file: RequiredFolderFile = "README.md"): Promise<Server | undefined> {
  if (process.platform === "win32") {
    return undefined;
  }

  const requiredPath = join(folder, file);
  await rm(requiredPath);

  const shortSocketParent = await mkdtemp(join(tmpdir(), "sl-sock-"));
  cleanupPaths.push(shortSocketParent);
  const shortSocketFolder = join(shortSocketParent, "f");
  await symlink(folder, shortSocketFolder);
  const socketListenPath = join(shortSocketFolder, file);

  const server = createServer();
  await new Promise<void>((resolve, reject) => {
    const onError = (error: Error): void => {
      reject(error);
    };
    server.once("error", onError);
    server.listen(socketListenPath, () => {
      server.off("error", onError);
      resolve();
    });
  });
  return server;
}

async function closeServer(server: Server | undefined): Promise<void> {
  if (!server) {
    return;
  }

  await new Promise<void>((resolve, reject) => {
    server.close((error) => {
      if (error) {
        reject(error);
        return;
      }
      resolve();
    });
  });
}

async function withTimeout<T>(operation: Promise<T>, milliseconds: number): Promise<T> {
  let timeout: NodeJS.Timeout | undefined;
  try {
    return await Promise.race([
      operation,
      new Promise<T>((_resolve, reject) => {
        timeout = setTimeout(() => reject(new Error(`Operation exceeded ${milliseconds}ms.`)), milliseconds);
      })
    ]);
  } finally {
    if (timeout) {
      clearTimeout(timeout);
    }
  }
}

function expectRejected(result: InspectionResult, errorCode: ErrorCode): void {
  expect(result.ok).toBe(false);
  if (result.ok) {
    throw new Error(`Expected folder inspection to reject with ${errorCode}.`);
  }
  expect(result.errors.map((error) => error.error_code)).toContain(errorCode);
}

async function createUnlistedFixtureFolder(): Promise<string> {
  const repoRoot = process.cwd();
  const fixturesRoot = join(repoRoot, "fixtures");
  const fixtureParent = join(fixturesRoot, "lead-qualification");

  await mkdir(fixtureParent, { recursive: true });
  const folder = await mkdtemp(join(fixtureParent, "sl-path-"));
  cleanupPaths.push(folder);

  await writeRequiredFiles(folder);
  return folder;
}

afterEach(async () => {
  for (const path of cleanupPaths.splice(0).reverse()) {
    await rm(path, { recursive: true, force: true });
  }
});

describe("folder path boundary", () => {
  it("opens required files with nonblocking no-follow read flags", () => {
    expect(requiredFileOpenFlags).toBe(constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK);
    expect(requiredFileOpenFlags & (constants.O_WRONLY | constants.O_RDWR)).toBe(0);
    expect(requiredFileOpenFlags & constants.O_NOFOLLOW).toBe(constants.O_NOFOLLOW);
    expect(requiredFileOpenFlags & constants.O_NONBLOCK).toBe(constants.O_NONBLOCK);
  });

  it("rejects a symlinked folder path before reading files", async () => {
    const root = await createTempRoot();
    const realFolder = join(root, "real");
    const linkFolder = join(root, "link");
    await writeFile(join(root, "marker"), "x");
    await symlink(realFolder, linkFolder);

    const result = await inspectLeadQualificationFolder(linkFolder);

    expectRejected(result, "FolderPathSymlink");
  });

  it("rejects folders reached through symlinked parent paths", async () => {
    const root = await createTempRoot();
    const realParent = join(root, "real-parent");
    const realFolder = await createValidFolder(realParent);
    const linkedParent = join(root, "linked-parent");
    await symlink(realParent, linkedParent);

    const result = await inspectLeadQualificationFolder(join(linkedParent, "Lead_Qualification_Skill"));

    expect(realFolder).not.toBe(join(linkedParent, "Lead_Qualification_Skill"));
    expectRejected(result, "FolderPathEscapesRealpath");
  });

  it("rejects missing required files", async () => {
    const root = await createTempRoot();
    const folder = join(root, "Lead_Qualification_Skill");
    await writeRequiredFiles(
      folder,
      requiredFolderFiles.filter((file) => file !== "approval.md")
    );

    const result = await inspectLeadQualificationFolder(folder);

    expectRejected(result, "MissingRequiredFile");
  });

  it("rejects unexpected files", async () => {
    const root = await createTempRoot();
    const folder = await createValidFolder(root);
    const unexpectedFilename = "notes.txt";
    await writeFile(join(folder, unexpectedFilename), "extra\n");

    const result = await inspectLeadQualificationFolder(folder);

    expectRejected(result, "UnexpectedFilePresent");
    if (result.ok) {
      throw new Error("Expected unexpected filename to be rejected.");
    }
    expect(result.errors.find((error) => error.error_code === "UnexpectedFilePresent")?.file).toBe("unexpected_file_redacted");
    expect(JSON.stringify(result)).not.toContain(unexpectedFilename);
  });

  it("redacts unsafe unexpected filenames from validation results and reports", async () => {
    const root = await createTempRoot();
    const folder = await createValidFolder(root);
    const unsafeFilename = "alice.student@example.com.txt";
    await writeFile(join(folder, unsafeFilename), "extra\n");

    const result = await inspectLeadQualificationFolder(folder);

    expectRejected(result, "UnexpectedFilePresent");
    if (result.ok) {
      throw new Error("Expected unexpected unsafe filename to be rejected.");
    }
    const report = buildValidationReport({
      folderPath: result.folderPath,
      errors: result.errors,
      checks: []
    });

    expect(result.errors.find((error) => error.error_code === "UnexpectedFilePresent")?.file).toBe("unexpected_file_redacted");
    expect(JSON.stringify(result)).not.toContain(unsafeFilename);
    expect(JSON.stringify(report)).not.toContain(unsafeFilename);
  });

  it("rejects required file symlinks", async () => {
    const root = await createTempRoot();
    const folder = await createValidFolder(root);
    const targetFile = join(root, "README-target.md");
    await writeFile(targetFile, "target\n");
    await rm(join(folder, "README.md"));
    await symlink(targetFile, join(folder, "README.md"));

    const result = await inspectLeadQualificationFolder(folder);

    expectRejected(result, "FileSymlinkRejected");
  });

  it("rejects required files swapped to symlinks before safe read", async () => {
    const root = await createTempRoot();
    const folder = await createValidFolder(root);
    const inspected = await inspectLeadQualificationFolder(folder);
    if (!inspected.ok) {
      throw new Error(`Expected valid folder to inspect, got ${inspected.errors[0]?.error_code}.`);
    }
    const targetFile = join(root, "README-target.md");
    await writeFile(targetFile, "target\n");
    await rm(join(folder, "README.md"));
    await symlink(targetFile, join(folder, "README.md"));

    const result = await readRequiredFileSafely("README.md", inspected.files["README.md"]);

    expect(result.ok).toBe(false);
    if (result.ok) {
      throw new Error("Expected safe read to reject the swapped symlink.");
    }
    expect(result.error.error_code).toBe("FileSymlinkRejected");
  });

  it.skipIf(!hasPermissionDeniedReads)("reports unreadable required files as internal read errors before safe read", async () => {
    const root = await createTempRoot();
    const folder = await createValidFolder(root);
    const inspected = await inspectLeadQualificationFolder(folder);
    if (!inspected.ok) {
      throw new Error(`Expected valid folder to inspect, got ${inspected.errors[0]?.error_code}.`);
    }
    const requiredPath = inspected.files["README.md"];
    await chmod(requiredPath, 0o000);

    try {
      const result = await readRequiredFileSafely("README.md", requiredPath);

      expect(result.ok).toBe(false);
      if (result.ok) {
        throw new Error("Expected safe read to reject the unreadable file.");
      }
      expect(result.error.error_code).toBe("InternalValidationError");
    } finally {
      await chmod(requiredPath, 0o600).catch(() => undefined);
    }
  });

  it("rejects required file hardlinks during folder inspection", async () => {
    const root = await createTempRoot();
    const folder = await createValidFolder(root);
    await replaceRequiredFileWithHardlink(folder);

    const result = await inspectLeadQualificationFolder(folder);

    expectRejected(result, "HardlinkRejected");
  });

  it("rejects required files swapped to hardlinks before safe read", async () => {
    const root = await createTempRoot();
    const folder = await createValidFolder(root);
    const inspected = await inspectLeadQualificationFolder(folder);
    if (!inspected.ok) {
      throw new Error(`Expected valid folder to inspect, got ${inspected.errors[0]?.error_code}.`);
    }
    await replaceRequiredFileWithHardlink(folder);

    const result = await readRequiredFileSafely("README.md", inspected.files["README.md"]);

    expect(result.ok).toBe(false);
    if (result.ok) {
      throw new Error("Expected safe read to reject the swapped hardlink.");
    }
    expect(result.error.error_code).toBe("HardlinkRejected");
  });

  it.skipIf(!hasMkfifo)("rejects FIFO required paths without blocking", async () => {
    const root = await createTempRoot();
    const folder = await createValidFolder(root);
    const fifoCreated = await replaceRequiredFileWithFifo(folder);
    expect(fifoCreated).toBe(true);

    const result = await withTimeout(inspectLeadQualificationFolder(folder), 750);

    expectRejected(result, "NonRegularFile");
  });

  it.skipIf(!hasPosixSpecialPaths)("rejects Unix socket required paths as non-regular files", async () => {
    const root = await createTempRoot();
    const folder = await createValidFolder(root);
    const server = await replaceRequiredFileWithSocket(folder);
    expect(server).toBeDefined();

    try {
      const result = await inspectLeadQualificationFolder(folder);

      expectRejected(result, "NonRegularFile");
    } finally {
      await closeServer(server);
    }
  });

  it.skipIf(!hasPosixSpecialPaths)("rejects device files through the safe reader", async () => {
    const result = await readRequiredFileSafely("README.md", "/dev/null");

    expect(result.ok).toBe(false);
    if (result.ok) {
      throw new Error("Expected safe read to reject the device file.");
    }
    expect(result.error.error_code).toBe("NonRegularFile");
  });

  it.skipIf(!hasMkfifo)("rejects required files swapped to FIFOs before safe read without blocking", async () => {
    const root = await createTempRoot();
    const folder = await createValidFolder(root);
    const inspected = await inspectLeadQualificationFolder(folder);
    if (!inspected.ok) {
      throw new Error(`Expected valid folder to inspect, got ${inspected.errors[0]?.error_code}.`);
    }
    const fifoCreated = await replaceRequiredFileWithFifo(folder);
    expect(fifoCreated).toBe(true);

    const result = await withTimeout(readRequiredFileSafely("README.md", inspected.files["README.md"]), 750);

    expect(result.ok).toBe(false);
    if (result.ok) {
      throw new Error("Expected safe read to reject the swapped FIFO.");
    }
    expect(result.error.error_code).toBe("NonRegularFile");
  });

  it("rejects non-regular required paths", async () => {
    const root = await createTempRoot();
    const folder = await createValidFolder(root);
    await rm(join(folder, "README.md"));
    await mkdir(join(folder, "README.md"));

    const result = await inspectLeadQualificationFolder(folder);

    expectRejected(result, "NonRegularFile");
  });

  it("rejects files over the size cap", async () => {
    const root = await createTempRoot();
    const folder = await createValidFolder(root);
    await writeFile(join(folder, "skill_contract.json"), "x".repeat(fileSizeCaps["skill_contract.json"] + 1));

    const result = await inspectLeadQualificationFolder(folder);

    expectRejected(result, "FileTooLarge");
  });

  it("accepts a valid five-file folder outside a tracked repo", async () => {
    const root = await createTempRoot();
    const folder = await createValidFolder(root);

    const result = await inspectLeadQualificationFolder(folder);

    expect(result.ok).toBe(true);
    if (!result.ok) {
      throw new Error(`Expected valid folder to pass, got ${result.errors[0]?.error_code}.`);
    }
    expect(result.realFolderPath).toBe(folder);
    expect(result.files["skill_contract.json"]).toBe(join(folder, "skill_contract.json"));
  });

  it("rejects non-fixture folders inside the tracked repo", async () => {
    const cacheFolder = join(process.cwd(), ".cache");
    await mkdir(cacheFolder, { recursive: true });
    const root = await mkdtemp(join(cacheFolder, "sl-path-"));
    cleanupPaths.push(root);
    const folder = await createValidFolder(root);

    const result = await inspectLeadQualificationFolder(folder);

    expectRejected(result, "FolderPathInsideTrackedRepo");
  });

  it("allows committed synthetic fixture roots under fixtures/lead-qualification", async () => {
    const folder = join(process.cwd(), "fixtures", "lead-qualification", "valid");

    const result = await inspectLeadQualificationFolder(folder);

    expect(result.ok).toBe(true);
    if (!result.ok) {
      throw new Error(`Expected fixture exception folder to pass, got ${result.errors[0]?.error_code}.`);
    }
    expect(result.folderPath).toBe(folder);
  });

  it("rejects unlisted folders under fixtures/lead-qualification", async () => {
    const folder = await createUnlistedFixtureFolder();

    const result = await inspectLeadQualificationFolder(folder);

    expectRejected(result, "FolderPathInsideTrackedRepo");
  });
});
