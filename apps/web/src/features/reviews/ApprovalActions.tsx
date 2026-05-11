import type { ReviewDetail } from "@skilllayer/contracts";

type ApprovalActionsProps = {
  detail: ReviewDetail;
  isSubmitting: boolean;
  isDeciding: boolean;
  isExporting: boolean;
  requestChangesComment: string;
  exportedArtifactSummary: string;
  onRequestChangesCommentChange: (value: string) => void;
  onSubmitReview: () => Promise<void>;
  onApproveReview: () => Promise<void>;
  onRequestChanges: () => Promise<void>;
  onExportArtifact: () => Promise<void>;
};

export function ApprovalActions({
  detail,
  isSubmitting,
  isDeciding,
  isExporting,
  requestChangesComment,
  exportedArtifactSummary,
  onRequestChangesCommentChange,
  onSubmitReview,
  onApproveReview,
  onRequestChanges,
  onExportArtifact
}: ApprovalActionsProps) {
  const canSubmit = detail.allowedActions.includes("submit") && detail.submitReadiness.ready;
  const disabledReasons = detail.submitReadiness.blockers.map((blocker) => blocker.message);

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
      {detail.allowedActions.includes("approve") ? (
        <button className="primary-button" type="button" disabled={isDeciding} onClick={() => void onApproveReview()}>
          {isDeciding ? "Approving..." : "Approve"}
        </button>
      ) : null}
      {detail.allowedActions.includes("request_changes") ? (
        <div className="request-changes-form">
          <label htmlFor="request-changes-comment">Request changes comment</label>
          <textarea
            id="request-changes-comment"
            value={requestChangesComment}
            onChange={(event) => onRequestChangesCommentChange(event.target.value)}
          />
          <button
            className="secondary-button"
            type="button"
            disabled={isDeciding || requestChangesComment.trim().length === 0}
            onClick={() => void onRequestChanges()}
          >
            Request changes
          </button>
        </div>
      ) : null}
      {detail.allowedActions.includes("export_approval_artifact") && detail.approvalDecision.state === "approved" ? (
        <div className="artifact-export">
          <button className="primary-button" type="button" disabled={isExporting} onClick={() => void onExportArtifact()}>
            {isExporting ? "Exporting..." : "Export approved artifact"}
          </button>
          {exportedArtifactSummary ? <pre>{exportedArtifactSummary}</pre> : null}
        </div>
      ) : null}
    </section>
  );
}
