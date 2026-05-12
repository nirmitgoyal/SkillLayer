import type { FastifyInstance, FastifyReply, FastifyRequest } from "fastify";

import type { SkillListItem, SkillListItemStatus } from "../../../../packages/contracts/src/index.js";
import type { LocalJsonStore } from "../store/local-json-store.js";
import type { SkillUpdateRecord } from "../store/types.js";

function sendUnauthenticated(reply: FastifyReply): FastifyReply {
  return reply.status(401).send({ code: "Unauthenticated", message: "Authentication is required." });
}

function statusForSkillTab(record: SkillUpdateRecord): SkillListItemStatus {
  switch (record.status) {
    case "pr_created":
      if (
        record.latestObservedPrHeadSha !== undefined &&
        record.headSha !== undefined &&
        record.latestObservedPrHeadSha !== record.headSha
      ) {
        return "update_received";
      }
      return "update_pending";
    case "pr_updated":
      return "update_received";
    case "pr_merged":
      return "update_accepted";
    case "pr_closed":
      return "update_pending";
    case "validation_failed":
      return "update_pending";
    case "sync_failed":
      return "update_pending";
    case "pr_create_failed":
      return "update_pending";
    default:
      return "update_pending";
  }
}

function toSkillListItems(record: SkillUpdateRecord): Array<{ key: string; item: SkillListItem }> {
  return record.changedSkills.map((skill) => ({
    key: skill.agentSkillName,
    item: {
      agentSkillName: skill.agentSkillName,
      displayName: skill.displayName,
      status: statusForSkillTab(record),
      updatedAt: record.updatedAt
    }
  }));
}

function latestSkillListItems(records: SkillUpdateRecord[]): SkillListItem[] {
  const sortedItems = records
    .flatMap(toSkillListItems)
    .sort((left, right) => {
      const updated = right.item.updatedAt.localeCompare(left.item.updatedAt);
      return updated === 0 ? left.key.localeCompare(right.key) : updated;
    });
  const itemsByAgentSkillName = new Map<string, SkillListItem>();

  for (const { key, item } of sortedItems) {
    if (!itemsByAgentSkillName.has(key)) {
      itemsByAgentSkillName.set(key, item);
    }
  }

  return Array.from(itemsByAgentSkillName.values());
}

export function registerSkillsRoutes(app: FastifyInstance, options: { store: LocalJsonStore }): void {
  app.get("/api/skills", async (request: FastifyRequest, reply: FastifyReply) => {
    const auth = request.auth;
    if (auth === undefined) {
      return sendUnauthenticated(reply);
    }

    const records = await options.store.listSkillUpdateRecords(auth.orgId);

    return { items: latestSkillListItems(records) };
  });
}
