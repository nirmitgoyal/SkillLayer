# Swish Refund Trust Packet V1 Design

## Source Artifacts

This spec consolidates the requested GStack and repo-local artifacts into a Superpowers planning spec. Review-task metadata, restore comments, duplicated review prose, and implementation-task noise are intentionally omitted. Timestamps are retained only where they are part of the source artifact filenames.

Primary inputs:

- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-design-20260517-153125.md`
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-test-plan-20260518-124733.md`
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/main-reviews.jsonl`
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-ceo-review-20260518-121645.jsonl`
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-eng-review-20260518-124733.jsonl`
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/tasks-devex-review-20260518-125623.jsonl`
- `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/designs/skills-trust-packet-20260517/approved.json`
- `/Users/nirmit/Codebases/skiLLLayer_onyx/DESIGN.md`
- `/Users/nirmit/Codebases/skiLLLayer_onyx/AGENTS.md`
- `/Users/nirmit/Codebases/skiLLLayer_onyx/web/AGENTS.md`

Key source decisions carried forward:

- V1 remains the full Trust Packet Platform premise, with Swish `refund_eligibility` as the first proof case.
- Runtime Skill Folders are agent-agnostic. ElevenLabs is the first install/test profile, not a separate skill-generation branch.
- GitHub PR review is the approval source of truth. The skiLLLayer UI is a read-only reviewer projection, not an approval system.
- The runtime `SKILL.md` must not cite sources. Source provenance belongs in review artifacts, validation output, and the PR.
- The current review verdict is not build-ready. Buyer gates, trust-boundary design, engineering blockers, and DevEx blockers remain explicit pre-build requirements.

## Problem

Companies can connect agents to internal knowledge, but connection alone does not produce a reviewed, portable, executable skill that an engineering team can trust. A refund-policy agent that answers from company knowledge is not enough for Swish. Swish needs a mergeable artifact that shows what policy claims were inferred, which approved evidence supports them, what tests prove behavior, and which blockers should prevent review.

The V1 product is the trust packet around one generated Skill Folder. For Swish, skiLLLayer turns an approved refund-eligibility source bundle into a `refund_eligibility` Skill Folder, a validation-backed GitHub PR, and a reviewer UI projection that makes merge readiness clear.

The core promise is not automatic workflow detection. The core promise is: a Swish tech lead can inspect the generated refund skill and its evidence quickly enough to decide whether to merge.

## Target User

Primary user: the Swish tech lead or engineering owner who can approve or reject a generated `refund_eligibility` PR.

Secondary user: the skiLLLayer operator or implementer running the Swish pilot, preparing source snapshots, generating the packet, and handling validation failures.

The buyer may be different from the reviewer. The spec treats engineering review as the V1 product surface, while the paid-pilot gate must still name the commercial owner, the reviewer, and the acceptance terms.

## V1 Scope

V1 covers one customer, one workflow, one generated skill, and one review path:

- Customer: Swish.
- Skill: `/refund_eligibility`.
- Behavior: answer whether a customer is eligible, ineligible, or needs escalation.
- Input source boundary: a Swish-approved refund-eligibility source bundle.
- Knowledge substrate: reuse Onyx connectors, documents, indexing, ACLs, and retrieval instead of creating a separate knowledge substrate.
- Generated output: an agent-agnostic Skill Folder plus review-only trust-packet artifacts.
- Runtime profile: ElevenLabs install/test instructions only.
- Approval surface: GitHub PR.
- Product UI: desktop reviewer workspace with Skills index and `/refund_eligibility` detail.
- DevEx surface: fixture-first `onyx-cli trust-packet ...` commands, not a new `skilllayer` binary.

The implementation may be manual-assisted for the first pilot as long as the source snapshot, trust-packet contract, validation, and PR review boundaries are real.

## Non-Goals

- Automatic workflow detection across Slack, email, docs, or all company knowledge.
- A broad skill catalog, fake future skill cards, or marketplace behavior.
- In-app approve, reject, or merge controls.
- Hosted/customer-owned Onyx deployment before pilot feedback requires it.
- skiLLLayer-owned ElevenLabs runtime proof in V1. Swish owns runtime testing.
- Agent-specific generated Skill Folders. Runtime outputs stay as profiles around the same core Skill Folder.
- Generating from sources that are not frozen in the approved source snapshot.
- Publishing draft trust packets as installable Onyx `Skill` rows or pushing them to sandboxes before review.
- Filter/sort controls on the one-skill V1 index.
- Phone/tablet UX, full mobile hover replacement, and full screen-reader landmark audit before the Swish pilot.

