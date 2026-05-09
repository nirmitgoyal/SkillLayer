# Advanced Path Safety Coverage Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Harden and pin the lead-qualification folder validator's behavior for hardlinks, FIFO/socket/device paths, and hostile required-file swaps.

**Architecture:** Keep the validator read-only and folder-first. Add a named hardlink rejection policy to the closed error-code registry, expose a single required-file open-flag constant with nonblocking semantics, and preflight required file paths with `lstat` before opening while still verifying the opened handle with `fstat` to catch swaps. Tests create only synthetic temporary filesystem shapes and never add customer folders or runtime integrations.

**Tech Stack:** Node 24.x, npm 11.x, TypeScript 6.0.3, Vitest 4.1.5, Node `fs/promises`, Node `child_process`, Node `net`.

---

## Scope Boundary

This plan covers the `Advanced Path Safety Coverage` item from the open Lead Qualification follow-ups.

It does:

- Reject required-file hardlinks with a dedicated `HardlinkRejected` error.
- Ensure required file opens use `O_NONBLOCK` in addition to `O_RDONLY` and `O_NOFOLLOW`.
- Add regression coverage for FIFO, Unix socket, and device-file paths.
- Add swap regression coverage so a file that changes after folder inspection is rejected by `readRequiredFileSafely`.
- Update validator docs so the closed error-code registry and documented path safety behavior stay aligned.

It does not:

- Broaden PII fixtures.
- Add approval states beyond `draft`.
- Add CLI flags.
- Move the proof into a callable API, CRM adapter, chat adapter, voice adapter, database, or networked runtime.

## File Structure

- Modify `src/lead-qualification/errors.ts`: add `HardlinkRejected` to the closed `errorCodes` registry.
- Modify `src/lead-qualification/path-boundary.ts`: export `requiredFileOpenFlags`, add `HardlinkRejected` report creation, preflight required paths with `lstat`, add hardlink checks before and after open, and use nonblocking open flags.
- Modify `tests/lead-qualification/path-boundary.test.ts`: add hardlink, FIFO, socket, device, and swap regression tests plus small local helpers for temporary hostile filesystem shapes.
- Modify `docs/validator.md`: document hardlink rejection and special filesystem node rejection.

## Task 1: Pin Nonblocking Required File Open Flags

**Files:**
- Modify: `tests/lead-qualification/path-boundary.test.ts`
- Modify: `src/lead-qualification/path-boundary.ts`

- [ ] **Step 1: Write the failing open-flag test**

Modify the imports at the top of `tests/lead-qualification/path-boundary.test.ts`:

```ts
import { constants } from "node:fs";
import { mkdir, mkdtemp, realpath, rm, symlink, writeFile } from "node:fs/promises";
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
```

Add this test near the top of the `describe("folder path boundary", () => {` block:

```ts
  it("opens required files with nonblocking no-follow read flags", () => {
    expect(requiredFileOpenFlags & constants.O_RDONLY).toBe(constants.O_RDONLY);
    expect(requiredFileOpenFlags & constants.O_NOFOLLOW).toBe(constants.O_NOFOLLOW);
    expect(requiredFileOpenFlags & constants.O_NONBLOCK).toBe(constants.O_NONBLOCK);
  });
```

- [ ] **Step 2: Run the focused test to verify it fails**

Run:

```bash
npm run typecheck
npm test -- tests/lead-qualification/path-boundary.test.ts -t "opens required files with nonblocking no-follow read flags"
```

Expected: `npm run typecheck` fails because `requiredFileOpenFlags` is not exported from `src/lead-qualification/path-boundary.ts`. The Vitest command also fails to import `requiredFileOpenFlags`.

- [ ] **Step 3: Export the nonblocking open flags**

Add this export in `src/lead-qualification/path-boundary.ts` immediately after `export type RequiredFolderFile = (typeof requiredFolderFiles)[number];`:

