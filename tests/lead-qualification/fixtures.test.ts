import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { parseScenarioSet, parseSkillContract } from "../../src/lead-qualification/index.js";

describe("synthetic lead qualification fixtures", () => {
  it("commits a parseable hello-world fixture", () => {
    const contract = parseSkillContract(JSON.parse(readFileSync("fixtures/lead-qualification/valid/skill_contract.json", "utf8")));
    const scenarios = parseScenarioSet(JSON.parse(readFileSync("fixtures/lead-qualification/valid/scenarios.json", "utf8")));

    expect(contract.skill_version).toBe("lead_qualification_skill.v0.1");
    expect(scenarios.scenarios).toHaveLength(20);
  });
});
