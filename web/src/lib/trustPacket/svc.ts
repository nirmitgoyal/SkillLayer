import useSWR from "swr";
import { errorHandlingFetcher, skipRetryOnAuthError } from "@/lib/fetcher";
import { FetchError } from "@/lib/fetcher";
import type {
  CandidateDismissReason,
  CandidateReviewProjection,
  PlaygroundRunRequest,
  PlaygroundRunResult,
  SourcePreview,
} from "@/lib/trustPacket/candidates";
import type {
  TrustPacketCandidateIndexResponse,
  TrustPacketProjectionResponse,
  TrustPacketSkillIndexResponse,
} from "@/lib/trustPacket/types";
import type { BusinessType } from "@/lib/trustPacket/suggestionFloor.interfaces";

export const TRUST_PACKET_SKILLS_API = "/api/trust-packet/skills";

const TRUST_PACKET_SWR_CONFIG = {
  onErrorRetry: skipRetryOnAuthError,
  refreshInterval: 15000,
};

// SWR accepts either a fixed interval or a function evaluated against the
// latest data each tick. The reviewer surface uses the function form to poll
// only while skills are still settling and to stop (return 0) once everything
// is terminal — no infinite polling.
type RefreshInterval<Data> =
  | number
  | ((latestData: Data | undefined) => number);

export interface TrustPacketSkillIdentity {
  sourceBundleHash?: string | null;
  runId?: string | null;
}

export function trustPacketSkillApiPath(
  skillSlug: string,
  identity: TrustPacketSkillIdentity = {},
): string {
  const basePath = `${TRUST_PACKET_SKILLS_API}/${encodeURIComponent(skillSlug)}`;
  const params = new URLSearchParams();
  if (identity.sourceBundleHash) {
    params.set("source_bundle_hash", identity.sourceBundleHash);
  }
  if (identity.runId) {
    params.set("run_id", identity.runId);
  }
  const queryString = params.toString();
  return queryString ? `${basePath}?${queryString}` : basePath;
}

export function useTrustPacketSkills(
  refreshInterval: RefreshInterval<TrustPacketSkillIndexResponse> = 0,
) {
  return useSWR<TrustPacketSkillIndexResponse>(
    TRUST_PACKET_SKILLS_API,
    errorHandlingFetcher,
    { onErrorRetry: skipRetryOnAuthError, refreshInterval },
  );
}

export function useTrustPacketSkill(
  skillSlug: string | null | undefined,
  identity: TrustPacketSkillIdentity = {},
) {
  const normalizedSkillSlug = skillSlug?.trim() ?? "";

  return useSWR<TrustPacketProjectionResponse>(
    normalizedSkillSlug
      ? trustPacketSkillApiPath(normalizedSkillSlug, identity)
      : null,
    errorHandlingFetcher,
    TRUST_PACKET_SWR_CONFIG,
  );
}

export async function deleteTrustPacketSkill(skillSlug: string): Promise<void> {
  let response: Response;
  try {
    response = await fetch(trustPacketSkillApiPath(skillSlug), {
      method: "DELETE",
    });
  } catch (error) {
    const info =
      error instanceof Error
        ? { message: error.message, name: error.name }
        : error;
    throw new FetchError("Failed to delete trust-packet skill.", 0, info);
  }

  if (response.ok) {
    return;
  }

  let info: unknown = null;
  try {
    info = await response.json();
  } catch {
    info = null;
  }

  throw new FetchError(
    "Failed to delete trust-packet skill.",
    response.status,
    info,
  );
}

export const TRUST_PACKET_CANDIDATES_API = "/api/trust-packet/candidates";

export function candidateReviewApiPath(candidateId: string): string {
  return `${TRUST_PACKET_CANDIDATES_API}/${encodeURIComponent(candidateId)}`;
}

export function useCandidateReview(candidateId: string | null | undefined) {
  const normalizedId = candidateId?.trim() ?? "";
  return useSWR<CandidateReviewProjection>(
    normalizedId ? candidateReviewApiPath(normalizedId) : null,
    errorHandlingFetcher,
    TRUST_PACKET_SWR_CONFIG,
  );
}

export function useTrustPacketCandidates(
  refreshInterval: RefreshInterval<TrustPacketCandidateIndexResponse> = 0,
) {
  return useSWR<TrustPacketCandidateIndexResponse>(
    TRUST_PACKET_CANDIDATES_API,
    errorHandlingFetcher,
    { onErrorRetry: skipRetryOnAuthError, refreshInterval },
  );
}

export function sourcePreviewApiPath(
  candidateId: string,
  evidenceRef: string,
  token: string,
): string {
  const params = new URLSearchParams({
    evidence_ref: evidenceRef,
    token,
  });
  return `${TRUST_PACKET_CANDIDATES_API}/${encodeURIComponent(
    candidateId,
  )}/source-preview?${params.toString()}`;
}

// Lazy: pass null key until the popover is opened so we never fetch a preview
// the reviewer hasn't asked for.
export function useSourcePreview(
  candidateId: string,
  evidenceRef: string,
  token: string | null,
  enabled: boolean,
) {
  return useSWR<SourcePreview>(
    enabled && token
      ? sourcePreviewApiPath(candidateId, evidenceRef, token)
      : null,
    errorHandlingFetcher,
    { onErrorRetry: skipRetryOnAuthError, revalidateOnFocus: false },
  );
}