```ts
export const requiredFileOpenFlags = constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK;
```

Then replace the open call inside `openRegularRequiredFile`:

```ts
    handle = await open(path, requiredFileOpenFlags);
```

- [ ] **Step 4: Run the focused test to verify it passes**

Run:

```bash
npm run typecheck
npm test -- tests/lead-qualification/path-boundary.test.ts -t "opens required files with nonblocking no-follow read flags"
```

Expected: both commands PASS.

- [ ] **Step 5: Commit**

```bash
git add src/lead-qualification/path-boundary.ts tests/lead-qualification/path-boundary.test.ts
git commit -m "test: pin nonblocking required file open flags"
```

## Task 2: Reject Required File Hardlinks Explicitly

**Files:**
- Modify: `tests/lead-qualification/path-boundary.test.ts`
- Modify: `src/lead-qualification/errors.ts`
- Modify: `src/lead-qualification/path-boundary.ts`
- Modify: `docs/validator.md`

- [ ] **Step 1: Write the failing hardlink tests**

Modify the `node:fs/promises` import in `tests/lead-qualification/path-boundary.test.ts`:

```ts
import { link, mkdir, mkdtemp, realpath, rm, symlink, writeFile } from "node:fs/promises";
```

Add this helper below `async function createValidFolder(parent: string): Promise<string> { ... }`:

```ts
async function replaceRequiredFileWithHardlink(folder: string, file: RequiredFolderFile = "README.md"): Promise<void> {
  const sourcePath = join(folder, "..", `${file}.hardlink-source`);
  const requiredPath = join(folder, file);

  await writeFile(sourcePath, `${file} shared hardlink source\n`);
  await rm(requiredPath);
  await link(sourcePath, requiredPath);
}
```

Add these tests inside the `describe("folder path boundary", () => {` block after the symlink tests:

```ts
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
```

- [ ] **Step 2: Run the focused tests to verify they fail**

Run:

```bash
npm run typecheck
npm test -- tests/lead-qualification/path-boundary.test.ts -t "hardlink"
```

Expected: `npm run typecheck` fails because `"HardlinkRejected"` is not part of `ErrorCode`. The Vitest command fails because current hardlinked files are still treated as regular files.

- [ ] **Step 3: Add the closed error-code registry entry**

Modify `src/lead-qualification/errors.ts` so the `errorCodes` section around file path errors reads:

```ts
  "MissingRequiredFile",
  "UnexpectedFilePresent",
  "NonRegularFile",
  "FileSymlinkRejected",
  "HardlinkRejected",
  "FileTooLarge",
```

- [ ] **Step 4: Implement hardlink rejection before and after open**

Add this helper in `src/lead-qualification/path-boundary.ts` after `function fileSymlinkRejectedError(file: RequiredFolderFile): ValidationError { ... }`:

```ts
function hardlinkRejectedError(file: RequiredFolderFile): ValidationError {
  return createValidationError({
    error_code: "HardlinkRejected",
    check_id: "folder_path",
    file,
    problem: "Required file has more than one hard link.",
    why: "The validator reads only independent regular files inside the supplied folder so customer data cannot be aliased through another filesystem path.",
    fix: `Copy ${file} into a new regular file with a single link, then run validation again.`,
    docs_url: "docs/validator.md#hardlinkrejected",
    blocking: true
  });
}
```

Replace the body of `openRegularRequiredFile` with:

```ts
async function openRegularRequiredFile(file: RequiredFolderFile, path: string): Promise<RequiredFileOpenResult> {
  let handle: RequiredFileHandle;

  try {
    handle = await open(path, requiredFileOpenFlags);
  } catch (error) {
    return { ok: false, error: requiredFileOpenError(file, error) };
  }

  try {
    const fileStat = await handle.stat();
    if (!fileStat.isFile()) {
      await closeFileHandleQuietly(handle);
      return { ok: false, error: nonRegularFileError(file) };
    }

    if (fileStat.nlink > 1) {
      await closeFileHandleQuietly(handle);
      return { ok: false, error: hardlinkRejectedError(file) };
    }

    if (fileStat.size > fileSizeCaps[file]) {
      await closeFileHandleQuietly(handle);
      return { ok: false, error: fileTooLargeError(file) };
    }
  } catch {
    await closeFileHandleQuietly(handle);
    return { ok: false, error: missingRequiredFileError(file) };
  }

  return { ok: true, handle };
}
```

