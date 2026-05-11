import { useCallback, useEffect, useRef, useState } from "react";
import type { ReviewDetail, ReviewQueueItem } from "@skilllayer/contracts";

import { AdminUsers } from "../features/admin/AdminUsers";
import { Login } from "../features/auth/Login";
import { ReviewQueue } from "../features/reviews/ReviewQueue";
import { ReviewWorkspace } from "../features/reviews/ReviewWorkspace";
import { getMe, getReview, importReview, listReviews, type LocalUser, type SessionToken } from "../shared/api/client";

const defaultToken: SessionToken = "local-dev";

function canImport(token: SessionToken): boolean {
  return token === "local-dev" || token === "local-admin";
}

export function App() {
  const [token, setToken] = useState<SessionToken>(defaultToken);
  const [user, setUser] = useState<LocalUser | undefined>(undefined);
  const [queue, setQueue] = useState<ReviewQueueItem[]>([]);
  const [selectedReviewId, setSelectedReviewId] = useState<string | undefined>(undefined);
  const [detail, setDetail] = useState<ReviewDetail | undefined>(undefined);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const requestGeneration = useRef(0);
  const currentToken = useRef<SessionToken>(defaultToken);
  currentToken.current = token;

  function beginRequest(): number {
    requestGeneration.current += 1;
    return requestGeneration.current;
  }

  function isCurrentRequest(generation: number, requestToken: SessionToken): boolean {
    return generation === requestGeneration.current && requestToken === currentToken.current;
  }

  function isCurrentToken(requestToken: SessionToken): boolean {
    return requestToken === currentToken.current;
  }

  const refresh = useCallback(
    async (preferredReviewId: string | null | undefined = undefined) => {
      const requestToken = token;
      if (!isCurrentToken(requestToken)) {
        return;
      }

      const generation = beginRequest();
      setIsLoading(true);
      setError("");

      try {
        const [meResponse, queueResponse] = await Promise.all([getMe(requestToken), listReviews(requestToken)]);
        if (!isCurrentRequest(generation, requestToken)) {
          return;
        }

        setUser(meResponse.user);
        setQueue(queueResponse.items);

        const nextReviewId = preferredReviewId === null ? undefined : (preferredReviewId ?? selectedReviewId);
        if (nextReviewId === undefined) {
          setSelectedReviewId(undefined);
          setDetail(undefined);
          return;
        }

        setSelectedReviewId(nextReviewId);
        const nextDetail = await getReview(requestToken, nextReviewId);
        if (!isCurrentRequest(generation, requestToken)) {
          return;
        }

        setDetail(nextDetail);
      } catch (loadError) {
        if (!isCurrentRequest(generation, requestToken)) {
          return;
        }

        setError(loadError instanceof Error ? loadError.message : "Unable to load review data.");
        setDetail(undefined);
      } finally {
        if (isCurrentRequest(generation, requestToken)) {
          setIsLoading(false);
        }
      }
    },
    [selectedReviewId, token]
  );

  useEffect(() => {
    setSelectedReviewId(undefined);
    setDetail(undefined);
    setUser(undefined);
    setQueue([]);
    setNotice("Persona changed.");
    void refresh(null);
  }, [token]);

  async function handleSelectReview(reviewId: string) {
    const requestToken = token;
    if (!isCurrentToken(requestToken)) {
      return;
    }

    const generation = beginRequest();
    setSelectedReviewId(reviewId);
    setIsLoading(true);
    setError("");

    try {
      const nextDetail = await getReview(requestToken, reviewId);
      if (!isCurrentRequest(generation, requestToken)) {
        return;
      }

      setDetail(nextDetail);
    } catch (loadError) {
      if (!isCurrentRequest(generation, requestToken)) {
        return;
      }

      setError(loadError instanceof Error ? loadError.message : "Unable to open review.");
      setDetail(undefined);
    } finally {
      if (isCurrentRequest(generation, requestToken)) {
        setIsLoading(false);
      }
    }
  }

  async function handleImportReview() {
    const requestToken = token;
    if (!isCurrentToken(requestToken)) {
      return;
    }

    const generation = beginRequest();
    setNotice("Importing synthetic update.");

    try {
      const response = await importReview(requestToken);
      if (!isCurrentRequest(generation, requestToken)) {
        return;
      }

      setNotice("Synthetic update imported.");
      await refresh(response.reviewId);
    } catch (importError) {
      if (!isCurrentRequest(generation, requestToken)) {
        return;
      }

      setNotice(importError instanceof Error ? importError.message : "Import failed.");
    }
  }

  return (
    <div className="app">
      <header className="app-topbar">
        <Login activeToken={token} onPersonaChange={setToken} />
        <div className="app-topbar__user">
          <span>{user?.displayName ?? "Local reviewer"}</span>
          <span>{user?.roles.join(", ") ?? "dev"}</span>
        </div>
      </header>
      {detail === undefined ? (
        <main className="app-main app-main--queue">
          <ReviewQueue
            items={queue}
            isLoading={isLoading}
            error={error}
            onSelectReview={(reviewId) => void handleSelectReview(reviewId)}
            onImportReview={() => void handleImportReview()}
            canImport={canImport(token)}
          />
          {token === "local-admin" ? <AdminUsers token={token} /> : null}
        </main>
      ) : (
        <ReviewWorkspace token={token} detail={detail} onRefresh={refresh} />
      )}
      {token === "local-admin" && detail !== undefined ? <AdminUsers token={token} /> : null}
      <div className="live-region" role="status" aria-live="polite">
        {notice}
      </div>
    </div>
  );
}
