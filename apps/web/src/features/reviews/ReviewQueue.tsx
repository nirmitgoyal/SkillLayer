import type { ReviewQueueItem } from "@skilllayer/contracts";

import { StatusPill } from "../../shared/components/StatusPill";

type ReviewQueueProps = {
  items: ReviewQueueItem[];
  isLoading: boolean;
  error: string;
  onSelectReview: (reviewId: string) => void;
  onImportReview: () => void;
  canImport: boolean;
};

function stateTone(state: ReviewQueueItem["state"]) {
  if (state === "submitted") {
    return "green" as const;
  }

  if (state === "updated" || state === "dev_draft" || state === "stale_after_update") {
    return "amber" as const;
  }

  return "neutral" as const;
}

export function ReviewQueue({ items, isLoading, error, onSelectReview, onImportReview, canImport }: ReviewQueueProps) {
  return (
    <section className="queue" aria-labelledby="review-queue-heading">
      <div className="section-heading">
        <h1 id="review-queue-heading">Review queue</h1>
        {canImport ? (
          <button className="secondary-button" type="button" onClick={onImportReview}>
            Import synthetic update
          </button>
        ) : null}
      </div>
      {error.length > 0 ? <p className="error-text">{error}</p> : null}
      {isLoading ? <p className="muted-text">Loading reviews...</p> : null}
      {!isLoading && items.length === 0 ? <p className="empty-state">No reviews need your action</p> : null}
      <div className="queue__list">
        {items.map((item) => (
          <button className="queue-row" key={item.reviewId} type="button" onClick={() => onSelectReview(item.reviewId)}>
            <span className="queue-row__main">
              <strong>{item.folderLabel}</strong>
              <span>{item.reviewId}</span>
            </span>
            <span className="queue-row__meta">
              <StatusPill label={item.state.replaceAll("_", " ")} tone={stateTone(item.state)} />
              <span>{item.blockerSummary}</span>
            </span>
            <span className="queue-row__surfaces">
              {item.downstreamSurfaces.map((surface) => (
                <span key={surface.id}>{`${surface.label}: ${surface.coverage.replaceAll("_", " ")}`}</span>
              ))}
            </span>
          </button>
        ))}
      </div>
    </section>
  );
}