- [ ] **Step 5: Document the new error code**

In `docs/validator.md`, update the Path Safety paragraph to include hardlinks:

```md
The validator rejects symlinked folder roots, folders reached through symlinked parent paths, symlinked required files, hardlinked required files, non-regular required files, missing required files, unexpected files, unreadable folders, and files over the v0.1 size caps. FIFO, socket, and device paths are non-regular paths and are rejected without reading from them. The exact committed synthetic fixture roots under `fixtures/lead-qualification/valid`, `fixtures/lead-qualification/invalid/pii`, and `fixtures/lead-qualification/invalid/bad-reference` are allowed for local verification. Real customer folders and ad hoc local fixtures should stay outside tracked source repositories so raw customer data is not accidentally committed.
```

Add this section after `### FileSymlinkRejected`:

```md
### HardlinkRejected

Problem: a required file has more than one hard link.

Fix: copy the file contents into a new regular file inside the folder, then run validation again.
```

- [ ] **Step 6: Run hardlink and docs checks**

Run:

```bash
npm run typecheck
npm test -- tests/lead-qualification/path-boundary.test.ts -t "hardlink"
npm test -- tests/docs/readme.test.ts -t "validator error-code docs"
```

Expected: all commands PASS.

- [ ] **Step 7: Commit**

```bash
git add src/lead-qualification/errors.ts src/lead-qualification/path-boundary.ts tests/lead-qualification/path-boundary.test.ts docs/validator.md
git commit -m "feat: reject hardlinked skill files"
```

## Task 3: Cover FIFO, Socket, Device, And Swap Rejections

**Files:**
- Modify: `tests/lead-qualification/path-boundary.test.ts`
- Modify: `src/lead-qualification/path-boundary.ts`

- [ ] **Step 1: Write the failing special-node tests**

Add these imports at the top of `tests/lead-qualification/path-boundary.test.ts`:

```ts
import { spawnSync } from "node:child_process";
import { createServer, type Server } from "node:net";
```

Add these helpers below `async function replaceRequiredFileWithHardlink(...) { ... }`:

```ts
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

  const server = createServer();
  await new Promise<void>((resolve, reject) => {
    const onError = (error: Error): void => {
      reject(error);
    };
    server.once("error", onError);
    server.listen(requiredPath, () => {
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
```

Add these tests inside the `describe("folder path boundary", () => {` block after the hardlink tests:

