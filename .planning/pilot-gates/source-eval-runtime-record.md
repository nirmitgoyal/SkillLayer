# Source, Eval, And Runtime Ownership Record

Status: READY for Phase 9 GitHub-write path; Swish-written pilot-success evidence remains blocked
Updated: 2026-05-21
Requirements: `GATE-01`, `GATE-03`

## Phase 9 Gate Snapshot

User-confirmed on 2026-05-21:

```yaml
phase_09_gate:
  target_repo: parthgupta812/Skills
  target_repo_confirmed: true
  target_repo_role: temporary_vendor_operator_pilot_target
  reviewer_workflow: not_in_scope
  reviewer_assignment_required: false
  approved_source_bundle_confirmed: false
  eval_bar_confirmed: false
  runtime_owner_confirmed: false
  operator_source_bundle_confirmed_for_github_write: true
  operator_eval_bar_confirmed_for_github_write: true
  operator_runtime_owner_confirmed_for_github_write: true
  review_ask: create_validated_refund_eligibility_trust_packet_pr
  decision_sla: not_applicable
  swish_written_evidence:
    approved_source_bundle: blocked_pending_written_swish_evidence
    eval_bar: blocked_pending_written_swish_evidence
    named_reviewer: blocked_pending_written_swish_evidence
    payment_package_boundary: blocked_pending_written_swish_evidence
    runtime_owner: blocked_pending_written_swish_evidence
```

The operator source bundle, eval bar, and runtime-owner confirmations are sufficient for the Phase 9 GitHub-write path. They are not written Swish evidence, so the corresponding Swish pilot-success gates remain blocked.

## Phase 9 Live GitHub Outcome

Recorded on 2026-05-21:

```yaml
phase_09_live_github:
  target_repo: https://github.com/parthgupta812/Skills
  target_repo_role: temporary_vendor_operator_pilot_target
  target_repo_private: true
  bootstrap_pr: https://github.com/parthgupta812/Skills/pull/1
  bootstrap_status: merged
  pilot_pr: https://github.com/parthgupta812/Skills/pull/2
  pilot_pr_status: draft
  pilot_branch: skilllayer/refund_eligibility/6154ba14aaf4daed2c40e0d8a1f040efe83cb107fda495d23c6defb1df6131fe
  pr_head_sha: bef07b3d5986eced1bda113907e0d57ad1f6fd85
  validation_run: https://github.com/parthgupta812/Skills/actions/runs/26220139146
  validation_status: passed
  artifact_manifest_sha256: e159a3f5d5e697e44f6c8c828392ef821b4bce2db3bbeb35147719569b7e2edd
```

## Approved Source Bundle

The Phase 9 source bundle is confirmed through the Notion integration.

Approved source bundle now present in `backend/tests/fixtures/trust_packet/refund_eligibility_valid`:

| Source ID | Title | Source type | Source identity | Allowed scope |
| --- | --- | --- | --- | --- |
| `src_notion_refund_policy` | Refund Policy | `notion` | `https://www.notion.so/361d930d21e080be8e85c8d9559a35d0` | Refund policy rules from the Notion Refund Policy page only |

The same fixture records six evidence snippets and seven passing pilot cases covering refund window, eligible reasons, exclusions, request information, review timing, and approved-refund processing. Source bundle hash: `sha256:6154ba14aaf4daed2c40e0d8a1f040efe83cb107fda495d23c6defb1df6131fe`.

Before Phase 2 implementation planning can start, the approved source bundle must record:

| Field | Required state |
| --- | --- |
| Customer | Swish |
| Skill | `refund_eligibility` |
| Source systems | The exact approved Notion pages/databases, policy documents, support documents, selected Slack excerpts, or support conversation excerpts. |
| Source identity | Stable source IDs, document IDs or URLs, connector or import source, tenant/connector identity where available, and selected data-point or excerpt boundaries. |
| Approval metadata | Approver name, approval date, allowed retrieval scope, and evidence disclosure boundary. |
| Exclusion rule | Sources outside the approved bundle cannot influence extraction, review evidence, tests, or generated runtime instructions. |

## Eval Bar

The user confirmed on 2026-05-21 that the current pilot packet is accepted as the Phase 9 eval bar.

The test-plan artifact states that five handpicked cases are thin for refund safety unless Swish explicitly accepts that as a pilot-level risk. The preferred acceptance bar is a broader historical-case packet covering:

1. Eligible refund.
2. Ineligible refund.
3. Missing information requiring clarification.
4. Duplicate payment.
5. Escalation.
6. False positive risk.
7. False negative risk.
8. Source conflict.

For Phase 9, the accepted pilot bar is the current five-case packet. Broader historical cases remain a future hardening concern, not a blocker for creating the private Skills repo and validated pilot PR.

## ElevenLabs Runtime Ownership

The user confirmed on 2026-05-21 that Swish owns ElevenLabs install and runtime testing for V1.

Phase 1 must record that Swish owns ElevenLabs install and runtime testing for V1. skiLLLayer may later generate an ElevenLabs install/test profile document, but must not claim skiLLLayer-owned ElevenLabs runtime proof and must not fork generated Skill Folder semantics for ElevenLabs.

## Blocked Exit Conditions

Phase 9 GitHub-write preflight is complete by operator confirmation. This does not exit the Swish-written evidence gate. Live GitHub writes may still stop on operational preflights such as GitHub access, local validation, or rendered workflow security.

Current GitHub-write blockers: none.

Remaining Swish-written evidence blockers for pilot success:

1. Written Swish approval of the source bundle.
2. Written Swish approval of the eval bar.
3. Named Swish reviewer assignment.
4. Written payment/package boundary.
5. Written runtime-owner confirmation.

Operator-confirmed for Phase 9 GitHub-write execution only:

1. Target repo is confirmed as private `parthgupta812/Skills`.
2. Source bundle uses the current Refund Policy Notion fixture.
3. Eval bar uses the current pilot packet.
4. Runtime-owner assumption is Swish-owned ElevenLabs install/runtime testing.

## Phase 9 Reviewer Success Metric

The Phase 9 handoff succeeds only if the Swish reviewer can inspect the validated GitHub PR and decide merge or request changes in under five minutes. If the decision takes longer, record the blocker in the handoff outcome instead of treating repo or PR creation alone as success.
