import { requiredFolderFiles, type FileSnapshot } from "../../../../packages/contracts/src/index.js";

export type FolderFileDiff = {
  file: (typeof requiredFolderFiles)[number];
  added: number;
  removed: number;
  changed: boolean;
};

function splitLines(value: string): string[] {
  return value.length === 0 ? [] : value.replace(/\r\n/g, "\n").replace(/\r/g, "\n").split("\n");
}

function countLineDiff(previousText: string, currentText: string): { added: number; removed: number } {
  if (previousText === currentText) {
    return { added: 0, removed: 0 };
  }

  const previousLines = splitLines(previousText);
  const currentLines = splitLines(currentText);
  let prefixLength = 0;
  while (
    prefixLength < previousLines.length &&
    prefixLength < currentLines.length &&
    previousLines[prefixLength] === currentLines[prefixLength]
  ) {
    prefixLength += 1;
  }

  let previousSuffixIndex = previousLines.length - 1;
  let currentSuffixIndex = currentLines.length - 1;
  while (
    previousSuffixIndex >= prefixLength &&
    currentSuffixIndex >= prefixLength &&
    previousLines[previousSuffixIndex] === currentLines[currentSuffixIndex]
  ) {
    previousSuffixIndex -= 1;
    currentSuffixIndex -= 1;
  }

  return {
    added: Math.max(0, currentSuffixIndex - prefixLength + 1),
    removed: Math.max(0, previousSuffixIndex - prefixLength + 1)
  };
}

export function buildFolderDiff(previous: FileSnapshot, current: FileSnapshot): FolderFileDiff[] {
  return requiredFolderFiles.map((file) => {
    const changed = previous[file] !== current[file];
    const { added, removed } = countLineDiff(previous[file], current[file]);

    return {
      file,
      added,
      removed,
      changed
    };
  });
}
