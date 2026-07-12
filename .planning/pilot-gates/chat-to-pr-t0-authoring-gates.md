# Chat-To-PR T0 Authoring Gate Record

Status: T0 RECORDED; IMPLEMENTATION BLOCKED ON ENG GATES
Updated: 2026-05-22
Scope: `send_discount_offer` chat-to-PR authoring only
Source plan: `/Users/nirmit/.gstack/projects/parthgupta812-skiLLLayer_onyx/nirmit-main-design-20260522-134624.md`

## Build-Readiness Rule

The `/autoplan` approval is premise approval, not implementation readiness. Backend APIs, DB changes, Celery changes, tool registration, Slack intake, artifact generation, GitHub publishing, projection changes, runtime import, and WhatsApp-agent use remain blocked until the engineering gates in the approved plan are implemented and tested.

T0 exists to freeze the product and safety answers that code must enforce. If a chat request omits a required T0 field, the authoring path must return a blocked or missing-info state before creating a source snapshot, generation run, branch, PR, installable skill, or runtime artifact.

## T0 Gate Answers

| Gate | Recorded answer | Implementation consequence |
| --- | --- | --- |
| `T0-01` Exact home-chat prompt | Canonical prompt elements:<br>Source: "Create a `send_discount_offer` skill from these approved Slack `#marketing` source messages: `<permalink-or-approved-bundle-id>`."<br>Structure: "Use the `refund_eligibility` folder structure."<br>Runtime: "Target the WhatsApp runtime profile."<br>Behavior: "The skill should decide which customers from a provided customer list should receive a WhatsApp discount offer; checkout applies the discount separately."<br>PR: "Open a GitHub draft PR for review."<br>Runtime lock: "Do not install or activate the skill." | The assistant may ask only for missing source links, role fields, customer/test examples, or runtime details. It must not treat a broad request like "scan `#marketing`" as approved input. |
| `T0-02` Approved Slack source | V2 accepts only explicit Slack message permalinks/message IDs from `#marketing` or an approved source bundle ID. Full-channel history, free-form source descriptions, search terms, and unbounded time ranges are not approved source bundles. | Source intake must block before generation unless each source has stable identity, channel, timestamp, content hash, approver, allowed scope, and disclosure status. |
| `T0-03` Authoring permission | Only an admin, curator, or dedicated skill-authoring permission may create or publish draft skill PRs from chat. Tool attachment, `allowed_tool_ids`, and `forced_tool_id` are routing controls, not authorization. | Server-side permission must be enforced inside the authoring service/tool before source snapshot creation, draft skill creation/artifact writing, generation enqueue, GitHub publish, or projection mutation. Unauthorized users get no side effects. |
| `T0-04` Review repository and branch policy | Generated Skill Folder review PRs target the private generated-artifact repository `parthgupta812/Skills`; implementation code PRs target `parthgupta812/skiLLLayer_onyx`. Generated branches use the existing `skilllayer/<skill_slug>/<source_bundle_hash>` shape. | The GitHub publisher must validate the target repo before every write. An existing open PR for the same branch key may be updated only with exact-head safety; closed, merged, stale, inaccessible, unsafe, or wrong-repo PRs block. |
| `T0-05` Runtime owner and lock | The WhatsApp runtime profile is review evidence only until the reviewed/import gate passes. A runtime owner must be recorded for each publishable authoring request. No default owner is implied by the GitHub reviewer. | Chat, PR, and `/app/skills` states must make the runtime lock dominant. No runtime import, install, activation, sandbox push, or WhatsApp-agent use may run before server-verified review/import evidence. |
| `T0-06` Review roles | Source approver, business approver, technical reviewer, and runtime owner are distinct roles. A GitHub reviewer does not automatically approve source use, campaign policy, or runtime readiness. | Authoring payloads and review artifacts must capture these roles or block with missing-info state before publish. |
| `T0-07` Duplicate PR behavior | Requirement references: `CTP-SRC-04`, `CTP-FLOW-04`, and `CTP-FLOW-05`. The default behavior is to update an existing open draft PR only when the deterministic branch key matches and exact-head checks pass. A materially different source bundle uses a different branch key. Reapproval metadata alone must not silently overwrite a PR without a documented stable content-hash versus approval-version hash policy. | Acceptance criterion: duplicate-PR handling is incomplete until the chosen hash policy is implemented and tested for same-content reapproval, materially changed source bundles, stale heads, closed/merged PRs, and unsafe or wrong-repo PRs. |
| `T0-08` Disclosure boundary | Approved Slack excerpts may appear in GitHub review artifacts only when disclosure status permits it. Customer examples in tests must be synthetic or redacted unless explicitly approved. Secrets, PII, revoked content, unsafe prompt-injection content, oversized snippets, and review-only citations in runtime `SKILL.md` block or redact output before GitHub writes. | Disclosure checks must run before PR publication and before any user-visible projection that includes source text. Runtime `SKILL.md` remains citation-free and agent-agnostic. |