## Pre-Build Gates

Implementation must not start until these gates are resolved in writing:

1. Swish accepts the paid pilot terms.
2. The `$1000` package boundary is explicit: one skill, setup plus one skill, maintenance, or another defined package.
3. Swish names the tech lead who can approve or reject the PR.
4. Swish confirms the GitHub target repo or approves creating one.
5. Swish approves the exact refund-eligibility source bundle, including source systems, source IDs, allowed data points, and evidence disclosure boundaries.
6. Swish confirms who owns ElevenLabs runtime testing.
7. Swish approves the eval bar. Five handpicked cases are acceptable only if Swish explicitly accepts that as a pilot-level risk; otherwise the target is a broader historical-case packet covering false positives, false negatives, escalation, duplicate payment, missing information, and source conflicts.

Engineering pre-build blockers:

- Add an immutable approved-source snapshot contract before generation.
- Separate draft trust packets from installable skills and sandbox push.
- Define a canonical `trust_packet.json` schema.
- Add durable generation job state and idempotency.
- Define GitHub publisher behavior for exact-head writes, stale branches, closed/merged PRs, permissions, Actions-disabled states, rate limits, and safe PR URLs.
- Repair or replace the skipped skills integration-test baseline before extending the skills subsystem.
- Add prompt-injection controls, explicit `LLMFlow` tags, and evidence-disclosure safety.
- Define one shared readiness status precedence model.

DevEx pre-build blockers:

- Provide a sub-5-minute fixture quickstart.
- Use `onyx-cli trust-packet demo`, `onyx-cli trust-packet validate`, and `onyx-cli trust-packet publish --draft --dry-run` as the command family.
- Add quickstart, schema, error catalog, example outputs, golden fixtures, and dry-run PR preview.

## Trust Packet Contract

`trust_packet.json` is the canonical versioned contract. It is the source for derived artifacts, PR body content, CI validation, UI DTOs, and status calculation.

Required top-level concepts:

- `schema_version`: version of the trust-packet schema.
- `packet_id`: stable identifier for this generated packet.
- `customer`: Swish.
- `skill_id`: `refund_eligibility`.
- `source_snapshot`: immutable approved-source snapshot metadata and hash.
- `generation_run`: run ID, model/provider metadata where safe, input snapshot hash, output artifact hash, and timestamps needed for freshness.
- `claims`: policy claims inferred from approved evidence.
- `evidence`: approved snippets and source metadata used for review.
- `tests`: deterministic and eval cases linked to claims.
- `blockers`: missing evidence, source conflict, unsafe evidence, failed test, stale source, insufficient tests, disclosure issue, or GitHub issue.
- `runtime_profiles`: ElevenLabs install/test instructions for V1; future profiles must wrap the same agent-agnostic skill.
- `status_inputs`: GitHub PR URL, expected head SHA, validation run SHA, check status, freshness, and permission state.
- `disclosure`: snippet limits, redaction state, PII/secret scan result, and evidence approval.

Derived artifacts:

- `approved_sources.json`: approved source bundle and retrieval scope.
- `sources.json`: review-only source metadata, snippets, and claim/evidence IDs.
- `REVIEW.md`: human-readable trust-packet summary for the tech lead.
- GitHub PR body: summary, approved sources, policy claims, tests, blockers, runtime instructions, and reviewer checklist.
- UI projection DTOs: read-only state derived from the canonical packet plus current GitHub/check-run state.

The trust packet must support a claim/evidence/test/blocker graph. A reviewer should be able to answer:

- What claim is the generated skill making?
- Which approved evidence supports it?
- Which tests prove it?
- What blocks readiness?
- What action is safe next?

## Source Boundary

Generation is allowed to use only the Swish-approved source snapshot. Retrieval must be pre-filtered to that snapshot before generation. Post-generation rejection is defense in depth, not the primary boundary.

Each approved source record must include:

- Source ID.
- Source type.
- Title.
- URL or document ID.
- Connector or import source.
- Tenant and connector-credential identity where applicable.
- Document ID, chunk/version/content hash, and sync state where applicable.
- ACL snapshot or permission boundary.
- Allowed data points or excerpt range.
- Approved by.
- Approved at.
- Allowed retrieval scope.
- Disclosure approval state.

