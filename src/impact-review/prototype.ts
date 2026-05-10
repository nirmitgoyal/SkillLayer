import { isImpactApprovalActionEnabled, type ImpactReviewIssue } from "./cross-reference.js";
import type { ImpactReview, ImpactReviewBlockingCode } from "./schema.js";

type HandoffTarget = ImpactReview["handoff_targets"][number];
type HandoffState = HandoffTarget["state"];
type MappingState = ImpactReview["mapping"]["state"];
type ScenarioState = ImpactReview["affected_scenarios"][number]["state"];
type StatusClass = "status-danger" | "status-neutral" | "status-ok" | "status-warning";
type DisabledReason = {
  button: string;
  title: string;
  panel: string;
};

const blockerLabels: Record<ImpactReviewBlockingCode, string> = {
  MissingScenarioCoverage: "Missing scenario coverage",
  MappingAmbiguous: "Mapping needs customer clarification",
  MappingUnmapped: "Mapping unavailable for review",
  ValidatorFailed: "Folder validation failed",
  StaleContentHash: "Folder content changed after review",
  UnsafeSourceSummary: "Source summary needs sanitization"
};

const handoffStateLabels: Record<ImpactReview["handoff_targets"][number]["state"], string> = {
  blocked_pending_approval: "Blocked pending approval",
  ready_for_owner: "Ready for handoff review",
  owner_acknowledged: "Handoff review acknowledged",
  implemented_outside_skilllayer: "Implemented outside SkillLayer",
  not_verified: "Needs handoff evidence"
};

const mappingStateLabels: Record<MappingState, string> = {
  mapped: "Mapped",
  mapped_with_warnings: "Mapped with warnings",
  ambiguous: "Needs mapping clarification",
  unmapped: "Not mapped"
};

const scenarioStateLabels: Record<ScenarioState, string> = {
  unchanged: "Unchanged",
  affected_review_required: "Review required",
  updated_expected_outcome: "Expected outcome updated",
  missing_edge_case: "Missing edge-case coverage",
  accepted: "Accepted"
};

const mappingStateClasses: Record<MappingState, StatusClass> = {
  mapped: "status-ok",
  mapped_with_warnings: "status-warning",
  ambiguous: "status-warning",
  unmapped: "status-danger"
};

const scenarioStateClasses: Record<ScenarioState, StatusClass> = {
  unchanged: "status-neutral",
  affected_review_required: "status-warning",
  updated_expected_outcome: "status-warning",
  missing_edge_case: "status-danger",
  accepted: "status-ok"
};

const handoffStateClasses: Record<HandoffState, StatusClass> = {
  blocked_pending_approval: "status-warning",
  ready_for_owner: "status-ok",
  owner_acknowledged: "status-ok",
  implemented_outside_skilllayer: "status-neutral",
  not_verified: "status-warning"
};

const handoffSummaryLabels = {
  blocked: "Blocked pending approval",
  evidence: "Needs handoff evidence",
  ready: "Ready for handoff review",
  acknowledged: "Handoff review acknowledged",
  implemented: "Implemented outside SkillLayer"
} as const;

const blockerSummaryLabels: Record<
  ImpactReviewBlockingCode,
  DisabledReason
> = {
  MissingScenarioCoverage: {
    button: "Approval requires scenario coverage",
    title: "Approval blocked",
    panel: "Missing scenario coverage must be resolved before this fixture can move into approved folder handoff."
  },
  MappingAmbiguous: {
    button: "Approval requires mapping clarification",
    title: "Approval blocked",
    panel: "Mapping needs customer clarification before this fixture can move into approved folder handoff."
  },
  MappingUnmapped: {
    button: "Approval requires mapped rules",
    title: "Approval blocked",
    panel: "Mapping unavailable for review must be resolved before this fixture can move into approved folder handoff."
  },
  ValidatorFailed: {
    button: "Approval requires folder validation",
    title: "Approval blocked",
    panel: "Folder validation must pass before this fixture can move into approved folder handoff."
  },
  StaleContentHash: {
    button: "Approval requires fresh folder content",
    title: "Approval blocked",
    panel: "Folder content changes must be reviewed before this fixture can move into approved folder handoff."
  },
  UnsafeSourceSummary: {
    button: "Approval requires sanitized source summary",
    title: "Approval blocked",
    panel: "Source summary sanitization must be resolved before this fixture can move into approved folder handoff."
  }
};

