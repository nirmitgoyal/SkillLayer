import type {
  ConnectorAccountRecord,
  EvidenceChunkRecord,
  SkillStatus,
  SkillVersionRecord,
  SourceRecord,
} from "@/lib/domain/types";

export interface SkillLayerRepository {
  listSources(): Promise<SourceRecord[]>;
  saveConnectorAccount(account: ConnectorAccountRecord): Promise<ConnectorAccountRecord>;
  getConnectorAccount(source: ConnectorAccountRecord["source"]): Promise<ConnectorAccountRecord | null>;
  listSkillVersions(): Promise<SkillVersionRecord[]>;
  getSkillVersion(skillId: string): Promise<SkillVersionRecord | null>;
  saveSkillVersion(version: SkillVersionRecord): Promise<SkillVersionRecord>;
  setSkillStatus(skillId: string, status: SkillStatus): Promise<void>;
  listEvidenceByIds(evidenceIds: string[]): Promise<EvidenceChunkRecord[]>;
  listEvidence(): Promise<EvidenceChunkRecord[]>;
}
