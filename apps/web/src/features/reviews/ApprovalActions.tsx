import type { ReviewDetail } from "@skilllayer/contracts";

type ApprovalActionsProps = {
  detail: ReviewDetail;
  isSubmitting: boolean;
  onSubmitReview: () => Promise<void>;
};

export function ApprovalActions({ detail, isSubmitting, onSubmitReview }: ApprovalActionsProps) {
  const canSubmit = detail.allowedActions.includes("submit") && detail.submitReadiness.ready;
  const disabledReasons = detail.allowedActions.includes("submit")
    ? detail.submitReadiness.blockers.map((blocker) => blocker.message)
    : ["Submit is unavailable for this persona or state."];

  return (
    <section className="approval-actions" aria-labelledby="approval-actions-heading">
      <div className="section-heading">
        <h2 id="approval-actions-heading">Submit for review</h2>
      </div>
      <button className="primary-button" type="button" disabled={!canSubmit || isSubmitting} onClick={() => void onSubmitReview()}>
        {isSubmitting ? "Submitting..." : "Submit"}
      </button>
      {!canSubmit && disabledReasons.length > 0 ? (
        <ul className="disabled-reasons" aria-label="Submit disabled reasons">
          {disabledReasons.map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