```ts
  it("rejects FIFO required paths without blocking", async () => {
    const root = await createTempRoot();
    const folder = await createValidFolder(root);
    const fifoCreated = await replaceRequiredFileWithFifo(folder);
    if (!fifoCreated) {
      throw new Error("mkfifo command is required for FIFO path-boundary coverage on this platform.");
    }

    const result = await withTimeout(inspectLeadQualificationFolder(folder), 750);

    expectRejected(result, "NonRegularFile");
  });

  it("rejects Unix socket required paths as non-regular files", async () => {
    const root = await createTempRoot();
    const folder = await createValidFolder(root);
    const server = await replaceRequiredFileWithSocket(folder);
    if (!server) {
      throw new Error("Unix socket path-boundary coverage requires a non-Windows platform.");
    }

    try {
      const result = await inspectLeadQualificationFolder(folder);

      expectRejected(result, "NonRegularFile");
    } finally {
      await closeServer(server);
    }
  });

  it("rejects device files through the safe reader", async () => {
    if (process.platform === "win32") {
      throw new Error("Device-file path-boundary coverage requires a POSIX device path.");
    }

    const result = await readRequiredFileSafely("README.md", "/dev/null");

    expect(result.ok).toBe(false);
    if (result.ok) {
      throw new Error("Expected safe read to reject the device file.");
    }
    expect(result.error.error_code).toBe("NonRegularFile");
  });

  it("rejects required files swapped to FIFOs before safe read without blocking", async () => {
    const root = await createTempRoot();
    const folder = await createValidFolder(root);
    const inspected = await inspectLeadQualificationFolder(folder);
    if (!inspected.ok) {
      throw new Error(`Expected valid folder to inspect, got ${inspected.errors[0]?.error_code}.`);
    }
    const fifoCreated = await replaceRequiredFileWithFifo(folder);
    if (!fifoCreated) {
      throw new Error("mkfifo command is required for FIFO swap path-boundary coverage on this platform.");
    }

    const result = await withTimeout(readRequiredFileSafely("README.md", inspected.files["README.md"]), 750);

    expect(result.ok).toBe(false);
    if (result.ok) {
      throw new Error("Expected safe read to reject the swapped FIFO.");
    }
    expect(result.error.error_code).toBe("NonRegularFile");
  });
```

- [ ] **Step 2: Run the focused special-node tests to verify the socket case fails**

Run:

```bash
npm test -- tests/lead-qualification/path-boundary.test.ts -t "FIFO|socket|device"
```

Expected: FAIL on `rejects Unix socket required paths as non-regular files` because the current open-error path can report `MissingRequiredFile` for socket paths. FIFO tests should complete within the timeout because Task 1 already added `O_NONBLOCK`.

- [ ] **Step 3: Classify non-regular paths before opening**

Add this helper after `function requiredFileOpenError(file: RequiredFolderFile, error: unknown): ValidationError { ... }` in `src/lead-qualification/path-boundary.ts`:

```ts
async function inspectRequiredPathBeforeOpen(file: RequiredFolderFile, path: string): Promise<{ ok: true } | { ok: false; error: ValidationError }> {
  try {
    const pathStat = await lstat(path);
    if (pathStat.isSymbolicLink()) {
      return { ok: false, error: fileSymlinkRejectedError(file) };
    }
    if (!pathStat.isFile()) {
      return { ok: false, error: nonRegularFileError(file) };
    }
    if (pathStat.nlink > 1) {
      return { ok: false, error: hardlinkRejectedError(file) };
    }
    return { ok: true };
  } catch (error) {
    if (isErrnoException(error) && error.code === "ELOOP") {
      return { ok: false, error: fileSymlinkRejectedError(file) };
    }
    return { ok: false, error: missingRequiredFileError(file) };
  }
}
```

Then replace the first lines of `openRegularRequiredFile` with:

```ts
async function openRegularRequiredFile(file: RequiredFolderFile, path: string): Promise<RequiredFileOpenResult> {
  const pathInspection = await inspectRequiredPathBeforeOpen(file, path);
  if (!pathInspection.ok) {
    return pathInspection;
  }

  let handle: RequiredFileHandle;
```

Keep the rest of the function from Task 2, including the post-open `fileStat.isFile()`, `fileStat.nlink > 1`, and size checks.

Tighten `requiredFileOpenError` so race-time socket/device open failures also report `NonRegularFile`:

```ts
function requiredFileOpenError(file: RequiredFolderFile, error: unknown): ValidationError {
  if (isErrnoException(error) && error.code === "ELOOP") {
    return fileSymlinkRejectedError(file);
  }
  if (isErrnoException(error) && ["ENXIO", "ENODEV", "EOPNOTSUPP", "ENOTSUP"].includes(error.code ?? "")) {
    return nonRegularFileError(file);
  }
  return missingRequiredFileError(file);
}
```

- [ ] **Step 4: Run the focused special-node tests to verify they pass**

