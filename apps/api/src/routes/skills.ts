import type { FastifyInstance, FastifyReply, FastifyRequest } from "fastify";

import type { SkillListItem, SkillUpdatePrStatus } from "../../../../packages/contracts/src/index.js";
import type { LocalJsonStore } from "../store/local-json-store.js";
import type { SkillUpdateRecord } from "../store/types.js";

function sendUnauthenticated(reply: FastifyReply): FastifyReply {
  return reply.status(401).send({ code: "Unauthenticated", message: "Authentication is required." });
}

function statusForSkillTab(record: SkillUpdateRecord): SkillUpdatePrStatus {
  switch (record.status) {
    case "pr_created":
      if (
        record.latestObservedPrHeadSha !== undefined &&
        record.headSha !== undefined &&
        record.latestObservedPrHeadSha !== record.headSha
      ) {
        return "updated_from_pr";
      }
      return "pr_open";
    case "pr_updated":
      return "updated_from_pr";
    case "validation_failed":
    case "sync_failed":
      return "validation_failed";
    case "pr_create_failed":
      return "validation_pending";
  }
}

function toSkillListItems(record: SkillUpdateRecord): SkillListItem[] {
  if (record.repoFullName === undefined || record.prNumber === undefined) {
    return [];
  }

  return record.changedSkills.map((skill) => ({
    displayName: skill.displayName,
    agentSkillName: skill.agentSkillName,
    status: statusForSkillTab(record),
    repoFullName: record.repoFullName!,
    prNumber: record.prNumber!,
    latestObservedPrHeadSha: record.latestObservedPrHeadSha ?? record.headSha ?? "0000000",
    updatedAt: record.updatedAt
  }));
}

export function registerSkillsRoutes(app: FastifyInstance, options: { store: LocalJsonStore }): void {
  app.get("/api/skills", async (request: FastifyRequest, reply: FastifyReply) => {
    const auth = request.auth;
    if (auth === undefined) {
      return sendUnauthenticated(reply);
    }

    const records = await options.store.listSkillUpdateRecords(auth.orgId);
    const items = records.flatMap(toSkillListItems).sort((left, right) => {
      const updated = right.updatedAt.localeCompare(left.updatedAt);
      return updated === 0 ? left.agentSkillName.localeCompare(right.agentSkillName) : updated;
    });

    return { items };
  });
}