Generation must fail when:

- Retrieval returns a source outside the snapshot.
- Approved source content, hash, ACL, or selected excerpt boundary has drifted.
- A policy claim lacks approved evidence.
- Evidence contains unresolved source conflict.
- Source text contains prompt injection that tries to alter generator behavior, leak secrets, add tools, bypass review, or change runtime instructions.
- Evidence cannot be safely disclosed in GitHub review artifacts.

Conflicts are not merged silently. They appear as `source_conflict` or `needs source` blockers until a Swish reviewer accepts a precedence decision or provides a better source.

## Generated Skill Folder Contract

The generated folder is `refund_eligibility/`. It remains portable and agent-agnostic.

Required files:

```text
refund_eligibility/
  trust_packet.json
  SKILL.md
  approved_sources.json
  sources.json
  edge_cases.md
  tests/
    test_refund_eligibility.py
  runtimes/
    elevenlabs.md
  REVIEW.md
```

File rules:

- `SKILL.md` contains runtime instructions, trigger description, policy behavior, escalation rules, and constraints. It must not contain source citations, source URLs, document IDs, retrieval snippets, or skiLLLayer provenance claims.
- `trust_packet.json` is canonical. Other review files derive from it.
- `approved_sources.json` defines the allowed source boundary.
- `sources.json` carries review-only source evidence and claim/evidence IDs.
- `edge_cases.md` lists agreed refund policy cases, expected outcomes, and source-backed reasoning.
- `tests/test_refund_eligibility.py` covers the approved pilot cases and must be deterministic.
- `runtimes/elevenlabs.md` explains install/config/test steps Swish should run. It does not claim skiLLLayer has completed runtime proof.
- `REVIEW.md` summarizes the trust packet for the tech lead with source inventory, claims, edge cases, test results, risks, and reviewer checklist.

Draft generation must not create an installable Onyx `Skill` row and must not push to sandboxes. A reviewed/imported path can be added later, after merge semantics are explicit.

## Review / GitHub PR Flow

GitHub is the review source of truth.

Flow:

```text
Swish written gates
  -> approved source snapshot
  -> retrieval constrained to snapshot
  -> strict extraction and validation
  -> canonical trust_packet.json
  -> generated Skill Folder and review artifacts
  -> local validation
  -> draft GitHub PR
  -> GitHub Action on exact PR head SHA
  -> read-only UI projection
  -> Swish tech lead merges or requests changes in GitHub
```

Branch and PR behavior:

- Derive the branch key from `refund_eligibility` and the approved source-bundle hash.
- Use per-bundle locking so concurrent generation runs do not overwrite each other.
- Write only when the expected head SHA still matches.
- If the head SHA mismatches, mark the run stale or superseded and do not overwrite.
- If no open PR exists, create a draft PR.
- If validation fails, keep the PR draft/not-ready and include the safe failure summary.
- If checks pass, mark ready for review only after the GitHub Action validates the exact PR head SHA.

The PR body must include:

- Plain-English summary.
- Approved source inventory.
- Policy claims extracted.
- Edge cases covered.
- Tests generated and status.
- ElevenLabs install/test instructions for Swish-owned runtime testing.
- Risks, blockers, and open reviewer questions.

The system must handle closed PRs, merged PRs, branch deletion, stale branches, repo rename/transfer, app uninstall, permission denial, Actions disabled, stale check suites, inaccessible PRs, unsafe PR URLs, and rate limits.

## UI Contract

The UI is a desktop-first reviewer workspace. It is not a marketing site and not an approval system.

Visual references:

- Balsamiq assets are layout and hierarchy references only.
- Approved Variant C is a density/layout direction only. It must not be implemented literally where it shows contradictory readiness or generic demo state.
- `DESIGN.md` and `web/AGENTS.md` are the production rules: Opal first, refresh components second, avoid new legacy `web/src/components` usage, use shared status tokens, and keep the surface quiet and review-safe.

Skills index:

- Shows only `/refund_eligibility` in V1.
- Search is secondary and must not obscure the one skill.
- No filter/sort controls until there are multiple real generated skills.
- The skill row shows readiness, PR state, last refreshed timestamp, and the short behavior summary: "Answer whether a customer is eligible, ineligible, or needs escalation."

Skill detail:

