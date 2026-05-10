import { mkdir, readFile, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  assertImpactReviewSafeForFixture,
  findImpactReviewReferenceIssues,
  parseImpactReview,
  renderImpactReviewPrototype
} from "../../src/impact-review/index.js";
import { parseScenarioSet, parseSkillContract } from "../../src/lead-qualification/index.js";

const __dirname = dirname(fileURLToPath(import.meta.url));
const fixturePath = "fixtures/impact-review/budget-rule-missing-scenario.json";
const contractPath = "fixtures/lead-qualification/valid/skill_contract.json";
const scenariosPath = "fixtures/lead-qualification/valid/scenarios.json";
const defaultOutputPath = join(__dirname, "../../tmp/fixture-first-prototype.html");
const outputPath = process.argv[2] ?? defaultOutputPath;

const fixture = JSON.parse(await readFile(fixturePath, "utf8"));
const review = parseImpactReview(fixture);
const contract = parseSkillContract(JSON.parse(await readFile(contractPath, "utf8")));
const scenarios = parseScenarioSet(JSON.parse(await readFile(scenariosPath, "utf8")));
const issues = [...findImpactReviewReferenceIssues(review, contract, scenarios), ...assertImpactReviewSafeForFixture(review)];
const html = renderImpactReviewPrototype(review, issues);

await mkdir(dirname(outputPath), { recursive: true });
await writeFile(outputPath, html);

console.log(`Wrote ${outputPath}`);
