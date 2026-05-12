import { readdir, readFile, stat } from "node:fs/promises";
import { join, relative, resolve } from "node:path";

import type { FastifyInstance, FastifyReply, FastifyRequest } from "fastify";
import * as z from "zod";

import { validateAgentSkillFolder, type AgentSkillPackageValidationResult } from "../../../../src/agent-skills/package-validator.js";
import { sha256NormalizedText } from "../../../../src/lead-qualification/hash.js";
import {
  getSkillRepoUpdateBranchName,
  SkillRepoAdapterError,
  type SkillRepoAdapter
} from "../github/skill-repo-adapter.js";
import type { LocalJsonStore } from "../store/local-json-store.js";
import type { SkillUpdateRecord } from "../store/types.js";

const changedSkillSchema = z
  .object({
    displayName: z.string().trim().min(1).max(160).regex(/^[A-Za-z0-9][A-Za-z0-9_. -]*$/),
    agentSkillName: z.string().min(1).max(120).regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/),
    relativePath: z.string().min(1).max(240).regex(/^skills\/[a-z0-9]+(?:-[a-z0-9]+)*(?:\/[a-zA-Z0-9_.-]+)*$/)
  })
  .refine((skill) => skill.relativePath === `skills/${skill.agentSkillName}`, {
    message: "Skill relative path must match the agent skill name."
  })
  .strict();

const maxPrPackageFileBytes = 1_048_576;
const fatalUtf8Decoder = new TextDecoder("utf-8", { fatal: true });

class PackageFileCollectionError extends Error {
  readonly code: "PackageFileTooLarge" | "PackageFileUnreadable";
  readonly packagePath: string;

  constructor(code: "PackageFileTooLarge" | "PackageFileUnreadable", packagePath: string) {
    super("Package file could not be prepared for PR creation.");
    this.name = "PackageFileCollectionError";
    this.code = code;
    this.packagePath = packagePath;
  }
}

const updateIdSchema = z
  .string()
  .min(1)
  .max(160)
  .regex(/^[a-z0-9](?:[a-z0-9._-]*[a-z0-9])?$/)
  .refine((value) => !value.includes("..") && !value.endsWith(".lock"), {
    message: "Update ID must be canonical and safe for branch creation."
  });

const skillUpdateBodySchema = z
  .object({
    updateId: updateIdSchema,
    changedSkills: z.array(changedSkillSchema).length(1),
    packagePath: z.string().min(1).max(1_000),
    packageMetadata: z
      .object({
        revision: z.string().min(1).max(120).regex(/^[A-Za-z0-9_.:-]+$/).optional()
      })
      .strict()
      .optional()
  })
  .strict();

type SafeValidationSummary = {
  status: AgentSkillPackageValidationResult["status"];
  summary: AgentSkillPackageValidationResult["summary"];
  checks: Array<{ check_id: string; status: string }>;
  errors: Array<{ code: string; check_id: string; severity: string }>;
};

type PackageFile = {
  path: string;
  content: string;
  contentEncoding?: "utf8" | "base64";
};

function sendUnauthenticated(reply: FastifyReply): FastifyReply {
  return reply.status(401).send({ code: "Unauthenticated", message: "Authentication is required." });
}

function invalidInput(reply: FastifyReply): FastifyReply {
  return reply.status(400).send({ code: "InvalidInput", message: "Request body is invalid." });
}

function safeValidationSummary(result: AgentSkillPackageValidationResult): SafeValidationSummary {
  return {
    status: result.status,
    summary: result.summary,
    checks: result.checks.map((check) => ({ check_id: check.check_id, status: check.status })),
    errors: result.issues
      .filter((issue) => issue.severity === "error")
      .map((issue) => ({ code: issue.code, check_id: issue.check_id, severity: issue.severity }))
  };
}

function validationSummaryHash(summary: SafeValidationSummary): string {
  return sha256NormalizedText(JSON.stringify(summary));
}

function packageCollectionFailureSummary(error: PackageFileCollectionError): SafeValidationSummary {
  return {
    status: "failed",
    summary: {
      kind: "folder",
      file_count: 0,
      directory_count: 0,
      validation_check_ids: ["allowed_entries"]
    },
    checks: [{ check_id: "allowed_entries", status: "failed" }],
    errors: [{ code: error.code, check_id: "allowed_entries", severity: "error" }]
  };
}

function submissionSummaryHash(input: {
  validation: SafeValidationSummary;
  changedSkills: z.infer<typeof changedSkillSchema>[];
  packageMetadata: z.infer<typeof skillUpdateBodySchema>["packageMetadata"];
  files: PackageFile[];
}): string {
  return sha256NormalizedText(
    JSON.stringify({
      validation: input.validation,
      changedSkills: input.changedSkills.map((skill) => ({
        displayName: skill.displayName,
        agentSkillName: skill.agentSkillName,
        relativePath: skill.relativePath
      })),
      packageMetadata: input.packageMetadata ?? {},
      files: input.files.map((file) => ({
        path: file.path,
        contentEncoding: file.contentEncoding ?? "utf8",
        contentHash: sha256NormalizedText(file.content)
      }))
    })
  );
}

