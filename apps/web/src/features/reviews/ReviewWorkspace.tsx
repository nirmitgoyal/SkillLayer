import { useEffect, useMemo, useRef, useState } from "react";
import type { RequiredFolderFile, ReviewDetail } from "@skilllayer/contracts";

import {
  addComment,
  approveReview,
  exportApprovalArtifact,
  importReview,
  requestChanges,
  saveDraft,
  submitReview,
  type SessionToken
} from "../../shared/api/client";
import { StatusPill } from "../../shared/components/StatusPill";
import { ApprovalActions } from "./ApprovalActions";
import { ApprovalReadinessPanel } from "./ApprovalReadinessPanel";
import { ArtifactComments } from "./ArtifactComments";
import { ArtifactDiff } from "./ArtifactDiff";
import { ArtifactEditor } from "./ArtifactEditor";
import { type MobileReviewTab, ReviewShell } from "./ReviewShell";

type ReviewWorkspaceProps = {
  token: SessionToken;
  detail: ReviewDetail;
  onRefresh: (preferredReviewId?: string) => Promise<void>;
};

function fileList(detail: ReviewDetail): RequiredFolderFile[] {
  return Object.keys(detail.files) as RequiredFolderFile[];
}

const unsafeRequestChangesPatterns = [
  /\b(?:crm record|raw payload|raw crm|sync to n8n|sync to tool|write to elevenlabs|write to workflow|assign owner|due date|verified live|raw before|raw after|before value|after value)\b/i,
  /\b[A-Z0-9._%+-]{1,64}@[A-Z0-9.-]{1,190}\.[A-Z]{2,24}\b/i,
  /(?<![\p{L}\p{N}])(?=(?:[+()\s./-]*\d){10,15}[+()\s./-]*(?!\d))[+()]?\d[\d\s()./-]*\d(?![\p{L}\p{N}])/u,
  /\b(?:crm|lead|contact)[_-]?[0-9a-z]{6,64}\b/i,
  /\b(raw transcript|verbatim transcript|call recording)\b/i
] as const;

const unsafeRequestChangesMessage = "Request changes rejected. Remove customer data or raw source details and try again.";

function hasUnsafeRequestChangesComment(value: string): boolean {
  return unsafeRequestChangesPatterns.some((pattern) => pattern.test(value));
}

