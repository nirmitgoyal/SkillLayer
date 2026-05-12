export type ZipEntrySummary = {
  path: string;
  isDirectory: boolean;
  compressedSize: number;
  uncompressedSize: number;
};

export type ZipStructure = {
  entries: ZipEntrySummary[];
};

const endOfCentralDirectorySignature = 0x06054b50;
const centralDirectoryFileHeaderSignature = 0x02014b50;
const maxEndOfCentralDirectorySearchBytes = 65_535 + 22;

export function readZipStructure(input: Uint8Array): ZipStructure {
  const buffer = Buffer.from(input.buffer, input.byteOffset, input.byteLength);
  const eocdOffset = findEndOfCentralDirectory(buffer);
  if (eocdOffset === -1) {
    throw new Error("ZIP end of central directory record was not found.");
  }

  const entryCount = buffer.readUInt16LE(eocdOffset + 10);
  const centralDirectorySize = buffer.readUInt32LE(eocdOffset + 12);
  const centralDirectoryOffset = buffer.readUInt32LE(eocdOffset + 16);
  const centralDirectoryEnd = centralDirectoryOffset + centralDirectorySize;

  if (centralDirectoryOffset < 0 || centralDirectoryEnd > buffer.length) {
    throw new Error("ZIP central directory points outside the archive.");
  }

  const entries: ZipEntrySummary[] = [];
  let offset = centralDirectoryOffset;

  for (let index = 0; index < entryCount; index += 1) {
    if (offset + 46 > centralDirectoryEnd || buffer.readUInt32LE(offset) !== centralDirectoryFileHeaderSignature) {
      throw new Error("ZIP central directory contains an invalid file header.");
    }

    const compressedSize = buffer.readUInt32LE(offset + 20);
    const uncompressedSize = buffer.readUInt32LE(offset + 24);
    const fileNameLength = buffer.readUInt16LE(offset + 28);
    const extraFieldLength = buffer.readUInt16LE(offset + 30);
    const fileCommentLength = buffer.readUInt16LE(offset + 32);
    const fileNameStart = offset + 46;
    const fileNameEnd = fileNameStart + fileNameLength;

    if (fileNameEnd > centralDirectoryEnd) {
      throw new Error("ZIP central directory file name exceeds archive bounds.");
    }

    const rawPath = buffer.toString("utf8", fileNameStart, fileNameEnd);
    const path = normalizeZipPath(rawPath);
    entries.push({
      path,
      isDirectory: path.endsWith("/"),
      compressedSize,
      uncompressedSize
    });

    offset = fileNameEnd + extraFieldLength + fileCommentLength;
  }

  return { entries };
}

function findEndOfCentralDirectory(buffer: Buffer): number {
  const start = Math.max(0, buffer.length - maxEndOfCentralDirectorySearchBytes);

  for (let offset = buffer.length - 22; offset >= start; offset -= 1) {
    if (buffer.readUInt32LE(offset) === endOfCentralDirectorySignature) {
      return offset;
    }
  }

  return -1;
}

function normalizeZipPath(path: string): string {
  return path.replaceAll("\\", "/").replace(/^\/+/, "");
}
