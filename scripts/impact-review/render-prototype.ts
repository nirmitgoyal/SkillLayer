import { mkdir, readFile, writeFile } from "node:fs/promises";
import { dirname } from "node:path";
import { parseImpactReview, renderImpactReviewPrototype } from "../../src/impact-review/index.js";

const fixturePath = "fixtures/impact-review/budget-rule-missing-scenario.json";
const defaultOutputPath =
  "/Users/nirmit/.gstack/projects/parthgupta812-SkillLayer/designs/impact-review-handoff-workspace-20260510/fixture-first-prototype.html";
const outputPath = process.argv[2] ?? defaultOutputPath;

const fixture = JSON.parse(await readFile(fixturePath, "utf8"));
const review = parseImpactReview(fixture);
const html = renderImpactReviewPrototype(review);

await mkdir(dirname(outputPath), { recursive: true });
await writeFile(outputPath, html);

console.log(`Wrote ${outputPath}`);
