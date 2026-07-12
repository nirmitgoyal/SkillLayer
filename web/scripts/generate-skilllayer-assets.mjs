#!/usr/bin/env node

import { createHash } from "node:crypto";
import { mkdir, readdir, readFile, rm, writeFile } from "node:fs/promises";
import path from "node:path";
import process from "node:process";
import sharp from "sharp";

const REPO_ROOT = path.resolve(import.meta.dirname, "..");
const OUTPUT_DIR = path.join(REPO_ROOT, "public", "skilllayer");
const SOURCE_SVG_ENV_VAR = "SKILLLAYER_SVG_PATH";
const CHECKED_IN_SOURCE_SVG_PATH = path.join(
  OUTPUT_DIR,
  "source",
  "SkillLayer.svg"
);
const SOURCE_SVG_OVERRIDE = process.env[SOURCE_SVG_ENV_VAR];
const SOURCE_SVG_PATH = SOURCE_SVG_OVERRIDE
  ? path.resolve(process.cwd(), SOURCE_SVG_OVERRIDE)
  : CHECKED_IN_SOURCE_SVG_PATH;
const CHECK_MODE = process.argv.includes("--check");

const LIMITATION_NOTE =
  "The source SVG is a bitmap wrapped in SVG markup, so the dark and logotype variants are deterministic copies/renders until separate design masters exist.";

const SVG_FILENAMES = [
  "skilllayer-logo.svg",
  "skilllayer-logo-dark.svg",
  "skilllayer-logotype.svg",
  "skilllayer-logotype-dark.svg",
];

const PNG_FILENAMES = [
  "skilllayer-logo.png",
  "skilllayer-logo-dark.png",
  "skilllayer-logotype.png",
  "skilllayer-logotype-dark.png",
];

function createPngBackedIco(pngBuffer, size) {
  const headerSize = 6;
  const entrySize = 16;
  const dataOffset = headerSize + entrySize;
  const icoBuffer = Buffer.alloc(dataOffset + pngBuffer.length);

  icoBuffer.writeUInt16LE(0, 0);
  icoBuffer.writeUInt16LE(1, 2);
  icoBuffer.writeUInt16LE(1, 4);

  icoBuffer.writeUInt8(size >= 256 ? 0 : size, 6);
  icoBuffer.writeUInt8(size >= 256 ? 0 : size, 7);
  icoBuffer.writeUInt8(0, 8);
  icoBuffer.writeUInt8(0, 9);
  icoBuffer.writeUInt16LE(1, 10);
  icoBuffer.writeUInt16LE(32, 12);
  icoBuffer.writeUInt32LE(pngBuffer.length, 14);
  icoBuffer.writeUInt32LE(dataOffset, 18);

  pngBuffer.copy(icoBuffer, dataOffset);
  return icoBuffer;
}

function hashBuffer(buffer) {
  return createHash("sha256").update(buffer).digest("hex");
}

async function readSourceSvg() {
  return {
    buffer: await readFile(SOURCE_SVG_PATH),
    sourcePath: SOURCE_SVG_PATH,
  };
}

async function buildAssets() {
  const { buffer: sourceSvgBuffer, sourcePath } = await readSourceSvg();
  const renderedPng = await sharp(sourceSvgBuffer)
    .resize(512, 512, {
      fit: "contain",
      background: { r: 0, g: 0, b: 0, alpha: 0 },
    })
    .png()
    .toBuffer();
  const faviconPng = await sharp(sourceSvgBuffer)
    .resize(64, 64, {
      fit: "contain",
      background: { r: 0, g: 0, b: 0, alpha: 0 },
    })
    .png()
    .toBuffer();

  const assets = new Map();
  assets.set("source/SkillLayer.svg", sourceSvgBuffer);

  for (const filename of SVG_FILENAMES) {
    assets.set(filename, sourceSvgBuffer);
  }

  for (const filename of PNG_FILENAMES) {
    assets.set(filename, renderedPng);
  }

  assets.set("skilllayer-favicon.ico", createPngBackedIco(faviconPng, 64));
  return { assets, sourcePath };
}

