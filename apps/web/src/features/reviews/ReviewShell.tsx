import type { ReactNode } from "react";
import type { ReviewDetail } from "@skilllayer/contracts";

import { StatusPill } from "../../shared/components/StatusPill";

export type MobileReviewTab = "Files" | "Diff" | "Blockers" | "Comments" | "Handoff";

const railItems = ["Connectors", "Workflows", "Suggested Skills", "Skills"] as const;
const mobileTabs: MobileReviewTab[] = ["Files", "Diff", "Blockers", "Comments", "Handoff"];

type ReviewShellProps = {
  detail: ReviewDetail | undefined;
  activeMobileTab: MobileReviewTab;
  onMobileTabChange: (tab: MobileReviewTab) => void;
  children: ReactNode;
  rightRail: ReactNode;
};

function stateTone(state: ReviewDetail["state"] | undefined) {
  if (state === "submitted") {
    return "green" as const;
  }

  if (state === undefined) {
    return "neutral" as const;
  }

  return "amber" as const;
}

export function ReviewShell({ detail, activeMobileTab, onMobileTabChange, children, rightRail }: ReviewShellProps) {
  const blockerSummary =
    detail === undefined
      ? "Select a review"
      : detail.state === "approved"
        ? "Approved artifact ready"
        : detail.state === "submitted"
          ? "Ready for Manager decision"
          : detail.state === "changes_requested"
            ? "Changes requested"
            : detail.submitReadiness.blockers.length === 0
              ? "No server blockers returned"
              : detail.submitReadiness.blockers.map((blocker) => blocker.message).join("; ");

  return (
    <div className="review-shell">
      <aside className="product-rail" aria-label="Product areas">
        <div className="product-rail__brand">SkillLayer</div>
        <nav className="product-rail__nav">
          {railItems.map((item) => (
            <button className="product-rail__item" aria-current={item === "Skills" ? "page" : undefined} key={item} type="button">
              {item}
            </button>
          ))}
        </nav>
      </aside>
      <div className="review-shell__body">
        <header className="state-strip" aria-label="Review state">
          <span>{detail?.reviewId ?? "No review selected"}</span>
          <StatusPill label={detail?.state ?? "Queue"} tone={stateTone(detail?.state)} />
          <span>{detail === undefined ? "Version -" : `Version ${detail.versionNumber}`}</span>
          <span className="state-strip__blockers">{blockerSummary}</span>
        </header>
        <nav className="mobile-tabs" aria-label="Review workspace tabs">
          {mobileTabs.map((tab) => (
            <button
              aria-pressed={activeMobileTab === tab}
              className="mobile-tabs__button"
              key={tab}
              type="button"
              onClick={() => onMobileTabChange(tab)}
            >
              {tab}
            </button>
          ))}
        </nav>
        <main className="review-shell__main">{children}</main>
      </div>
      <aside className="context-rail" aria-label="Approval context">
        {rightRail}
      </aside>
    </div>
  );
}
