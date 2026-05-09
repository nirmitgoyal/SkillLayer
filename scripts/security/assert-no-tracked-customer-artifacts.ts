import { execFileSync } from "node:child_process";

let tracked = "";

try {
  tracked = execFileSync("git", ["ls-files", "artifacts/customers"], { encoding: "utf8" }).trim();
} catch {
  process.stderr.write("::error file=artifacts/customers::Could not verify tracked customer artifacts.\n");
  process.exitCode = 1;
}

if (tracked) {
  process.stderr.write("::error file=artifacts/customers::Tracked customer artifacts are not allowed. Remove them from git.\n");
  process.exitCode = 1;
} else if (process.exitCode !== 1) {
  process.stdout.write("No tracked customer artifacts found.\n");
}