export function ReviewWorkspace({ token, detail, onRefresh }: ReviewWorkspaceProps) {
  const [selectedFile, setSelectedFile] = useState<RequiredFolderFile>(detail.selectedFile);
  const selectedFileRef = useRef<RequiredFolderFile>(detail.selectedFile);
  const reviewIdRef = useRef(detail.reviewId);
  const [activeMobileTab, setActiveMobileTab] = useState<MobileReviewTab>("Files");
  const [content, setContent] = useState(detail.files[detail.selectedFile]);
  const [saveState, setSaveState] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const [commentState, setCommentState] = useState<"idle" | "saving" | "error">("idle");
  const [submitState, setSubmitState] = useState<"idle" | "submitting" | "error">("idle");
  const [decisionState, setDecisionState] = useState<"idle" | "saving" | "error">("idle");
  const [exportState, setExportState] = useState<"idle" | "exporting" | "error">("idle");
  const [requestChangesComment, setRequestChangesComment] = useState("");
  const [requestChangesError, setRequestChangesError] = useState("");
  const [exportedArtifactSummary, setExportedArtifactSummary] = useState("");
  const [message, setMessage] = useState("");

  const files = useMemo(() => fileList(detail), [detail]);
  const editableFiles = useMemo(() => new Set<string>(detail.editableFiles), [detail.editableFiles]);
  const canSave = detail.allowedActions.includes("save_draft") && editableFiles.has(selectedFile);

  useEffect(() => {
    const isSameReview = reviewIdRef.current === detail.reviewId;
    const nextSelectedFile =
      isSameReview && detail.files[selectedFileRef.current] !== undefined ? selectedFileRef.current : detail.selectedFile;

    reviewIdRef.current = detail.reviewId;
    selectedFileRef.current = nextSelectedFile;
    setSelectedFile(nextSelectedFile);
    setContent(detail.files[nextSelectedFile]);
    setSaveState("idle");
    setCommentState("idle");
    setSubmitState("idle");
    setDecisionState("idle");
    setExportState("idle");
    setRequestChangesComment("");
    setRequestChangesError("");
    setMessage("Review refreshed.");
  }, [detail.currentVersionId, detail.reviewId, detail.selectedFile, detail.files]);

  function updateRequestChangesComment(value: string) {
    setRequestChangesComment(value);
    if (requestChangesError) {
      setRequestChangesError("");
    }
  }

  function rejectUnsafeRequestChangesComment() {
    setRequestChangesComment("");
    setRequestChangesError(unsafeRequestChangesMessage);
    setDecisionState("error");
    setMessage(unsafeRequestChangesMessage);
  }

  function selectFile(file: RequiredFolderFile) {
    selectedFileRef.current = file;
    setSelectedFile(file);
    setContent(detail.files[file]);
    setSaveState("idle");
  }

  async function handleSave() {
    if (!canSave) {
      return;
    }

    setSaveState("saving");
    setMessage("Saving draft.");

    try {
      await saveDraft(token, detail.reviewId, { file: selectedFile, content });
      setSaveState("saved");
      setMessage("Draft saved.");
      await onRefresh(detail.reviewId);
    } catch (error) {
      setSaveState("error");
      setMessage(error instanceof Error ? error.message : "Draft save failed.");
    }
  }

  async function handleComment(body: string) {
    setCommentState("saving");
    setMessage("Adding comment.");

    try {
      await addComment(token, detail.reviewId, { body });
      setCommentState("idle");
      setMessage("Comment added.");
      await onRefresh(detail.reviewId);
    } catch (error) {
      setCommentState("error");
      setMessage(error instanceof Error ? error.message : "Comment failed.");
    }
  }

  async function handleSubmit() {
    setSubmitState("submitting");
    setMessage("Submitting review.");

    try {
      await submitReview(token, detail.reviewId);
      setSubmitState("idle");
      setMessage("Review submitted.");
      await onRefresh(detail.reviewId);
    } catch (error) {
      setSubmitState("error");
      setMessage(error instanceof Error ? error.message : "Submit failed.");
      await onRefresh(detail.reviewId);
    }
  }

  async function handleApprove() {
    if (detail.submittedVersionId === undefined) {
      setMessage("Approval requires a submitted version.");
      return;
    }

    setDecisionState("saving");
    setMessage("Approving review.");

    try {
      await approveReview(token, detail.reviewId, {
        submittedVersionId: detail.submittedVersionId,
        contentHash: detail.contentHash
      });
      setDecisionState("idle");
      setMessage("Review approved.");
      await onRefresh(detail.reviewId);
    } catch (error) {
      setDecisionState("error");
      setMessage(error instanceof Error ? error.message : "Approval failed.");
    }
  }

  async function handleRequestChanges() {
    if (detail.submittedVersionId === undefined) {
      setMessage("Request changes requires a submitted version.");
      return;
    }

    if (hasUnsafeRequestChangesComment(requestChangesComment)) {
      rejectUnsafeRequestChangesComment();
      return;
    }

    setDecisionState("saving");
    setMessage("Requesting changes.");
    setRequestChangesError("");

    try {
      await requestChanges(token, detail.reviewId, {
        submittedVersionId: detail.submittedVersionId,
        comment: requestChangesComment
      });
      setRequestChangesComment("");
      setDecisionState("idle");
      setMessage("Changes requested.");
      await onRefresh(detail.reviewId);
    } catch (error) {
      setDecisionState("error");
      if (error instanceof Error && error.message.startsWith("UnsafeInput:")) {
        rejectUnsafeRequestChangesComment();
        return;
      }

      const errorMessage = error instanceof Error ? error.message : "Request changes failed.";
      setRequestChangesError(errorMessage);
      setMessage(errorMessage);
    }
  }

  async function handleExportArtifact() {
    if (detail.approvalDecision.state !== "approved") {
      setMessage("Export requires an approved review.");
      return;
    }

    setExportState("exporting");
    setMessage("Exporting approved artifact.");

    try {
      const artifact = await exportApprovalArtifact(token, detail.reviewId, {
        approvedVersionId: detail.approvalDecision.submittedVersionId
      });
      setExportState("idle");
      setMessage("Approved artifact exported.");
      await onRefresh(detail.reviewId);
      setExportedArtifactSummary(
        [
          artifact.schema_version,
          artifact.artifact_hash,
          artifact.submitted_version_id,
          `Scope: ${artifact.artifact_scope.environment}; production approval: ${artifact.artifact_scope.production_approval ? "yes" : "no"}`,
          `Source update: ${artifact.evidence.source_update_hash}`,
          `Affected rules: ${artifact.evidence.affected_rule_ids.join(", ")}`,
          `Affected scenarios: ${artifact.evidence.affected_scenario_ids.join(", ")}`,
          `Validation snapshot: ${artifact.evidence.validation_snapshot_hash}`,
          `Approval rationale: ${artifact.evidence.approval_rationale}`
        ].join("\n")
      );
    } catch (error) {
      setExportState("error");
      setMessage(error instanceof Error ? error.message : "Artifact export failed.");
    }
  }

  async function handleImport() {
    setMessage("Importing synthetic update.");

    try {
      const response = await importReview(token);
      setMessage("Synthetic update imported.");
      await onRefresh(response.reviewId);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Import failed.");
    }
  }

  const approvalActions = (
    <ApprovalActions
      detail={detail}
      isSubmitting={submitState === "submitting"}
      isDeciding={decisionState === "saving"}
      isExporting={exportState === "exporting"}
      requestChangesComment={requestChangesComment}
      requestChangesError={requestChangesError}
      exportedArtifactSummary={exportedArtifactSummary}
      onRequestChangesCommentChange={updateRequestChangesComment}
      onSubmitReview={handleSubmit}
      onApproveReview={handleApprove}
      onRequestChanges={handleRequestChanges}
      onExportArtifact={handleExportArtifact}
    />
  );

  const rightRail = (
    <>
      <ApprovalReadinessPanel detail={detail} />
      {approvalActions}
      <section className="handoff-panel" aria-labelledby="handoff-heading">
        <div className="section-heading">
          <h2 id="handoff-heading">Handoff</h2>
          <StatusPill label="Read-only" />
        </div>
        <div className="handoff-list">
          {detail.diff.map((entry) => (
            <div className="handoff-row" key={entry.file}>
              <span>{entry.file}</span>
              <span>{entry.changed ? "Review needed" : "No change"}</span>
            </div>
          ))}
        </div>
      </section>
    </>
  );

  return (
    <ReviewShell detail={detail} activeMobileTab={activeMobileTab} onMobileTabChange={setActiveMobileTab} rightRail={rightRail}>
      <section className="approval-summary-mobile" aria-label="Pinned approval summary">
        <ApprovalReadinessPanel detail={detail} />
      </section>
      <div className="workspace-grid">
        <section className="file-browser" data-mobile-visible={activeMobileTab === "Files"} aria-labelledby="files-heading">
          <div className="section-heading">
            <h2 id="files-heading">{detail.folderLabel}</h2>
            <button className="secondary-button" type="button" onClick={handleImport}>
              Import synthetic update
            </button>
          </div>
          <div className="file-list">
            {files.map((file) => (
              <button className="file-list__item" aria-pressed={selectedFile === file} key={file} type="button" onClick={() => selectFile(file)}>
                <span>{file}</span>
                {!editableFiles.has(file) ? <span className="file-list__lock">Read-only</span> : null}
              </button>
            ))}
          </div>
          {detail.allowedActions.includes("save_draft") ? (
            <div className="editor-actions">
              <button className="primary-button" type="button" disabled={!canSave || saveState === "saving"} onClick={() => void handleSave()}>
                {saveState === "saving" ? "Saving..." : "Save draft"}
              </button>
              <StatusPill label={saveState} tone={saveState === "error" ? "red" : saveState === "saved" ? "green" : "neutral"} />
            </div>
          ) : null}
        </section>

        <div className="editor-column" data-mobile-visible={activeMobileTab === "Files"}>
          <ArtifactEditor detail={detail} selectedFile={selectedFile} content={content} onContentChange={setContent} />
        </div>

        <div className="diff-column" data-mobile-visible={activeMobileTab === "Diff"}>
          <ArtifactDiff detail={detail} />
        </div>

        <div className="mobile-only-panel" data-mobile-visible={activeMobileTab === "Blockers"}>
          <ApprovalReadinessPanel detail={detail} />
        </div>

        <div className="mobile-only-panel" data-mobile-visible={activeMobileTab === "Comments"}>
          <ArtifactComments detail={detail} isSaving={commentState === "saving"} onAddComment={handleComment} />
        </div>

        <div className="mobile-only-panel" data-mobile-visible={activeMobileTab === "Handoff"}>
          <section className="handoff-panel" aria-labelledby="mobile-handoff-heading">
            <div className="section-heading">
              <h2 id="mobile-handoff-heading">Handoff</h2>
              <StatusPill label="Read-only" />
            </div>
            <div className="handoff-list">
              {detail.diff.map((entry) => (
                <div className="handoff-row" key={entry.file}>
                  <span>{entry.file}</span>
                  <span>{entry.changed ? "Review needed" : "No change"}</span>
                </div>
              ))}
            </div>
          </section>
        </div>
      </div>
      <section className="desktop-comments">
        <ArtifactComments detail={detail} isSaving={commentState === "saving"} onAddComment={handleComment} />
      </section>
      <div className="live-region" role="status" aria-live="polite">
        {message}
      </div>
    </ReviewShell>
  );
}
