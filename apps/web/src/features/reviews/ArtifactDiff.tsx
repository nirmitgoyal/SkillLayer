import type { ReviewDetail } from "@skilllayer/contracts";

import { StatusPill } from "../../shared/components/StatusPill";

type ArtifactDiffProps = {
  detail: ReviewDetail;
};

export function ArtifactDiff({ detail }: ArtifactDiffProps) {
  return (
    <section className="artifact-diff" aria-labelledby="artifact-diff-heading">
      <div className="section-heading">
        <h2 id="artifact-diff-heading">Diff</h2>
        <StatusPill label={`Validation ${detail.validation.status}`} tone={detail.validation.status === "passed" ? "green" : "amber"} />
      </div>
      <div className="diff-list">
        {detail.diff.map((entry) => (
          <div className="diff-row" key={entry.file}>
            <span className="diff-row__file">{entry.file}</span>
            <span>{entry.changed ? "Changed" : "Unchanged"}</span>
            <span aria-label={`added ${entry.added} lines`}>{`+${entry.added}`}</span>
            <span aria-label={`removed ${entry.removed} lines`}>{`-${entry.removed}`}</span>
          </div>
        ))}
      </div>
    </section>
  );
}