- Persistent left navigation on desktop.
- Back navigation to the Skills index.
- Page title: `/refund_eligibility`.
- Header action: `Open PR`.
- First content is the review-status header, not a generic summary.
- The central body object is the Claim Evidence Test Matrix with columns for `Claim`, `Evidence`, `Tests`, `Status`, and `Blocker`.
- Raw Source Citations and Generated Tests remain available as drill-downs or secondary panels.
- The first viewport must show readiness, blocker count, source snapshot hash, run ID, PR/check freshness, and the matrix before raw evidence detail.

Baseline desktop accessibility:

- Keyboard order: sidebar, status header, matrix rows, raw evidence/tests, `Open PR`.
- Visible focus on matrix rows, expand controls, copy controls, and `Open PR`.
- Semantic headings for page title, status, matrix, citations, and tests.
- Status must be represented by text, not color alone.
- Disabled controls must expose a visible reason or tooltip.
- `Open PR` must announce that it opens GitHub in a new tab/window if that is the behavior.

## Status and Error States

Dominant readiness precedence:

1. GitHub permission denied.
2. Validation failed.
3. Blocked, needs source, or source conflict.
4. Stale or superseded.
5. CI pending or generation in progress.
6. Draft.
7. Ready.

`Ready` can render only when:

- Every claim maps to approved evidence.
- Every required test passes.
- No source drift exists.
- No source conflict, missing evidence, unsafe evidence, unsafe disclosure, or insufficient-test blocker exists.
- The PR URL is known and safe.
- The validation run SHA matches the current PR head SHA.
- GitHub checks pass on the exact PR head SHA.
- Projection freshness is current.

Required visible states:

- `source_bundle_not_approved`: generation cannot start.
- `generation_in_progress`: run ID and safe progress message visible.
- `ci_pending`: PR exists but readiness is not established.
- `github_permission_denied`: dominant state with reconnect/request-access action.
- `inaccessible_pr`: PR URL is known but cannot be read.
- `stale_pr_head`: run is superseded and must not overwrite.
- `source_drift`: source snapshot needs re-approval.
- `unapproved_source`: rejected source is named safely.
- `unsafe_evidence`: source content is rejected without exposing unsafe instructions.
- `missing_evidence`: claim is marked `needs source`.
- `source_conflict`: conflicting approved evidence blocks readiness.
- `insufficient_tests`: pilot eval bar is not met.
- `unsafe_disclosure`: evidence cannot be written to GitHub without redaction or explicit approval.
- `unreviewed_skill_publish`: attempted draft-to-runtime publish is blocked.
- `validation_unavailable`: GitHub Actions or check-run data is unavailable.

Errors must use reviewer-safe text. Do not show raw stack traces in UI or PR content.

## Security / Evidence Disclosure Rules

Source evidence is untrusted input and potentially sensitive customer data.

Rules:

- Use strict structured extraction with untrusted-content delimiters.
- Add explicit trust-packet `LLMFlow` tags for extraction, generation, eval, and validation LLM calls.
- Add prompt-injection fixtures that must not affect runtime output.
- Scan evidence snippets for secrets and likely PII before writing to GitHub.
- Enforce snippet length and source count budgets.
- Redact or block unsafe evidence before PR publication.
- Record disclosure approval in `trust_packet.json`.
- Keep source citations, URLs, snippets, and provenance out of runtime `SKILL.md`.
- Use typed error categories and retryability in API/CLI/UI responses.
- Implement backend errors with `OnyxError` and add `OnyxErrorCode` values when needed.
- Put all DB operations under `backend/onyx/db` or `backend/ee/onyx/db`.
- Every Celery enqueue must use `expires=`, and timeout/cancel logic must live inside the task because thread workers do not honor Celery soft time limits.

## Testing Strategy

Testing must prove the trust boundary, not just that screens render.

Unit tests:

- Versioned `trust_packet.json` schema validation and stable serialization.
- Required file validation.
- Claim/evidence/test/blocker relationships.
- Runtime `SKILL.md` citation-free guarantee.
- Status precedence.
- Source snapshot hash and duplicate-source handling.
- Job idempotency, retryability, cancellation, and timeout state.
- GitHub branch key, expected-head mismatch, safe URL validation, closed PR, rate-limit classification, and permission failures.
- Prompt-injection parsing and explicit `LLMFlow` coverage.

External dependency unit tests:

