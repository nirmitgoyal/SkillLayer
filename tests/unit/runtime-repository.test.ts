import { beforeEach, describe, expect, it, vi } from "vitest";
import { createOperationalRepository } from "@/lib/runtime/repository";
import type { OperationalRuntimeConfig } from "@/lib/runtime/config";
import type {
  ConnectorAccountRecord,
  EvidenceChunkRecord,
  SkillVersionRecord,
  SourceObjectRecord,
  SourceRecord,
  SyncJobRecord,
} from "@/lib/domain/types";
import type { SkillLayerRepository } from "@/lib/storage/repository";

interface PostgresRepositoryArgs {
  connectionString: string;
  workspaceId: string;
}

type CreatePostgresRepository = (args: PostgresRepositoryArgs) => SkillLayerRepository;

const createPostgresRepositoryMock = vi.hoisted(() => vi.fn<CreatePostgresRepository>());

vi.mock("@/lib/storage/postgres", () => ({
  createPostgresRepository: createPostgresRepositoryMock,
}));

function createRuntimeConfig(args: PostgresRepositoryArgs): OperationalRuntimeConfig {
  return {
    authServiceUrl: "https://auth.example.com",
    databaseUrl: args.connectionString,
    encryptionKeyBase64: Buffer.alloc(32).toString("base64"),
    linearPageSize: 50,
    linearRetryCount: 3,
    notionPageSize: 50,
    notionRetryCount: 3,
    slackPageSize: 100,
    slackRetryCount: 3,
    workspaceId: args.workspaceId,
  };
}

function createRepository(): SkillLayerRepository {
  return {
    listSources: async (): Promise<SourceRecord[]> => [],
    saveSourceRecord: async (source: SourceRecord): Promise<SourceRecord> => source,
    saveConnectorAccount: async (
      account: ConnectorAccountRecord,
    ): Promise<ConnectorAccountRecord> => account,
    getConnectorAccount: async (): Promise<ConnectorAccountRecord | null> => null,
    saveSourceObject: async (sourceObject: SourceObjectRecord): Promise<SourceObjectRecord> =>
      sourceObject,
    saveEvidenceChunk: async (evidence: EvidenceChunkRecord): Promise<EvidenceChunkRecord> =>
      evidence,
    saveSyncJob: async (job: SyncJobRecord): Promise<SyncJobRecord> => job,
    countSourceObjects: async (): Promise<number> => 0,
    listSkillVersions: async (): Promise<SkillVersionRecord[]> => [],
    getSkillVersion: async (): Promise<SkillVersionRecord | null> => null,
    saveSkillVersion: async (version: SkillVersionRecord): Promise<SkillVersionRecord> => version,
    deleteSkillVersion: async (): Promise<void> => undefined,
    setSkillStatus: async (): Promise<void> => undefined,
    listEvidenceByIds: async (): Promise<EvidenceChunkRecord[]> => [],
    listEvidence: async (): Promise<EvidenceChunkRecord[]> => [],
  };
}

describe("createOperationalRepository", () => {
  beforeEach(() => {
    createPostgresRepositoryMock.mockReset();
  });

  it("reuses the repository for the same database URL and workspace", () => {
    const repository = createRepository();
    const config = createRuntimeConfig({
      connectionString: "postgres://skilllayer:skilllayer@localhost:5432/skilllayer",
      workspaceId: "ws_pilot_1",
    });

    createPostgresRepositoryMock.mockReturnValue(repository);

    const firstRepository = createOperationalRepository(config);
    const secondRepository = createOperationalRepository({
      ...config,
    });

    expect(firstRepository).toBe(repository);
    expect(secondRepository).toBe(repository);
    expect(createPostgresRepositoryMock).toHaveBeenCalledTimes(1);
    expect(createPostgresRepositoryMock).toHaveBeenCalledWith({
      connectionString: config.databaseUrl,
      workspaceId: config.workspaceId,
    });
  });
});
