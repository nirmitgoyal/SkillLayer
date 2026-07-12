import useSWR from "swr";

import { errorHandlingFetcher, FetchError } from "@/lib/fetcher";
import { skipRetryOnAuthError } from "@/lib/fetcher";
import type {
  BusinessType,
  BusinessTypeSelection,
  HiddenSlugsResponse,
  SuggestionFloorWire,
} from "@/lib/trustPacket/suggestionFloor.interfaces";

export const TRUST_PACKET_SUGGESTIONS_API = "/api/trust-packet/suggestions";
export const TRUST_PACKET_BUSINESS_TYPES_API =
  "/api/trust-packet/business-types";

// SWR accepts a fixed interval or a function evaluated against the latest data
// each tick — the floor uses the function form to poll only while a sweep is
// settling/running and stop (return 0) once everything is terminal (T19).
type RefreshInterval<Data> =
  | number
  | ((latestData: Data | undefined) => number);

/**
 * Build the suggestions URL. With no selection we omit the query entirely so the
 * server falls back to the tenant's persisted business-type selection (#259).
 * Each selected vertical is sent as a repeated `business_types` query param to
 * match FastAPI's `list[BusinessType] = Query(...)` binding.
 */
export function suggestionsApiPath(businessTypes: BusinessType[]): string {
  if (businessTypes.length === 0) {
    return TRUST_PACKET_SUGGESTIONS_API;
  }
  const params = new URLSearchParams();
  for (const businessType of businessTypes) {
    params.append("business_types", businessType);
  }
  return `${TRUST_PACKET_SUGGESTIONS_API}?${params.toString()}`;
}

export function useSuggestionFloor(
  businessTypes: BusinessType[],
  refreshInterval: RefreshInterval<SuggestionFloorWire> = 0
) {
  return useSWR<SuggestionFloorWire>(
    suggestionsApiPath(businessTypes),
    errorHandlingFetcher,
    { onErrorRetry: skipRetryOnAuthError, refreshInterval }
  );
}

export function useBusinessTypes() {
  return useSWR<BusinessTypeSelection>(
    TRUST_PACKET_BUSINESS_TYPES_API,
    errorHandlingFetcher,
    { onErrorRetry: skipRetryOnAuthError }
  );
}

async function readErrorInfo(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

// FULL_ADMIN-only setter (#259). A non-admin gets 403 — the FetchError preserves
// the status + parsed detail so the caller can surface "ask an admin".
export async function setBusinessTypes(
  next: BusinessType[]
): Promise<BusinessTypeSelection> {
  let response: Response;
  try {
    response = await fetch(TRUST_PACKET_BUSINESS_TYPES_API, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ business_types: next }),
    });
  } catch (error) {
    const info =
      error instanceof Error
        ? { message: error.message, name: error.name }
        : error;
    throw new FetchError("Failed to save business type.", 0, info);
  }
  if (response.ok) {
    return (await response.json()) as BusinessTypeSelection;
  }
  throw new FetchError(
    "Failed to save business type.",
    response.status,
    await readErrorInfo(response)
  );
}

async function postHiddenSlugsAction(
  slug: string,
  action: "hide" | "unhide"
): Promise<HiddenSlugsResponse> {
  let response: Response;
  try {
    response = await fetch(
      `${TRUST_PACKET_SUGGESTIONS_API}/${encodeURIComponent(slug)}/${action}`,
      { method: "POST" }
    );
  } catch (error) {
    const info =
      error instanceof Error
        ? { message: error.message, name: error.name }
        : error;
    throw new FetchError(`Failed to ${action} suggestion.`, 0, info);
  }
  if (response.ok) {
    return (await response.json()) as HiddenSlugsResponse;
  }
  throw new FetchError(
    `Failed to ${action} suggestion.`,
    response.status,
    await readErrorInfo(response)
  );
}

export function hideSuggestion(slug: string): Promise<HiddenSlugsResponse> {
  return postHiddenSlugsAction(slug, "hide");
}

export function unhideSuggestion(slug: string): Promise<HiddenSlugsResponse> {
  return postHiddenSlugsAction(slug, "unhide");
}