const approvalStateDisabledReasons: Partial<Record<ImpactReview["approval"]["state"], DisabledReason>> = {
  draft: {
    button: "Approval requires customer review state",
    title: "Draft review",
    panel: "Draft reviews must be moved into customer review before approved folder handoff."
  },
  blocked_mapping: {
    button: "Approval requires mapping clearance",
    title: "Mapping blocked",
    panel: "Mapping blockers must be resolved before this fixture can move into approved folder handoff."
  },
  blocked_validation: {
    button: "Approval requires validation clearance",
    title: "Validation blocked",
    panel: "Validation blockers must be resolved before this fixture can move into approved folder handoff."
  },
  revoked_after_change: {
    button: "Approval requires renewed customer review",
    title: "Approval revoked after change",
    panel: "This review changed after approval and needs renewed customer review before handoff."
  }
};

function escapeHtml(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function renderPillWithLabel(className: StatusClass, label: string): string {
  return `<span class="pill ${className}">${escapeHtml(label)}</span>`;
}

function unsafeFixturePaths(issues: readonly ImpactReviewIssue[]): Set<string> {
  return new Set(issues.filter((issue) => issue.code === "UnsafeImpactFixture").map((issue) => issue.path));
}

function renderFixtureText(path: string, value: string, unsafePaths: ReadonlySet<string>): string {
  if (unsafePaths.has(path)) {
    return "[redacted unsafe fixture text]";
  }

  return escapeHtml(value);
}

function mappingStateLabel(state: MappingState): string {
  return mappingStateLabels[state];
}

function scenarioStateLabel(state: ScenarioState): string {
  return scenarioStateLabels[state];
}

function handoffSummary(targets: readonly HandoffTarget[]): { state: HandoffTarget["state"]; label: string } {
  if (targets.some((target) => target.state === "blocked_pending_approval")) {
    return { state: "blocked_pending_approval", label: handoffSummaryLabels.blocked };
  }
  if (targets.some((target) => target.state === "not_verified")) {
    return { state: "not_verified", label: handoffSummaryLabels.evidence };
  }
  if (targets.every((target) => target.state === "implemented_outside_skilllayer")) {
    return { state: "implemented_outside_skilllayer", label: handoffSummaryLabels.implemented };
  }
  if (targets.some((target) => target.state === "ready_for_owner")) {
    return { state: "ready_for_owner", label: handoffSummaryLabels.ready };
  }

  return { state: "owner_acknowledged", label: handoffSummaryLabels.acknowledged };
}

function isScenarioReady(state: ScenarioState): boolean {
  return state === "accepted" || state === "updated_expected_outcome";
}

function isHandoffTargetReady(target: HandoffTarget): boolean {
  if (target.requires_update) {
    return target.state === "ready_for_owner";
  }

  return target.state === "ready_for_owner" || target.state === "owner_acknowledged" || target.state === "implemented_outside_skilllayer";
}

function disabledReason(review: ImpactReview, issues: readonly ImpactReviewIssue[]): DisabledReason {
  if (issues.length > 0) {
    return {
      button: "Approval requires resolved review issues",
      title: "Review issues found",
      panel: "Reference and fixture-safety issues must be resolved before approved folder handoff."
    };
  }

  const primaryBlocker = review.validation.blocking_codes[0];
  if (primaryBlocker !== undefined) {
    return blockerSummaryLabels[primaryBlocker];
  }

  const approvalStateReason = approvalStateDisabledReasons[review.approval.state];
  if (approvalStateReason !== undefined) {
    return approvalStateReason;
  }

  if (review.mapping.state !== "mapped" || review.mapping.warnings.length > 0) {
    return {
      button: "Approval requires mapping review",
      title: "Mapping review required",
      panel: "Mapping warnings must be reviewed before this fixture can move into approved folder handoff."
    };
  }

  if (review.validation.content_hash_status === "stale") {
    return {
      button: "Approval requires fresh folder content",
      title: "Folder content changed",
      panel: "Folder content changes must be reviewed before this fixture can move into approved folder handoff."
    };
  }

  if (review.affected_rules.some((rule) => rule.state !== "mapped")) {
    return {
      button: "Approval requires mapped rules",
      title: "Rule mapping review required",
      panel: "Affected rules must be mapped before this fixture can move into approved folder handoff."
    };
  }

  if (review.affected_scenarios.some((scenario) => !isScenarioReady(scenario.state))) {
    return {
      button: "Approval requires scenario review",
      title: "Scenario review required",
      panel: "Affected scenarios must be accepted or have updated expected outcomes before approved folder handoff."
    };
  }

  if (review.handoff_targets.some((target) => !isHandoffTargetReady(target))) {
    return {
      button: "Approval requires handoff readiness",
      title: "Handoff review required",
      panel: "Read-only handoff targets must be ready before this fixture can move into approved folder handoff."
    };
  }

  return {
    button: "Approval unavailable",
    title: "Approval unavailable",
    panel: "This fixture needs another review before approved folder handoff."
  };
}

function renderScenarioRows(review: ImpactReview, unsafePaths: ReadonlySet<string>): string {
  return review.affected_scenarios
    .map(
      (scenario, index) => `<tr>
        <td>
          <strong>${renderFixtureText(`affected_scenarios[${index}].title`, scenario.title, unsafePaths)}</strong>
          <span>${renderFixtureText(`affected_scenarios[${index}].scenario_id`, scenario.scenario_id, unsafePaths)}</span>
        </td>
        <td>${renderPillWithLabel(scenarioStateClasses[scenario.state], scenarioStateLabel(scenario.state))}</td>
        <td>${renderFixtureText(`affected_scenarios[${index}].reason`, scenario.reason, unsafePaths)}</td>
      </tr>`
    )
    .join("");
}

function renderChangedFiles(review: ImpactReview): string {
  return review.folder.changed_files.map((file) => `<li><span>${escapeHtml(file)}</span><strong>Changed</strong></li>`).join("");
}

function renderHandoffTargets(review: ImpactReview): string {
  return review.handoff_targets
    .map((target) => {
      const label = target.target === "n8n_chatbot" ? "n8n chatbot" : "ElevenLabs voice";

      return `<article class="handoff-row">
        <div>
          <span>Read-only handoff target</span>
          <strong>${label}</strong>
        </div>
        ${renderPillWithLabel(handoffStateClasses[target.state], handoffStateLabels[target.state])}
      </article>`;
    })
    .join("");
}

export function renderImpactReviewPrototype(review: ImpactReview, issues: readonly ImpactReviewIssue[]): string {
  const approvalEnabled = isImpactApprovalActionEnabled(review, issues);
  const handoffSummaryState = handoffSummary(review.handoff_targets);
  const disabledApprovalReason = disabledReason(review, issues);
  const unsafePaths = unsafeFixturePaths(issues);
  const approvalButton = approvalEnabled
    ? '<button class="approval-button">Approve for handoff</button>'
    : `<button class="approval-button" disabled>${escapeHtml(disabledApprovalReason.button)}</button>`;
  const ruleRows = review.affected_rules
    .map(
      (rule, index) => `<tr>
        <td>
          <strong>${renderFixtureText(`affected_rules[${index}].label`, rule.label, unsafePaths)}</strong>
          <span>${renderFixtureText(`affected_rules[${index}].rule_id`, rule.rule_id, unsafePaths)}</span>
        </td>
        <td>${renderPillWithLabel(mappingStateClasses[rule.state], mappingStateLabel(rule.state))}</td>
      </tr>`
    )
    .join("");
  const blockerRows = review.validation.blocking_codes
    .map((code) => `<li><span>${escapeHtml(blockerLabels[code])}</span><strong>${escapeHtml(code)}</strong></li>`)
    .join("");
  const approvalStatusPanel = approvalEnabled
    ? `<div class="alert status-ready">
            <h2>Ready for approval</h2>
            <p>This fixture is ready for customer review before approved folder handoff.</p>
          </div>`
    : `<div class="alert" role="alert" aria-live="assertive" aria-atomic="true">
            <h2>${escapeHtml(disabledApprovalReason.title)}</h2>
            <p>${escapeHtml(disabledApprovalReason.panel)}</p>
            <ul class="blockers">${blockerRows}</ul>
          </div>`;

  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>SkillLayer Impact review</title>
  <style>
    :root {
      color-scheme: dark;
      --bg: #0f1419;
      --panel: #171d23;
      --panel-strong: #1d252d;
      --line: #2b3540;
      --text: #eff4f7;
      --muted: #9ba7b3;
      --accent: #5cc8a7;
      --warning: #e5b454;
      --danger: #ff7d7d;
      --ok: #7ddc9b;
    }

    * { box-sizing: border-box; }

    body {
      margin: 0;
      min-height: 100vh;
      background: var(--bg);
      color: var(--text);
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      font-size: 14px;
      letter-spacing: 0;
    }

    .workspace {
      display: grid;
      grid-template-columns: 280px minmax(0, 1fr) 340px;
      min-height: 100vh;
    }

    .left-rail, .right-aside {
      background: #12181e;
      border-color: var(--line);
      border-style: solid;
    }

    .left-rail {
      border-width: 0 1px 0 0;
      padding: 24px 16px;
    }

    .right-aside {
      border-width: 0 0 0 1px;
      padding: 24px 18px;
    }

    .brand, .tenant, .section-label, .summary-label, .handoff-row span, td span {
      color: var(--muted);
    }

    .brand {
      display: block;
      margin-bottom: 4px;
      font-size: 12px;
      font-weight: 700;
      text-transform: uppercase;
    }

    .tenant {
      margin: 0 0 22px;
      font-size: 20px;
      font-weight: 700;
    }

    .nav {
      display: grid;
      gap: 6px;
      margin-bottom: 24px;
    }

    .nav a {
      border-radius: 6px;
      color: var(--muted);
      padding: 10px 12px;
      text-decoration: none;
    }

    .nav a.active {
      background: var(--panel-strong);
      color: var(--text);
    }

    .folder-card, .panel, .alert, .handoff-row {
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--panel);
    }

    .folder-card {
      padding: 14px;
    }

    .folder-card strong {
      display: block;
      margin-bottom: 8px;
    }

    .folder-card ul, .changed-files, .blockers {
      list-style: none;
      margin: 0;
      padding: 0;
    }

    .folder-card li, .changed-files li, .blockers li {
      display: flex;
      justify-content: space-between;
      gap: 12px;
      border-top: 1px solid var(--line);
      padding: 9px 0;
      color: var(--muted);
    }

    .content {
      min-width: 0;
      padding: 28px;
    }

    .eyebrow {
      margin: 0 0 8px;
      color: var(--accent);
      font-size: 12px;
      font-weight: 800;
      text-transform: uppercase;
    }

    h1, h2, h3, p {
      margin-top: 0;
    }

    h1 {
      max-width: 820px;
      margin-bottom: 12px;
      font-size: 30px;
      line-height: 1.15;
    }

    .summary {
      max-width: 820px;
      margin-bottom: 20px;
      color: var(--muted);
      line-height: 1.6;
    }

    .summary strong {
      color: var(--text);
    }

    .grid {
      display: grid;
      grid-template-columns: minmax(0, 1fr) minmax(240px, 0.42fr);
      gap: 16px;
      align-items: start;
    }

    .panel, .alert {
      padding: 18px;
    }

    .alert {
      border-color: rgba(255, 125, 125, 0.45);
      background: rgba(255, 125, 125, 0.09);
    }

    .status-ready {
      border-color: rgba(92, 200, 167, 0.45);
      background: rgba(92, 200, 167, 0.1);
    }

    .alert h2, .panel h2, .right-aside h2 {
      margin-bottom: 10px;
      font-size: 16px;
    }

    .approval-button {
      width: 100%;
      min-height: 42px;
      border: 0;
      border-radius: 6px;
      background: var(--accent);
      color: #06110e;
      font-weight: 800;
    }

    .approval-button:disabled {
      cursor: not-allowed;
      background: #34414a;
      color: #b8c1c8;
    }

    table {
      width: 100%;
      border-collapse: collapse;
    }

    th {
      color: var(--muted);
      font-size: 12px;
      text-align: left;
      text-transform: uppercase;
    }

    th, td {
      border-top: 1px solid var(--line);
      padding: 12px 8px;
      vertical-align: top;
    }

    td strong, td span {
      display: block;
    }

    .pill {
      display: inline-flex;
      align-items: center;
      min-height: 24px;
      border-radius: 999px;
      padding: 2px 9px;
      font-size: 12px;
      font-weight: 800;
      white-space: nowrap;
    }

    .status-danger { background: rgba(255, 125, 125, 0.16); color: var(--danger); }
    .status-warning { background: rgba(229, 180, 84, 0.16); color: var(--warning); }
    .status-ok { background: rgba(125, 220, 155, 0.16); color: var(--ok); }
    .status-neutral { background: rgba(155, 167, 179, 0.16); color: var(--muted); }

    .stack {
      display: grid;
      gap: 16px;
    }

    .handoff-row {
      display: flex;
      justify-content: space-between;
      gap: 14px;
      padding: 14px;
    }

    .handoff-row strong {
      display: block;
      margin-top: 4px;
    }

    .aside-note {
      color: var(--muted);
      line-height: 1.5;
    }

    @media (max-width: 1199px) {
      .workspace {
        grid-template-columns: 220px minmax(0, 1fr);
      }

      .right-aside {
        grid-column: 1 / -1;
        border-width: 1px 0 0;
      }
    }

    @media (max-width: 767px) {
      .workspace, .grid {
        grid-template-columns: 1fr;
      }

      .left-rail {
        border-width: 0 0 1px;
      }

      .content {
        padding: 20px 16px;
      }

      h1 {
        font-size: 24px;
      }
    }
  </style>
</head>
<body>
  <div class="workspace">
    <aside class="left-rail">
      <span class="brand">SkillLayer</span>
      <p class="tenant">Synthetic Review Workspace</p>
      <nav class="nav" aria-label="Workspace">
        <a href="#" class="active">Skills</a>
        <a href="#">Connectors</a>
        <a href="#">Workflows</a>
        <a href="#">Suggested Skills</a>
      </nav>
      <section class="folder-card" aria-label="Selected skill folder">
        <strong>${escapeHtml(review.folder.path_label)}</strong>
        <ul>
          ${review.folder.files.map((file) => `<li><span>${escapeHtml(file)}</span></li>`).join("")}
        </ul>
      </section>
    </aside>

    <main class="content">
      <p class="eyebrow">Impact review</p>
      <h1>Budget-rule update requires approval before handoff</h1>
      <p class="summary">
        <span class="summary-label">Upstream budget-rule update interpreted by SkillLayer</span><br>
        <strong>${renderFixtureText("source_summary.sanitized_reason", review.source_summary.sanitized_reason, unsafePaths)}</strong>
        ${renderPillWithLabel(mappingStateClasses[review.mapping.state], mappingStateLabel(review.mapping.state))}
      </p>

      <div class="grid">
        <section class="stack">
          ${approvalStatusPanel}

          <section class="panel">
            <h2>Affected rules</h2>
            <table>
              <thead>
                <tr><th>Rule</th><th>Status</th></tr>
              </thead>
              <tbody>${ruleRows}</tbody>
            </table>
          </section>

          <section class="panel">
            <h2>Affected scenarios</h2>
            <table>
              <thead>
                <tr><th>Scenario</th><th>Status</th><th>Reason</th></tr>
              </thead>
              <tbody>${renderScenarioRows(review, unsafePaths)}</tbody>
            </table>
          </section>
        </section>

        <aside class="stack">
          <section class="panel">
            <h2>Approval control</h2>
            ${approvalButton}
          </section>

          <section class="panel">
            <h2>Changed files</h2>
            <ul class="changed-files">${renderChangedFiles(review)}</ul>
          </section>
        </aside>
      </div>
    </main>

    <aside class="right-aside">
      <h2>Handoff targets</h2>
      <p><strong>${escapeHtml(handoffSummaryState.label)}</strong></p>
      ${renderPillWithLabel(handoffStateClasses[handoffSummaryState.state], handoffSummaryState.label)}
      <p class="aside-note">Implementation targets remain unchanged until approved folder handoff.</p>
      <div class="stack">
        ${renderHandoffTargets(review)}
      </div>
    </aside>
  </div>
</body>
</html>`;
}
