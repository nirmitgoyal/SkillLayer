export class FetchError extends Error {
  status: number;
  info: any;
  constructor(message: string, status: number, info: any) {
    super(message);
    this.status = status;
    this.info = info;
  }
}

export class RedirectError extends FetchError {
  constructor(message: string, status: number, info: any) {
    super(message, status, info);
  }
}

const DEFAULT_AUTH_ERROR_MSG =
  "An error occurred while fetching the data, related to the user's authentication status.";

const DEFAULT_ERROR_MSG = "An error occurred while fetching the data.";

/**
 * SWR `onErrorRetry` callback that suppresses automatic retries for
 * authentication errors (401/403). Pass this to any SWR hook whose endpoint
 * requires auth so that unauthenticated pages don't spam the backend.
 */
export const skipRetryOnAuthError: NonNullable<
  import("swr").SWRConfiguration["onErrorRetry"]
> = (error, _key, _config, revalidate, { retryCount }) => {
  if (
    error instanceof FetchError &&
    (error.status === 401 || error.status === 403)
  )
    return;
  // For non-auth errors, retry with exponential backoff
  if (
    _config.errorRetryCount !== undefined &&
    retryCount >= _config.errorRetryCount
  )
    return;
  const delay = Math.min(2000 * 2 ** retryCount, 30000);
  setTimeout(() => revalidate({ retryCount }), delay);
};

// Non-throwing body read. A backend returning an HTML error page (e.g. a 503/502
// from a proxy during a no-preboot redeploy window) used to make `res.json()`
// throw a raw `SyntaxError: Unexpected token '<', "<!DOCTYPE "...`, which then
// masqueraded as the fetch error itself — losing the HTTP status and surfacing a
// cryptic parse message in the UI. Read the body once and parse defensively so
// the caller always gets a status-carrying FetchError instead.
const readErrorInfo = async (res: Response): Promise<unknown> => {
  const text = await res.text();
  if (!text) {
    return null;
  }
  try {
    return JSON.parse(text);
  } catch {
    // Keep a short, non-throwing breadcrumb for debugging; never re-raise.
    return { raw: text.slice(0, 200) };
  }
};

export const errorHandlingFetcher = async <T>(url: string): Promise<T> => {
  const res = await fetch(url);

  if (res.status === 403) {
    const redirect = new RedirectError(
      DEFAULT_AUTH_ERROR_MSG,
      res.status,
      await readErrorInfo(res)
    );
    throw redirect;
  }

  if (!res.ok) {
    const error = new FetchError(
      DEFAULT_ERROR_MSG,
      res.status,
      await readErrorInfo(res)
    );
    throw error;
  }

  // Success body: parse defensively too. A 2xx with a non-JSON body (an upstream
  // proxy can answer 200 with an HTML interstitial) must become a clean
  // status-aware FetchError, not a raw JSON SyntaxError escaping to SWR.
  const text = await res.text();
  try {
    return JSON.parse(text) as T;
  } catch {
    throw new FetchError("Service temporarily unavailable", res.status, {
      raw: text.slice(0, 200),
    });
  }
};