Run:

```bash
npm run typecheck
npm test -- tests/lead-qualification/path-boundary.test.ts -t "FIFO|socket|device"
```

Expected: both commands PASS on macOS. The FIFO tests finish without hitting the 750ms timeout.

- [ ] **Step 5: Commit**

```bash
git add src/lead-qualification/path-boundary.ts tests/lead-qualification/path-boundary.test.ts
git commit -m "test: cover special filesystem node rejection"
```

## Task 4: Full Verification And Follow-Through

**Files:**
- Modify: `docs/validator.md`

- [ ] **Step 1: Confirm the docs mention all path-safety shapes**

Run:

```bash
rg -n "hardlinked|required files|FIFO|socket|device|HardlinkRejected" docs/validator.md
```

Expected: output includes the Path Safety paragraph and the `### HardlinkRejected` section.

- [ ] **Step 2: Run the full local verification path**

Run:

```bash
npm run typecheck
npm test
npm run assert:no-customer-artifacts
npm run scan:customer-artifacts
npm --silent run validate:lead-qualification -- fixtures/lead-qualification/valid
npm --silent run validate:lead-qualification -- fixtures/lead-qualification/invalid/pii
npm --silent run validate:lead-qualification -- fixtures/lead-qualification/invalid/bad-reference
git diff --check
```

Expected:

- `npm run typecheck`: PASS.
- `npm test`: PASS.
- `npm run assert:no-customer-artifacts`: PASS with no tracked customer artifacts.
- `npm run scan:customer-artifacts`: PASS with no customer artifact findings.
- Valid fixture command exits 0 and prints a report with `"status": "passed"`.
- Invalid PII fixture command exits 1 and prints a report containing `"UnsafeCustomerData"`.
- Invalid bad-reference fixture command exits 1 and prints a report containing `"UnknownCanonicalReference"`.
- `git diff --check`: no whitespace errors.

- [ ] **Step 3: Inspect the final diff**

Run:

```bash
git diff -- src/lead-qualification/errors.ts src/lead-qualification/path-boundary.ts tests/lead-qualification/path-boundary.test.ts docs/validator.md
```

Expected: the diff is limited to hardlink policy, nonblocking open flags, special-node tests, and validator docs.

- [ ] **Step 4: Commit final docs or verification adjustments**

If Task 4 produced doc wording adjustments, run:

```bash
git add docs/validator.md
git commit -m "docs: document advanced path safety policy"
```

If Task 4 produced no diff, run:

```bash
git status --short
```

Expected: no uncommitted changes.

## Self-Review

Spec coverage:

- `hardlink-specific policy`: Task 2 adds `HardlinkRejected`, tests inspection and read-time swaps, and documents the policy.
- `FIFO/socket/device nonblocking rejection coverage`: Task 1 pins `O_NONBLOCK`; Task 3 adds FIFO, socket, device, and FIFO-swap tests.
- `deeper path-boundary tests for hostile local filesystem shapes`: Task 2 and Task 3 cover inspection-time and read-time file replacement after a clean folder inspection.
- `synthetic fixtures only`: all new shapes are created in temporary directories or use `/dev/null`; no customer folder is committed.
- `read-only validator`: only inspection/read code is touched; no write mode, API, CRM, chat, voice, database, or network integration is added.

Placeholder scan:

- No placeholder markers remain.
- Each code-changing step includes concrete code and exact commands.
- Each verification step includes expected output or status.

Type consistency:

- `HardlinkRejected` is added to `errorCodes`, used through the existing `ErrorCode` union, documented by `docs/validator.md`, and covered by the existing docs registry test.
- `requiredFileOpenFlags` is exported from `path-boundary.ts` and re-exported by `src/lead-qualification/index.ts` through the existing wildcard export.
- `RequiredFolderFile`, `ValidationError`, and path-boundary result types are reused without introducing a new public API beyond the open-flag constant needed for the regression test.
