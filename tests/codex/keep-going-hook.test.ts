import { spawnSync } from "node:child_process";
import { mkdtempSync, readdirSync, rmSync, statSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";

const cleanupPaths: string[] = [];
const hookPath = ".codex/hooks/keep_going.py";

function makeTempRoot(): string {
  const root = mkdtempSync(join(tmpdir(), "sl-keep-going-"));
  cleanupPaths.push(root);
  return root;
}

function runHook(input: string, tempRoot = makeTempRoot()) {
  return spawnSync("python3", [hookPath], {
    input,
    encoding: "utf8",
    env: {
      ...process.env,
      TMPDIR: tempRoot
    }
  });
}

function parseStdout(stdout: string): unknown {
  return JSON.parse(stdout.trim());
}

afterEach(() => {
  for (const path of cleanupPaths.splice(0).reverse()) {
    rmSync(path, { recursive: true, force: true });
  }
});

describe("keep-going hook", () => {
  it("continues on malformed input", () => {
    const result = runHook("{");

    expect(result.status).toBe(0);
    expect(parseStdout(result.stdout)).toEqual({ continue: true });
  });

  it("blocks once per session and then continues", () => {
    const tempRoot = makeTempRoot();
    const payload = JSON.stringify({ session_id: "session/with unsafe chars" });

    const first = runHook(payload, tempRoot);
    const second = runHook(payload, tempRoot);

    expect(first.status).toBe(0);
    expect(parseStdout(first.stdout)).toMatchObject({ decision: "block" });
    expect(second.status).toBe(0);
    expect(parseStdout(second.stdout)).toEqual({ continue: true });
  });

  it("stores private state without raw session IDs in filenames", () => {
    const tempRoot = makeTempRoot();
    const sessionId = "sensitive/session@example.com";
    const result = runHook(JSON.stringify({ session_id: sessionId }), tempRoot);
    const stateDir = join(tempRoot, `codex-keep-going-${process.getuid?.() ?? 0}`);
    const entries = readdirSync(stateDir);
    const stateFile = entries.find((entry) => entry.startsWith("state-"));

    expect(result.status).toBe(0);
    expect((statSync(stateDir).mode & 0o777).toString(8)).toBe("700");
    expect(entries.join("\n")).not.toContain(sessionId);
    expect((statSync(join(stateDir, ".state-key")).mode & 0o777).toString(8)).toBe("600");
    expect(stateFile).toBeDefined();
    expect((statSync(join(stateDir, stateFile ?? "")).mode & 0o777).toString(8)).toBe("600");
  });
});
