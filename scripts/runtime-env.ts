import { readFile } from "node:fs/promises";
import path from "node:path";

type ScriptEnv = Record<string, string | undefined>;
type ParsedEnv = Record<string, string>;

interface EnvEntry {
  key: string;
  value: string;
}

const ENV_FILE_NAMES = [".env", ".env.local"] as const;

function unquoteEnvValue(value: string): string {
  const trimmed = value.trim();
  if (trimmed.length >= 2 && trimmed.startsWith('"') && trimmed.endsWith('"')) {
    return trimmed.slice(1, -1);
  }
  if (trimmed.length >= 2 && trimmed.startsWith("'") && trimmed.endsWith("'")) {
    return trimmed.slice(1, -1);
  }
  return trimmed;
}

function parseEnvLine(line: string, filePath: string, lineNumber: number): EnvEntry | null {
  const trimmed = line.trim();
  if (trimmed.length === 0 || trimmed.startsWith("#")) {
    return null;
  }
  const separatorIndex = trimmed.indexOf("=");
  if (separatorIndex <= 0) {
    throw new Error(`Invalid env line in ${filePath}:${lineNumber}`);
  }
  const key = trimmed.slice(0, separatorIndex).trim();
  const value = unquoteEnvValue(trimmed.slice(separatorIndex + 1));
  if (!/^[A-Z0-9_]+$/.test(key)) {
    throw new Error(`Invalid env key in ${filePath}:${lineNumber}`);
  }
  return { key, value };
}

function parseEnvFile(contents: string, filePath: string): ParsedEnv {
  const parsed: ParsedEnv = {};
  const lines = contents.split(/\r?\n/u);
  for (let index = 0; index < lines.length; index += 1) {
    const entry = parseEnvLine(lines[index], filePath, index + 1);
    if (entry) {
      parsed[entry.key] = entry.value;
    }
  }
  return parsed;
}

async function readOptionalEnvFile(filePath: string): Promise<ParsedEnv> {
  try {
    return parseEnvFile(await readFile(filePath, "utf8"), filePath);
  } catch (error) {
    if (error && typeof error === "object" && "code" in error && error.code === "ENOENT") {
      return {};
    }
    throw error;
  }
}

export async function loadScriptEnv(cwd: string, env: ScriptEnv): Promise<ScriptEnv> {
  let fileEnv: ParsedEnv = {};
  for (const fileName of ENV_FILE_NAMES) {
    fileEnv = {
      ...fileEnv,
      ...(await readOptionalEnvFile(path.join(cwd, fileName))),
    };
  }
  return {
    ...fileEnv,
    ...env,
  };
}

function optionalEnvValue(env: ScriptEnv, name: string): string | null {
  const value = env[name]?.trim();
  return value && value.length > 0 ? value : null;
}

export function scriptDatabaseUrl(env: ScriptEnv): string {
  const value = optionalEnvValue(env, "DATABASE_URL") ?? optionalEnvValue(env, "NEON_DATABASE_URL");
  if (!value) {
    throw new Error("DATABASE_URL or NEON_DATABASE_URL is required to connect to Postgres.");
  }
  return value;
}
