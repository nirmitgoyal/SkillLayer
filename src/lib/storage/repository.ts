import type {
  ConnectorAccountRecord,
  EvidenceChunkRecord,
  SkillStatus,
  SkillVersionRecord,
  SourceObjectRecord,
  SourceRecord,
  SyncJobRecord,
} from "@/lib/domain/types";

export interface SkillLayerRepository {
  listSources(): Promise<SourceRecord[]>;
  saveSourceRecord(source: SourceRecord): Promise<SourceRecord>;
  saveConnectorAccount(account: ConnectorAccountRecord): Promise<ConnectorAccountRecord>;
  getConnectorAccount(source: ConnectorAccountRecord["source"]): Promise<ConnectorAccountRecord | null>;
  saveSourceObject(sourceObject: SourceObjectRecord): Promise<SourceObjectRecord>;
  saveEvidenceChunk(evidence: EvidenceChunkRecord): Promise<EvidenceChunkRecord>;
  saveSyncJob(job: SyncJobRecord): Promise<SyncJobRecord>;
  countSourceObjects(sourceId: string): Promise<number>;
  listSkillVersions(): Promise<SkillVersionRecord[]>;
  getSkillVersion(skillId: string): Promise<SkillVersionRecord | null>;
  saveSkillVersion(version: SkillVersionRecord): Promise<SkillVersionRecord>;
  deleteSkillVersion(skillId: string, version: string): Promise<void>;
  setSkillStatus(skillId: string, status: SkillStatus): Promise<void>;
  listEvidenceByIds(evidenceIds: string[]): Promise<EvidenceChunkRecord[]>;
  listEvidence(): Promise<EvidenceChunkRecord[]>;
}
