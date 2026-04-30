import { createPostgresRepository } from "@/lib/storage/postgres";
import type { OperationalRuntimeConfig } from "@/lib/runtime/config";
import type { SkillLayerRepository } from "@/lib/storage/repository";

type RepositoryCache = Map<string, Map<string, SkillLayerRepository>>;

const repositoryCache: RepositoryCache = new Map();

function getWorkspaceRepositories(databaseUrl: string): Map<string, SkillLayerRepository> {
  const cachedRepositories = repositoryCache.get(databaseUrl);
  if (cachedRepositories) {
    return cachedRepositories;
  }

  const workspaceRepositories: Map<string, SkillLayerRepository> = new Map();
  repositoryCache.set(databaseUrl, workspaceRepositories);
  return workspaceRepositories;
}

export function createOperationalRepository(config: OperationalRuntimeConfig): SkillLayerRepository {
  const workspaceRepositories = getWorkspaceRepositories(config.databaseUrl);
  const cachedRepository = workspaceRepositories.get(config.workspaceId);
  if (cachedRepository) {
    return cachedRepository;
  }

  const repository = createPostgresRepository({
    connectionString: config.databaseUrl,
    workspaceId: config.workspaceId,
  });
  workspaceRepositories.set(config.workspaceId, repository);
  return repository;
}
