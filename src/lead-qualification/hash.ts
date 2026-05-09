import { createHash } from "node:crypto";

export type Sha256Hash = `sha256:${string}`;

export function normalizeLineEndings(value: string): string {
  return value.replace(/\r\n/g, "\n").replace(/\r/g, "\n");
}

export function sha256NormalizedText(value: string): Sha256Hash {
  const digest = createHash("sha256").update(normalizeLineEndings(value)).digest("hex");
  return `sha256:${digest}`;
}

export function normalizeApprovalForSelfHash(markdown: string): string {
  return normalizeLineEndings(markdown)
    .split("\n")
    .map((line) => {
      if (!line.trim().startsWith("| approval.md |")) {
        return line;
      }
      const cells = line.split("|");
      if (cells.length < 4) {
        return line;
      }
      cells[2] = " ";
      return cells.join("|");
    })
    .join("\n");
}

export function sha256ApprovalSelfHash(markdown: string): Sha256Hash {
  return sha256NormalizedText(normalizeApprovalForSelfHash(markdown));
}
