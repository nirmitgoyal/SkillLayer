import { inflateRawSync } from "node:zlib";

export type ZipEntrySummary = {
  path: string;
  isDirectory: boolean;
  compressedSize: number;
  uncompressedSize: number;
  compressionMethod: number;
  localHeaderOffset: number;
};

export type ZipStructure = {
  entries: ZipEntrySummary[];
  readEntryBytes: (entry: ZipEntrySummary, options?: { maxOutputLength?: number }) => Buffer;
};

const endOfCentralDirectorySignature = 0x06054b50;
const centralDirectoryFileHeaderSignature = 0x02014b50;
const localFileHeaderSignature = 0x04034b50;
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
    const compressionMethod = buffer.readUInt16LE(offset + 10);
    const fileNameLength = buffer.readUInt16LE(offset + 28);
    const extraFieldLength = buffer.readUInt16LE(offset + 30);
    const fileCommentLength = buffer.readUInt16LE(offset + 32);
    const localHeaderOffset = buffer.readUInt32LE(offset + 42);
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
      uncompressedSize,
      compressionMethod,
      localHeaderOffset
    });

    offset = fileNameEnd + extraFieldLength + fileCommentLength;
  }

  return {
    entries,
    readEntryBytes: (entry, options) => readEntryBytes(buffer, entry, options)
  };
}

function readEntryBytes(buffer: Buffer, entry: ZipEntrySummary, options: { maxOutputLength?: number } = {}): Buffer {
  if (entry.isDirectory) {
    return Buffer.alloc(0);
  }

  const offset = entry.localHeaderOffset;
  if (offset + 30 > buffer.length || buffer.readUInt32LE(offset) !== localFileHeaderSignature) {
    throw new Error("ZIP local file header is invalid.");
  }

  const localNameLength = buffer.readUInt16LE(offset + 26);
  const localExtraLength = buffer.readUInt16LE(offset + 28);
  const localNameStart = offset + 30;
  const localNameEnd = localNameStart + localNameLength;
  const dataStart = localNameEnd + localExtraLength;
  const dataEnd = dataStart + entry.compressedSize;
  if (localNameEnd > buffer.length || dataStart > buffer.length || dataEnd > buffer.length) {
    throw new Error("ZIP local file data exceeds archive bounds.");
  }

  const localPath = normalizeZipPath(buffer.toString("utf8", localNameStart, localNameEnd));
  if (localPath !== entry.path) {
    throw new Error("ZIP local file path does not match the central directory.");
  }

  const compressed = buffer.subarray(dataStart, dataEnd);
  if (entry.compressionMethod === 0) {
    if (options.maxOutputLength !== undefined && compressed.length > options.maxOutputLength) {
      throw new Error("ZIP stored entry exceeds the output limit.");
    }
    if (compressed.length !== entry.uncompressedSize) {
      throw new Error("ZIP stored entry size does not match the central directory.");
    }
    return compressed;
  }

  if (entry.compressionMethod === 8) {
    const inflated = inflateRawSync(compressed, { maxOutputLength: options.maxOutputLength });
    if (inflated.length !== entry.uncompressedSize) {
      throw new Error("ZIP deflated entry size does not match the central directory.");
    }
    return inflated;
  }

  throw new Error("ZIP entry uses an unsupported compression method.");
}

function findEndOfCentralDirectory(buffer: Buffer): number {
  const start = Math.max(0, buffer.length - maxEndOfCentralDirectorySearchBytes);

  for (let offset = buffer.length - 22; offset >= start; offset -= 1) {
    if (buffer.readUInt32LE(offset) === endOfCentralDirectorySignature) {
      // Validate that the EOCD record fits within the buffer
      if (offset + 22 > buffer.length) {
        continue;
      }

      // Read the comment length from the EOCD record
      const commentLength = buffer.readUInt16LE(offset + 20);

      // Ensure the entire EOCD record (including comment) fits in the buffer
      if (offset + 22 + commentLength > buffer.length) {
        continue;
      }

      // Optionally check that comment length is within search bounds
      if (commentLength > maxEndOfCentralDirectorySearchBytes) {
        continue;
      }

      return offset;
    }
  }

  return -1;
}

function normalizeZipPath(path: string): string {
  // Detect if the original path ended with a slash
  const hadTrailingSlash = path.endsWith("/");

  // Convert backslashes to forward slashes
  let normalized = path.replace(/\\/g, "/");

  // Collapse duplicate slashes
  normalized = normalized.replace(/\/+/g, "/");

  // Remove leading slashes to ensure relative paths
  normalized = normalized.replace(/^\/+/, "");

  // Split into segments and filter out empty segments and "." segments
  // Keep ".." segments so they can be validated by isSafeZipPath
  const segments = normalized.split("/").filter((segment) => segment !== "" && segment !== ".");

  // Reject paths that would escape above the root
  // This happens when we have leading ".." segments after filtering
  let depth = 0;
  for (const segment of segments) {
    if (segment === "..") {
      depth--;
      if (depth < 0) {
        throw new Error(`Unsafe ZIP path: ${path} attempts to traverse above archive root`);
      }
    } else {
      depth++;
    }
  }

  // Join segments and restore trailing slash if it was present
  const result = segments.join("/");
  return hadTrailingSlash && result.length > 0 ? `${result}/` : result;
}
