import { spawnSync } from "node:child_process";
import path from "node:path";

const WEB_ROOT = path.resolve(__dirname, "../..");

function runAssetScript(env: Partial<NodeJS.ProcessEnv> = {}) {
  return spawnSync(
    process.execPath,
    ["scripts/generate-skilllayer-assets.mjs", "--check"],
    {
      cwd: WEB_ROOT,
      encoding: "utf8",
      env: {
        ...process.env,
        ...env,
      },
    }
  );
}

describe("SkillLayer asset generator", () => {
  it("passes when checked-in assets match the committed source", () => {
    const result = runAssetScript();

    expect(result.status).toBe(0);
    expect(result.stderr).toBe("");
  });

  it("fails with source guidance when the SVG override is invalid", () => {
    const result = runAssetScript({
      SKILLLAYER_SVG_PATH: "missing-skilllayer-source.svg",
    });

    expect(result.status).not.toBe(0);
    expect(result.stderr).toContain("Failed to build SkillLayer assets");
    expect(result.stderr).toContain("SKILLLAYER_SVG_PATH");
    expect(result.stderr).toContain("Default generation and --check use");
  });
});
