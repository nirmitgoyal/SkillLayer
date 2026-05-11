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

  function beginRequest(): number {
    requestGeneration.current += 1;
    return requestGeneration.current;
  }

  function isCurrentRequest(generation: number): boolean {
    return generation === requestGeneration.current;
  }

  const refresh = useCallback(
    async (preferredReviewId: string | null | undefined = undefined) => {
      const generation = beginRequest();
      setIsLoading(true);
      setError("");

      try {
        const [meResponse, queueResponse] = await Promise.all([getMe(token), listReviews(token)]);
        if (!isCurrentRequest(generation)) {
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
        const nextDetail = await getReview(token, nextReviewId);
        if (!isCurrentRequest(generation)) {
          return;
        }

        setDetail(nextDetail);
      } catch (loadError) {
        if (!isCurrentRequest(generation)) {
          return;
        }

        setError(loadError instanceof Error ? loadError.message : "Unable to load review data.");
        setDetail(undefined);
      } finally {
        if (isCurrentRequest(generation)) {
          setIsLoading(false);
        }
      }
    },
    [selectedReviewId, token]
  );

  useEffect(() => {
    setSelectedReviewId(undefined);
    setDetail(undefined);
    setNotice("Persona changed.");
    void refresh(null);
  }, [token]);

  async function handleSelectReview(reviewId: string) {
    const generation = beginRequest();
    setSelectedReviewId(reviewId);
    setIsLoading(true);
    setError("");

    try {
      const nextDetail = await getReview(token, reviewId);
      if (!isCurrentRequest(generation)) {
        return;
      }

      setDetail(nextDetail);
    } catch (loadError) {
      if (!isCurrentRequest(generation)) {
        return;
      }

      setError(loadError instanceof Error ? loadError.message : "Unable to open review.");
      setDetail(undefined);
    } finally {
      if (isCurrentRequest(generation)) {
        setIsLoading(false);
      }
    }
  }

  async function handleImportReview() {
    const generation = beginRequest();
    setNotice("Importing synthetic update.");

    try {
      const response = await importReview(token);
      if (!isCurrentRequest(generation)) {
        return;
      }

      setNotice("Synthetic update imported.");
      await refresh(response.reviewId);
    } catch (importError) {
      if (!isCurrentRequest(generation)) {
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
