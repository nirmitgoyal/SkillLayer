import { ValidationFailureError } from "@/lib/domain/errors";
import type { SourceType } from "@/lib/domain/types";

interface ConnectorAccountIdArgs {
  externalAccountId: string;
  source: SourceType;
  workspaceId: string;
}

interface SourceRecordIdArgs {
  externalAccountId: string;
  source: SourceType;
  workspaceId: string;
}

interface SyncJobIdArgs {
  source: SourceType;
  startedAt: string;
  workspaceId: string;
}

function assertWorkspaceId(workspaceId: string): string {
  if (workspaceId.trim().length === 0) {
    throw new ValidationFailureError("Workspace id is required for operational id generation", {
      workspaceId,
    });
  }
  return workspaceId;
}

export function buildConnectorAccountId(args: ConnectorAccountIdArgs): string {
  const workspaceId = assertWorkspaceId(args.workspaceId);
  return `conn_${workspaceId}_${args.source}_${args.externalAccountId}`;
}

export function buildSourceRecordId(args: SourceRecordIdArgs): string {
  const workspaceId = assertWorkspaceId(args.workspaceId);
  return `src_${workspaceId}_${args.source}_${args.externalAccountId}`;
}

export function buildSyncJobId(args: SyncJobIdArgs): string {
  const workspaceId = assertWorkspaceId(args.workspaceId);
  return `sync_${workspaceId}_${args.source}_${args.startedAt}`;
}