async function compareOrWriteAsset(filename, expectedBuffer, driftedFiles) {
  const outputPath = path.join(OUTPUT_DIR, filename);
  let currentBuffer = null;

  try {
    currentBuffer = await readFile(outputPath);
  } catch (error) {
    if (error && error.code !== "ENOENT") {
      throw error;
    }
  }

  const matches =
    currentBuffer !== null &&
    currentBuffer.length === expectedBuffer.length &&
    currentBuffer.equals(expectedBuffer);

  if (CHECK_MODE) {
    if (!matches) {
      driftedFiles.push({
        filename,
        expectedHash: hashBuffer(expectedBuffer),
        actualHash: currentBuffer ? hashBuffer(currentBuffer) : "missing",
      });
    }
    return;
  }

  if (!matches) {
    await mkdir(path.dirname(outputPath), { recursive: true });
    await writeFile(outputPath, expectedBuffer);
  }
}

async function reconcileDirectoryContents(expectedFilenames, staleFiles) {
  let existingEntries;

  try {
    existingEntries = await readdir(OUTPUT_DIR, { withFileTypes: true });
  } catch (error) {
    if (CHECK_MODE && error?.code === "ENOENT") {
      return;
    }
    throw error;
  }

  for (const entry of existingEntries) {
    if (!entry.isFile() || expectedFilenames.has(entry.name)) {
      continue;
    }

    if (CHECK_MODE) {
      staleFiles.push(entry.name);
      continue;
    }

    await rm(path.join(OUTPUT_DIR, entry.name), { force: true });
  }
}

async function main() {
  if (!CHECK_MODE) {
    await mkdir(OUTPUT_DIR, { recursive: true });
  }

  let assets;
  let sourcePath;
  try {
    ({ assets, sourcePath } = await buildAssets());
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    const sourceDescription = SOURCE_SVG_OVERRIDE
      ? `${SOURCE_SVG_ENV_VAR} override`
      : "committed repo source";
    console.error(
      `Failed to build SkillLayer assets from ${sourceDescription}: ${SOURCE_SVG_PATH}`
    );
    console.error(`Cause: ${message}`);
    console.error(
      `Default generation and --check use the committed repo source at ${CHECKED_IN_SOURCE_SVG_PATH}.`
    );
    console.error(
      `To use an external canonical SVG, set ${SOURCE_SVG_ENV_VAR} to an existing SVG path before running npm run brand:assets.`
    );
    console.error(LIMITATION_NOTE);
    process.exit(1);
  }

  const driftedFiles = [];
  const entries = [...assets.entries()].sort(([a], [b]) => a.localeCompare(b));
  const expectedFilenames = new Set(entries.map(([filename]) => filename));
  const staleFiles = [];

  await reconcileDirectoryContents(expectedFilenames, staleFiles);

  for (const [filename, buffer] of entries) {
    await compareOrWriteAsset(filename, buffer, driftedFiles);
  }

  if (CHECK_MODE && (driftedFiles.length > 0 || staleFiles.length > 0)) {
    console.error("SkillLayer asset drift detected:");
    for (const drift of driftedFiles) {
      console.error(
        `- ${drift.filename}: expected ${drift.expectedHash}, found ${drift.actualHash}`
      );
    }
    for (const staleFile of staleFiles.sort((a, b) => a.localeCompare(b))) {
      console.error(`- ${staleFile}: unexpected stale file present`);
    }
    console.error(`Refresh the checked-in assets with: npm run brand:assets`);
    console.error(LIMITATION_NOTE);
    process.exit(1);
  }

  if (!CHECK_MODE) {
    console.log(
      `Wrote ${entries.length} SkillLayer asset files to ${OUTPUT_DIR} from ${sourcePath}`
    );
    console.log(LIMITATION_NOTE);
  }
}

await main();