function isInsideDirectory(parent: string, child: string): boolean {
  const relativePath = relative(parent, child);
  return relativePath === "" || (!relativePath.startsWith("..") && !relativePath.startsWith("/"));
}

function resolveSyntheticPackagePath(packagePath: string): string | undefined {
  const fixtureRoot = resolve(process.cwd(), "fixtures", "agent-skills");
  const resolvedPath = resolve(packagePath);
  return isInsideDirectory(fixtureRoot, resolvedPath) ? resolvedPath : undefined;
}

async function collectPackageFiles(root: string, skillRelativePath: string, current = root): Promise<PackageFile[]> {
  const items: PackageFile[] = [];

  for (const dirent of await readdir(current, { withFileTypes: true })) {
    const fullPath = join(current, dirent.name);
    if (dirent.isDirectory()) {
      items.push(...(await collectPackageFiles(root, skillRelativePath, fullPath)));
    } else if (dirent.isFile()) {
      const fileRelativePath = relative(root, fullPath).replaceAll("\\", "/");
      const fileStat = await stat(fullPath);
      if (fileStat.size > maxPrPackageFileBytes) {
        throw new PackageFileCollectionError("PackageFileTooLarge", fileRelativePath);
      }
      const content = await readFile(fullPath);
      const text = decodeUtf8(content);
      items.push({
        path: `${skillRelativePath}/${fileRelativePath}`,
        content: text ?? content.toString("base64"),
        ...(text === undefined ? { contentEncoding: "base64" as const } : {})
      });
    }
  }

  return items.sort((left, right) => left.path.localeCompare(right.path));
}

function decodeUtf8(content: Buffer): string | undefined {
  if (content.includes(0)) {
    return undefined;
  }

  try {
    return fatalUtf8Decoder.decode(content);
  } catch {
    return undefined;
  }
}

function splitRepoFullName(repoFullName: string): { owner: string; name: string } | undefined {
  const [owner, name, extra] = repoFullName.split("/");
  if (!owner || !name || extra !== undefined) {
    return undefined;
  }
  return { owner, name };
}

function safeRecord(record: SkillUpdateRecord) {
  return {
    updateId: record.updateId,
    companyId: record.companyId,
    status: record.status,
    changedSkills: record.changedSkills.map((skill) => ({
      displayName: skill.displayName,
      agentSkillName: skill.agentSkillName
    })),
    validationSummaryHash: record.validationSummaryHash,
    repoFullName: record.repoFullName,
    prNumber: record.prNumber,
    prUrl: record.prUrl,
    branchName: record.branchName,
    headSha: record.headSha,
    latestObservedPrHeadSha: record.latestObservedPrHeadSha,
    updatedAt: record.updatedAt
  };
}

function safeAdapterError(error: unknown): { code: string; message: string } {
  if (error instanceof SkillRepoAdapterError) {
    return { code: error.code, message: "Skill repository update could not be completed." };
  }

  return { code: "github_request_failed", message: "Skill repository update could not be completed." };
}

