import type { ReviewDetail } from "@skilllayer/contracts";

import { StatusPill } from "../../shared/components/StatusPill";

type ApprovalReadinessPanelProps = {
  detail: ReviewDetail;
};

export function ApprovalReadinessPanel({ detail }: ApprovalReadinessPanelProps) {
  const blockers = detail.submitReadiness.blockers;

  if (detail.state === "approved") {
    return (
      <section className="readiness-panel" aria-labelledby="readiness-heading">
        <div className="section-heading">
          <h2 id="readiness-heading">Approval status</h2>
          <StatusPill label="Approved" tone="green" />
        </div>
        <p className="muted-text">Approved version is locked for local artifact export.</p>
      </section>
    );
  }

  if (detail.state === "submitted") {
    return (
      <section className="readiness-panel" aria-labelledby="readiness-heading">
        <div className="section-heading">
          <h2 id="readiness-heading">Approval status</h2>
          <StatusPill label="Ready" tone="green" />
        </div>
        <p className="muted-text">Submitted version is ready for Manager decision.</p>
      </section>
    );
  }

  if (detail.state === "changes_requested") {
    return (
      <section className="readiness-panel" aria-labelledby="readiness-heading">
        <div className="section-heading">
          <h2 id="readiness-heading">Approval status</h2>
          <StatusPill label="Changes requested" tone="amber" />
        </div>
        <p className="muted-text">Dev can revise the returned review.</p>
      </section>
    );
  }

  return (
    <section className="readiness-panel" aria-labelledby="readiness-heading">
      <div className="section-heading">
        <h2 id="readiness-heading">Approval readiness</h2>
        <StatusPill label={detail.submitReadiness.ready ? "Ready" : "Blocked"} tone={detail.submitReadiness.ready ? "green" : "amber"} />
      </div>
      {blockers.length === 0 ? (
        <p className="muted-text">No server blockers returned.</p>
      ) : (
        <ul className="blocker-list">
          {blockers.map((blocker) => (
            <li className="blocker-list__item" key={`${blocker.code}:${blocker.message}`}>
              <strong>{blocker.code}</strong>
              <span>{blocker.message}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
