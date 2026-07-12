const DEFAULT_ERROR_FALLBACK =
  "The trust-packet request did not return a readable error.";

export function trustPacketErrorDetail(
  error: unknown,
  fallbackDetail = DEFAULT_ERROR_FALLBACK
): string {
  const detail = (error as { info?: { detail?: unknown } } | null)?.info
    ?.detail;
  if (typeof detail === "string" && detail.trim()) {
    return detail;
  }

  if (error instanceof Error && error.message.trim()) {
    return error.message;
  }

  return fallbackDetail;
}