export function registerSkillUpdateRoutes(
  app: FastifyInstance,
  options: { store: LocalJsonStore; skillRepoAdapter: SkillRepoAdapter }
): void {
  app.post("/api/skill-updates", async (request: FastifyRequest, reply: FastifyReply) => {
    const auth = request.auth;
    if (auth === undefined) {
      return sendUnauthenticated(reply);
    }

    const body = skillUpdateBodySchema.safeParse(request.body);
    if (!body.success) {
      return invalidInput(reply);
    }

    const companyId = auth.orgId;
    const now = new Date().toISOString();
    const packagePath = resolveSyntheticPackagePath(body.data.packagePath);
    const existingRecord = await options.store.getSkillUpdateRecord(companyId, body.data.updateId);

    if (packagePath === undefined) {
      const summary: SafeValidationSummary = {
        status: "failed",
        summary: {
          kind: "folder",
          file_count: 0,
          directory_count: 0,
          validation_check_ids: ["package_path"]
        },
        checks: [{ check_id: "package_path", status: "failed" }],
        errors: [{ code: "PackagePathNotSyntheticFixture", check_id: "package_path", severity: "error" }]
      };
      const record = await options.store.upsertSkillUpdateRecord({
        updateId: body.data.updateId,
        companyId,
        status: "validation_failed",
        changedSkills: body.data.changedSkills,
        validationSummaryHash: validationSummaryHash(summary),
        createdAt: existingRecord?.createdAt ?? now,
        updatedAt: now
      });
      return reply.status(422).send({ result: safeRecord(record), validation: summary });
    }

    const validation = await validateAgentSkillFolder(packagePath, { strict: true });
    const summary = safeValidationSummary(validation);
    let packageFiles: PackageFile[] = [];

    if (validation.status === "passed") {
      try {
        packageFiles = await collectPackageFiles(packagePath, body.data.changedSkills[0]!.relativePath);
      } catch (error) {
        const failure =
          error instanceof PackageFileCollectionError
            ? error
            : new PackageFileCollectionError("PackageFileUnreadable", body.data.changedSkills[0]!.relativePath);
        const failureSummary = packageCollectionFailureSummary(failure);
        const record = await options.store.upsertSkillUpdateRecord({
          updateId: body.data.updateId,
          companyId,
          status: "validation_failed",
          changedSkills: body.data.changedSkills,
          validationSummaryHash: validationSummaryHash(failureSummary),
          createdAt: existingRecord?.createdAt ?? now,
          updatedAt: now
        });
        return reply.status(422).send({ result: safeRecord(record), validation: failureSummary });
      }
    }

    const summaryHash =
      validation.status === "passed"
        ? submissionSummaryHash({
            validation: summary,
            changedSkills: body.data.changedSkills,
            packageMetadata: body.data.packageMetadata,
            files: packageFiles
          })
        : validationSummaryHash(summary);

    if (validation.status === "failed") {
      const record = await options.store.upsertSkillUpdateRecord({
        updateId: body.data.updateId,
        companyId,
        status: "validation_failed",
        changedSkills: body.data.changedSkills,
        validationSummaryHash: summaryHash,
        createdAt: existingRecord?.createdAt ?? now,
        updatedAt: now
      });
      return reply.status(422).send({ result: safeRecord(record), validation: summary });
    }

    if (
      existingRecord?.prNumber !== undefined &&
      existingRecord.repoFullName !== undefined &&
      existingRecord.validationSummaryHash === summaryHash
    ) {
      return { result: safeRecord(existingRecord), validation: summary };
    }

    const config = await options.store.getCompanyRepoConfig(companyId);
    if (config === undefined || !config.active) {
      const record = await options.store.upsertSkillUpdateRecord({
        updateId: body.data.updateId,
        companyId,
        status: "pr_create_failed",
        changedSkills: body.data.changedSkills,
        validationSummaryHash: summaryHash,
        createdAt: existingRecord?.createdAt ?? now,
        updatedAt: now
      });
      return reply.status(409).send({
        result: safeRecord(record),
        validation: summary,
        error: { code: "github_config_missing", message: "Skill repository is not configured." }
      });
    }

    const repo = splitRepoFullName(config.repoFullName);
    if (repo === undefined) {
      const record = await options.store.upsertSkillUpdateRecord({
        updateId: body.data.updateId,
        companyId,
        status: "pr_create_failed",
        changedSkills: body.data.changedSkills,
        validationSummaryHash: summaryHash,
        createdAt: existingRecord?.createdAt ?? now,
        updatedAt: now
      });
      return reply.status(409).send({
        result: safeRecord(record),
        validation: summary,
        error: { code: "github_config_missing", message: "Skill repository configuration is invalid." }
      });
    }

    try {
      const pr = await options.skillRepoAdapter.createOrUpdateSkillPr({
        companyId,
        repo: { ...repo, defaultBranch: config.defaultBranch },
        updateId: body.data.updateId,
        branchName: getSkillRepoUpdateBranchName(body.data.updateId),
        skillFolders: await Promise.all(
          body.data.changedSkills.map(async (skill) => ({
            ...skill,
            files:
              skill.relativePath === body.data.changedSkills[0]!.relativePath
                ? packageFiles
                : await collectPackageFiles(packagePath, skill.relativePath)
          }))
        ),
        summary: {
          title: `Update ${body.data.changedSkills.map((skill) => skill.displayName).join(", ")}`,
          body: "Synthetic Agent Skill package validation passed.",
          validationSummaryHash: summaryHash
        }
      });
      const syncedAt = new Date().toISOString();
      const record = await options.store.upsertSkillUpdateRecord({
        updateId: body.data.updateId,
        companyId,
        status: existingRecord?.prNumber === undefined ? "pr_created" : "pr_updated",
        changedSkills: body.data.changedSkills,
        validationSummaryHash: summaryHash,
        repoFullName: pr.repoFullName,
        prNumber: pr.prNumber,
        prUrl: pr.prUrl,
        branchName: pr.branchName,
        headSha: pr.headSha,
        latestObservedPrHeadSha: pr.headSha,
        createdAt: existingRecord?.createdAt ?? syncedAt,
        updatedAt: syncedAt,
        lastSyncedAt: syncedAt
      });

      return { result: safeRecord(record), validation: summary };
    } catch (error) {
      const record = await options.store.upsertSkillUpdateRecord({
        updateId: body.data.updateId,
        companyId,
        status: "pr_create_failed",
        changedSkills: body.data.changedSkills,
        validationSummaryHash: summaryHash,
        createdAt: existingRecord?.createdAt ?? now,
        updatedAt: now
      });
      return reply.status(502).send({ result: safeRecord(record), validation: summary, error: safeAdapterError(error) });
    }
  });
}
