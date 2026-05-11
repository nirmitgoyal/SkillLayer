import { useEffect, useMemo, useState } from "react";
import type { RequiredFolderFile, ReviewDetail } from "@skilllayer/contracts";

import {
  addComment,
  importReview,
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

export function ReviewWorkspace({ token, detail, onRefresh }: ReviewWorkspaceProps) {
  const [selectedFile, setSelectedFile] = useState<RequiredFolderFile>(detail.selectedFile);
  const [activeMobileTab, setActiveMobileTab] = useState<MobileReviewTab>("Files");
  const [content, setContent] = useState(detail.files[detail.selectedFile]);
  const [saveState, setSaveState] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const [commentState, setCommentState] = useState<"idle" | "saving" | "error">("idle");
  const [submitState, setSubmitState] = useState<"idle" | "submitting" | "error">("idle");
  const [message, setMessage] = useState("");

  const files = useMemo(() => fileList(detail), [detail]);
  const editableFiles = useMemo(() => new Set<string>(detail.editableFiles), [detail.editableFiles]);
  const canSave = detail.allowedActions.includes("save_draft") && editableFiles.has(selectedFile);

  useEffect(() => {
    setSelectedFile(detail.selectedFile);
    setContent(detail.files[detail.selectedFile]);
    setSaveState("idle");
    setCommentState("idle");
    setSubmitState("idle");
    setMessage("Review refreshed.");
  }, [detail.currentVersionId, detail.reviewId, detail.selectedFile, detail.files]);

  function selectFile(file: RequiredFolderFile) {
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

  const rightRail = (
    <>
      <ApprovalReadinessPanel detail={detail} />
      <ApprovalActions detail={detail} isSubmitting={submitState === "submitting"} onSubmitReview={handleSubmit} />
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
          <div className="editor-actions">
            <button className="primary-button" type="button" disabled={!canSave || saveState === "saving"} onClick={() => void handleSave()}>
              {saveState === "saving" ? "Saving..." : "Save draft"}
            </button>
            <StatusPill label={saveState} tone={saveState === "error" ? "red" : saveState === "saved" ? "green" : "neutral"} />
          </div>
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