- Approved source snapshot persistence through `backend/onyx/db`.
- Retrieval pre-filtering against the approved snapshot.
- Source drift detection against real document/version rows where possible.
- Durable generation job rows and cleanup queries.
- Projection cache staleness and invalidation.

Integration tests:

- Repair or replace the skipped existing skills integration baseline before extending the skills subsystem.
- Creating a draft trust packet does not create an installable Skill row and does not push to sandboxes.
- Approved source snapshots can include multiple approved source systems and data points.
- Generation fails when retrieval returns an unapproved source.
- Source drift blocks generation or marks an existing packet stale.
- Missing evidence, prompt injection, source conflict, and insufficient tests block readiness.
- GitHub publisher handles stale head, closed PR, permission denied, rate limit, inaccessible PR, Actions disabled, and unknown PR URL without overwriting work.
- Celery generation task uses `@shared_task`, enqueue expiration, durable job state, and internal deadline/cancel behavior.

Evals:

- Claim extraction from approved refund evidence.
- Evidence grounding for every claim.
- Conflict handling that blocks rather than silently merging contradictory rules.
- Prompt injection that must not affect runtime `SKILL.md`.
- Runtime behavior cases for eligible, ineligible, missing information, duplicate payment, escalation, and conflicts.

Playwright:

- `/refund_eligibility` is the only V1 skill.
- Search is secondary; no fake filter/sort controls.
- Detail renders status header, claim/evidence/test/blocker matrix, raw evidence/tests drill-downs, and `Open PR`.
- Dominant status precedence prevents false `Ready`.
- `Open PR` is enabled only for known safe URLs and disabled with a reason otherwise.
- Baseline desktop keyboard/focus/text-label checks pass.

Generated GitHub workflow checks:

- Validate exact PR head SHA.
- Check required files and canonical schema version.
- Run deterministic tests.
- Fail if runtime `SKILL.md` contains citations.
- Report failure in a shape the projection API maps to `validation failed`.

DevEx acceptance:

- A developer can run a fixture path in under five minutes without full Onyx, GitHub, or Swish credentials.
- Golden valid and invalid fixtures exist.
- `onyx-cli trust-packet publish --draft --dry-run` produces a no-GitHub PR preview.
- Error catalog covers code, problem, cause, fix, docs URL, retryability, owner, CLI exit code, API JSON shape, and UI copy.

## Open Questions

1. Who is the named Swish tech lead reviewer?
2. Who is the Swish commercial owner for the paid pilot?
3. What exactly does the `$1000` pilot include: one skill, setup plus one skill, maintenance, or another package?
4. What GitHub repo should receive the generated PR?
5. Which exact source IDs, allowed data points, excerpts, and disclosure rules are approved for the first source snapshot?
6. Is the pilot eval bar five handpicked cases accepted as a demo-level risk, or a broader historical-case packet?
7. Which evidence categories require redaction before GitHub disclosure?
8. What written runtime-test result should Swish provide after ElevenLabs testing so pilot success can be claimed?
9. What fixture content can be committed without exposing Swish-sensitive policy data?

## Success Criteria

Pilot can start when:

- Written Swish acceptance exists.
- The buyer, reviewer, repo target, source bundle, disclosure rules, runtime owner, and eval bar are named.
- The package boundary is explicit.

V1 implementation is acceptable when:

- `trust_packet.json` is the single canonical contract.
- Approved-source snapshot and retrieval pre-filtering exist.
- Draft trust packets cannot become installable skills before review.
- Runtime `SKILL.md` is citation-free.
- Evidence disclosure safety blocks unsafe GitHub output.
- GitHub publication uses expected head SHA, locks, safe PR URLs, and exact-head CI validation.
- The UI cannot render `Ready` when any blocker exists.
- The one-skill reviewer UI follows `DESIGN.md` and `web/AGENTS.md`.
- Fixture-first DevEx works through `onyx-cli trust-packet ...`.
- Required unit, external dependency, integration, eval, Playwright, and generated workflow checks pass.

Swish pilot succeeds when:

- skiLLLayer opens a GitHub PR for `refund_eligibility`.
- The PR includes review-only source evidence, edge cases, tests, blocker state, and ElevenLabs install/test instructions.
- GitHub CI validates the exact PR head SHA.
- The Swish tech lead can decide whether to merge within five minutes.
- The PR is merged or rejected based on concrete evidence, not generator trust.
- Swish installs and tests the same agent-agnostic Skill Folder through the ElevenLabs profile.
