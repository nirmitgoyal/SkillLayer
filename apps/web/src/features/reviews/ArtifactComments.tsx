import { useState } from "react";
import type { ReviewDetail } from "@skilllayer/contracts";

type ArtifactCommentsProps = {
  detail: ReviewDetail;
  isSaving: boolean;
  onAddComment: (body: string) => Promise<void>;
};

export function ArtifactComments({ detail, isSaving, onAddComment }: ArtifactCommentsProps) {
  const [body, setBody] = useState("");
  const canComment = detail.allowedActions.includes("comment");

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = body.trim();
    if (trimmed.length === 0) {
      return;
    }

    await onAddComment(trimmed);
    setBody("");
  }

  return (
    <section className="comments-panel" aria-labelledby="comments-heading">
      <div className="section-heading">
        <h2 id="comments-heading">Artifact comments</h2>
        <span className="muted-text">{detail.comments.length} total</span>
      </div>
      <div className="comments-list">
        {detail.comments.length === 0 ? <p className="muted-text">No artifact comments yet.</p> : null}
        {detail.comments.map((comment) => (
          <article className="comment-row" key={comment.id}>
            <strong>{comment.authorName}</strong>
            <p>{comment.body}</p>
            <time dateTime={comment.createdAt}>{new Date(comment.createdAt).toLocaleString()}</time>
          </article>
        ))}
      </div>
      {canComment ? (
        <form className="comment-form" onSubmit={handleSubmit}>
          <label className="field-label">
            Add artifact comment
            <textarea value={body} onChange={(event) => setBody(event.target.value)} />
          </label>
          <button className="primary-button" type="submit" disabled={isSaving || body.trim().length === 0}>
            Add comment
          </button>
        </form>
      ) : (
        <p className="muted-text">Commenting is unavailable for this persona or state.</p>
      )}
    </section>
  );
}
