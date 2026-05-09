import { exitCodes, summarizeForHuman, validateLeadQualificationFolder } from "../../src/lead-qualification/index.js";

const folderArg = process.argv[2];
const report = await validateLeadQualificationFolder(folderArg);

process.stdout.write(`${JSON.stringify(report, null, 2)}\n`);
process.stderr.write(`${summarizeForHuman(report)}\n`);

if (!folderArg) {
  process.exit(exitCodes.usageError);
}

process.exit(report.status === "passed" ? exitCodes.passed : exitCodes.validationFailed);
