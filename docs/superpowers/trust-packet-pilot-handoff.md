# Trust Packet Pilot Handoff

## Phase 9 Live GitHub Result

The first live GitHub path was executed on 2026-05-21 using the Refund Policy page fetched through the Notion integration as the operator-confirmed source bundle for the GitHub-write path.

- Skills repo: `https://github.com/parthgupta812/Skills`
- Repo visibility: private
- Target role: temporary vendor/operator pilot target, not the final customer-owned repository model
- Bootstrap validation PR: `https://github.com/parthgupta812/Skills/pull/1` merged
- Pilot trust-packet PR: `https://github.com/parthgupta812/Skills/pull/2` draft
- Pilot branch: `skilllayer/refund_eligibility/6154ba14aaf4daed2c40e0d8a1f040efe83cb107fda495d23c6defb1df6131fe`
- PR head SHA: `bef07b3d5986eced1bda113907e0d57ad1f6fd85`
- Validation run: `https://github.com/parthgupta812/Skills/actions/runs/26220139146`
- Validation status: passed
- Source bundle hash: `sha256:6154ba14aaf4daed2c40e0d8a1f040efe83cb107fda495d23c6defb1df6131fe`
- Artifact manifest SHA256: `e159a3f5d5e697e44f6c8c828392ef821b4bce2db3bbeb35147719569b7e2edd`
- Reviewer assignment: not in Phase 9 scope
- Decision SLA: not applicable

Remaining Swish-written evidence blockers for pilot success: written source-bundle approval, written eval-bar approval, named reviewer assignment, written payment/package boundary, and written runtime-owner confirmation. These do not block the Phase 9 GitHub-write path, but they must be resolved before claiming the Swish pilot itself succeeded.

## Operator Dry Run

Use the quickstart setup variables, or set them before running the pilot commands:

```bash
ONYX_ROOT="$(git rev-parse --show-toplevel)" || exit 1
export ONYX_ROOT
export TRUST_PACKET_FIXTURE="$ONYX_ROOT/backend/tests/fixtures/trust_packet/refund_eligibility_valid"

cd "$ONYX_ROOT/cli"
go build -o /tmp/onyx-cli-trust-packet .
/tmp/onyx-cli-trust-packet trust-packet demo "$TRUST_PACKET_FIXTURE"
/tmp/onyx-cli-trust-packet trust-packet publish "$TRUST_PACKET_FIXTURE" --draft --dry-run
```

Expected result: validation passes, dry-run publish prints a PR preview, and no GitHub writes occur.

## Swish Review Checklist

- Confirm `/refund_eligibility` is the only V1 skill under review.
- Confirm the GitHub PR URL points to the approved temporary pilot Skills repo.
- Confirm the exact-head check passed for the current PR head SHA.
- Confirm every claim has approved evidence or an explicit blocker.
- Confirm `SKILL.md` has no source URLs, source IDs, retrieval snippets, or review provenance.
- Confirm `runtimes/elevenlabs.md` is an install/test profile for Swish-owned runtime testing only.
- Merge or reject in GitHub. The skiLLLayer UI remains read-only.

Success metric: the Swish reviewer can inspect the validated PR and decide merge or request changes in under five minutes. If that does not happen, record the blocker in the outcome record.

## Outcome Record

Record the final outcome after GitHub review. Required fields are skill slug, source bundle hash, PR URL, PR head SHA, validated head SHA, check status, reviewer email, reviewer decision, merge state, blocker state, runtime profile, runtime test owner, runtime test status, and runtime test notes.

Request body:

```json
{
  "skill_slug": "refund_eligibility",
  "source_bundle_hash": "sha256:6154ba14aaf4daed2c40e0d8a1f040efe83cb107fda495d23c6defb1df6131fe",
  "pr_url": "https://github.com/parthgupta812/Skills/pull/2",
  "pr_head_sha": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "validated_head_sha": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "check_status": "passed",
  "reviewer_email": "techlead@swish.example",
  "reviewer_decision": "merged",
  "github_merge_state": "merged",
  "blocker_state": "none",
  "runtime_profile": "elevenlabs",
  "runtime_test_status": "passed",
  "runtime_test_owner": "swish",
  "runtime_test_notes": "Swish ran the approved pilot cases in ElevenLabs.",
  "recorded_at": "2026-05-20T12:00:00+00:00"
}
```

The reviewed/import gate can be recorded only when:

- reviewer decision is `merged`
- GitHub merge state is `merged`
- blocker state is `none`
- check status is `passed`
- PR head SHA equals validated head SHA
- runtime test owner is `swish`
- runtime test status is `passed`

Gate request body:

```json
{
  "pilot_outcome_id": "11111111-1111-4111-8111-111111111111",
  "imported_at": "2026-05-20T12:30:00+00:00"
}
```

Use the id from pilot outcome response as `pilot_outcome_id`. `imported_at` is optional. The gate records eligibility for later installable import; it does not create an installable Onyx `Skill` row.

## Runtime Boundary

ElevenLabs is a runtime profile. Phase 8 does not generate ElevenLabs-specific skill behavior, does not claim skiLLLayer-owned ElevenLabs runtime proof, and does not install the Skill Folder into ElevenLabs. Swish owns the runtime test and reports the result back into the pilot outcome record.