## Paper-Trial Contract

Before coding can be marked build-ready, one dev and one tech lead must be able to review these written answers without reading the `/autoplan` artifact:

1. Dev prompt: use `T0-01` as the canonical first prompt.
2. Approved source: provide Slack permalinks/message IDs from `#marketing` or an approved bundle ID satisfying `T0-02`.
3. Tech-lead PR requirements: PR body must show decision rules, exclusions, required customer fields, source messages or redacted source summaries, deterministic tests, runtime lock, remaining blockers, and next reviewer action.
4. Decision rules: the skill decides whether each customer should receive, not receive, or be escalated before receiving a WhatsApp discount offer.
5. Edge cases: ambiguous campaign timing, already-discounted customers, missing account state, expired offers, duplicate sends, campaign exclusions, source conflicts, and missing consent or contactability.
6. Test cases: deterministic examples must cover receive, do-not-receive, escalation/missing-info, duplicate-send prevention, expired-offer handling, and source-conflict blocking.
7. Rejection reasons: missing approved source, wrong Slack channel, unsafe or revoked source, unclear rule, missing required customer fields, insufficient tests, folder structure drift, runtime `SKILL.md` citations, stale PR head, wrong target repo, missing role metadata, missing runtime owner, or unsafe disclosure.

## Success Metrics

The broad chat-to-skill path must not expand until the first `send_discount_offer` run proves:

1. Role/dependency definition: an authorized dev is an authenticated admin, curator, or dedicated skill-authoring user operating with an already-approved source bundle; healthy dependencies are the frontend/API, authoring permission service, source bundle lookup, PostgreSQL, Redis, and enqueue path. That dev can move from approved source bundle to queued generation in under 5 minutes.
2. Role/dependency definition: the GitHub publisher service identity opens or updates the draft PR after queued generation; healthy dependencies are the generation worker, artifact writer/validator, GitHub token/API, target repository `parthgupta812/Skills`, branch/exact-head lookup, and projection persistence. The system can open a reviewable draft PR in `parthgupta812/Skills` in under 15 minutes when those dependencies are healthy.
3. The tech lead can decide merge or request changes in under 15 minutes from the PR and `/app/skills` projection.
4. The reviewed/import gate keeps WhatsApp runtime use blocked until server-verified review, source, head, check, blocker, and runtime-owner evidence exists.
5. At least one update cycle is handled without unsafe overwrite or duplicate-PR ambiguity.

## Exit Rule

Prose alone does not satisfy the T0 gate. The T0 gate is satisfied only when this record remains current and passing test evidence is attached or linked for all of the following:

1. Unit test evidence names each gate enforcement point:
   - `test_t0_required_fields_block_source_snapshot_creation`
   - `test_t0_authoring_permission_blocks_draft_skill_artifact_write`
   - `test_t0_required_fields_block_generation_enqueue`
   - `test_t0_publish_gate_blocks_wrong_repo_disclosure_and_hash_ambiguity`
   - `test_t0_projection_mutation_requires_safe_publish_state`
   - `test_t0_runtime_lock_requires_reviewed_import_evidence`
2. Integration test evidence demonstrates fail-closed/no-side-effect behavior for missing or invalid T0 fields, with no source snapshot, draft skill artifact, generation run, branch, PR, installable skill, runtime artifact, GitHub write, or projection mutation.
3. Contract test evidence covers the reviewed/import runtime lock path through the frontend API boundary, including forged request bodies and stale projection data failing to bypass import, install, activation, sandbox push, or WhatsApp-agent use.

If the approved plan changes any T0 answer, update this record before touching code.