export interface RemintedSourceToken {
  token: string;
  expires_at: string;
}

export async function remintSourcePreviewToken(
  candidateId: string,
  evidenceRef: string,
): Promise<RemintedSourceToken> {
  const response = await fetch(
    `${TRUST_PACKET_CANDIDATES_API}/${encodeURIComponent(
      candidateId,
    )}/source-preview-token`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ evidence_ref: evidenceRef }),
    },
  );
  if (!response.ok) {
    let info: unknown = null;
    try {
      info = await response.json();
    } catch {
      info = null;
    }
    throw new FetchError(
      "Failed to refresh source-preview link.",
      response.status,
      info,
    );
  }
  return (await response.json()) as RemintedSourceToken;
}

export function candidatePlaygroundApiPath(candidateId: string): string {
  return `${candidateReviewApiPath(candidateId)}/play`;
}

export async function runCandidatePlayground(
  candidateId: string,
  request: PlaygroundRunRequest,
): Promise<PlaygroundRunResult> {
  let response: Response;
  try {
    response = await fetch(candidatePlaygroundApiPath(candidateId), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(request),
    });
  } catch (error) {
    const info =
      error instanceof Error
        ? { message: error.message, name: error.name }
        : error;
    throw new FetchError("Failed to run the playground.", 0, info);
  }

  if (response.ok) {
    return (await response.json()) as PlaygroundRunResult;
  }

  let info: unknown = null;
  try {
    info = await response.json();
  } catch {
    info = null;
  }
  throw new FetchError("Failed to run the playground.", response.status, info);
}

export async function dismissCandidate(
  candidateId: string,
  reason: CandidateDismissReason,
  notes: string | null,
): Promise<void> {
  const response = await fetch(
    `${TRUST_PACKET_CANDIDATES_API}/${encodeURIComponent(candidateId)}/dismiss`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        reason,
        notes: notes?.trim() ? notes.trim() : null,
      }),
    },
  );
  if (!response.ok) {
    let info: unknown = null;
    try {
      info = await response.json();
    } catch {
      info = null;
    }
    throw new FetchError("Failed to dismiss candidate.", response.status, info);
  }
}

export interface TrustPacketCandidateGenerateResponse {
  candidate_id: string;
  status: string;
  generation_run_id: string;
}

// Promote a candidate into generation (Generate on detected/drift rows, Retry
// on failed rows — same endpoint). Evidence is re-resolved server-side; client
// candidate metadata is never trusted as approval evidence.
export async function generateCandidate(
  candidateId: string,
): Promise<TrustPacketCandidateGenerateResponse> {
  let response: Response;
  try {
    response = await fetch(
      `${TRUST_PACKET_CANDIDATES_API}/${encodeURIComponent(candidateId)}/generate`,
      { method: "POST" },
    );
  } catch (error) {
    const info =
      error instanceof Error
        ? { message: error.message, name: error.name }
        : error;
    throw new FetchError("Failed to generate skill from candidate.", 0, info);
  }

  if (response.ok) {
    return (await response.json()) as TrustPacketCandidateGenerateResponse;
  }

  let info: unknown = null;
  try {
    info = await response.json();
  } catch {
    info = null;
  }
  throw new FetchError(
    "Failed to generate skill from candidate.",
    response.status,
    info,
  );
}

export const TRUST_PACKET_DETECTION_RUN_API = "/api/trust-packet/detection/run";

export interface TrustPacketDetectionRunResponse {
  enqueued: boolean;
  tenant_id: string;
}

export interface TrustPacketDetectionRunOptions {
  // Catalog verticals selected client-side. When non-empty the backend runs the
  // miner in catalog-fill mode; empty/omitted runs the legacy open-ended sweep.
  // Sent verbatim as BusinessType enum values ("ecommerce"/"saas"/"fintech").
  businessTypes?: BusinessType[];
}

// Manually fire the per-tenant detection + auto-PR cycle that otherwise runs
// hourly. Backs the "Suggest Skills" reviewer action.
export async function runTrustPacketDetection(
  mode: "full" | "incremental" = "full",
  options?: TrustPacketDetectionRunOptions,
): Promise<TrustPacketDetectionRunResponse> {
  const body: Record<string, unknown> = { mode };
  if (options?.businessTypes && options.businessTypes.length > 0) {
    body.business_types = options.businessTypes;
  }

  let response: Response;
  try {
    response = await fetch(TRUST_PACKET_DETECTION_RUN_API, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch (error) {
    const info =
      error instanceof Error
        ? { message: error.message, name: error.name }
        : error;
    throw new FetchError("Failed to start skill detection.", 0, info);
  }

  if (response.ok) {
    return (await response.json()) as TrustPacketDetectionRunResponse;
  }

  let info: unknown = null;
  try {
    info = await response.json();
  } catch {
    info = null;
  }
  throw new FetchError(
    "Failed to start skill detection.",
    response.status,
    info,
  );
}
