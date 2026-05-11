import type { ReviewDetail } from "@skilllayer/contracts";

type ApprovalActionsProps = {
  detail: ReviewDetail;
  isSubmitting: boolean;
  isDeciding: boolean;
  isExporting: boolean;
  requestChangesComment: string;
  requestChangesError: string;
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
  requestChangesError,
  exportedArtifactSummary,
  onRequestChangesCommentChange,
  onSubmitReview,
  onApproveReview,
  onRequestChanges,
  onExportArtifact
}: ApprovalActionsProps) {
  const canSubmit = detail.allowedActions.includes("submit") && detail.submitReadiness.ready;
  const showSubmit = detail.allowedActions.includes("submit") || detail.allowedActions.includes("save_draft");
  const showApprove = detail.allowedActions.includes("approve");
  const showRequestChanges = detail.allowedActions.includes("request_changes");
  const showExport = detail.allowedActions.includes("export_approval_artifact") && detail.approvalDecision.state === "approved";
  const disabledReasons = detail.submitReadiness.blockers.map((blocker) => blocker.message);
  const heading = showExport ? "Approval artifact" : showApprove || showRequestChanges ? "Manager decision" : "Submit for review";

  if (!showSubmit && !showApprove && !showRequestChanges && !showExport) {
    return null;
  }

  return (
    <section className="approval-actions" aria-labelledby="approval-actions-heading">
      <div className="section-heading">
        <h2 id="approval-actions-heading">{heading}</h2>
      </div>
      {showSubmit ? (
        <button className="primary-button" type="button" disabled={!canSubmit || isSubmitting} onClick={() => void onSubmitReview()}>
          {isSubmitting ? "Submitting..." : "Submit"}
        </button>
      ) : null}
      {showSubmit && !canSubmit && disabledReasons.length > 0 ? (
        <ul className="disabled-reasons" aria-label="Submit disabled reasons">
          {disabledReasons.map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
      ) : null}
      {showApprove ? (
        <button className="primary-button" type="button" disabled={isDeciding} onClick={() => void onApproveReview()}>
          {isDeciding ? "Approving..." : "Approve"}
        </button>
      ) : null}
      {showRequestChanges ? (
        <div className="request-changes-form">
          <label htmlFor="request-changes-comment">Request changes comment</label>
          <textarea
            id="request-changes-comment"
            aria-describedby={requestChangesError ? "request-changes-error" : undefined}
            aria-invalid={requestChangesError ? true : undefined}
            value={requestChangesComment}
            onChange={(event) => onRequestChangesCommentChange(event.target.value)}
          />
          {requestChangesError ? (
            <p className="error-text" id="request-changes-error" role="alert">
              {requestChangesError}
            </p>
          ) : null}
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
      {showExport ? (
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
