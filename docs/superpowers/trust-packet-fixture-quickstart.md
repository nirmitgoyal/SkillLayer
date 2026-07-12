# Trust Packet Fixture Quickstart

## Purpose

This guide validates the Phase 2 trust-packet developer contract without full Onyx services, GitHub credentials, generation jobs, APIs, Celery workers, DB writes, or LLM calls.

Phase 9 live GitHub publishing has been executed for this fixture:

- Source bundle: Refund Policy page fetched through the Notion integration
- Skills repo: `https://github.com/parthgupta812/Skills`
- Target role: temporary vendor/operator pilot target, not the final customer-owned repository model
- Bootstrap validation PR: `https://github.com/parthgupta812/Skills/pull/1` merged
- Draft pilot PR: `https://github.com/parthgupta812/Skills/pull/2`
- Validation run: `https://github.com/parthgupta812/Skills/actions/runs/26220139146`
- Source bundle hash: `sha256:6154ba14aaf4daed2c40e0d8a1f040efe83cb107fda495d23c6defb1df6131fe`

Remaining Swish-written evidence blockers for pilot success: written source-bundle approval, written eval-bar approval, named reviewer assignment, written payment/package boundary, and written runtime-owner confirmation. These do not block the Phase 9 GitHub-write path, but they must be resolved before claiming the Swish pilot itself succeeded.

Run commands from the repo root:

```bash
ONYX_ROOT="$(git rev-parse --show-toplevel)" || exit 1
export ONYX_ROOT
export TRUST_PACKET_FIXTURE="$ONYX_ROOT/backend/tests/fixtures/trust_packet/refund_eligibility_valid"
```

## Quickstart

Run the backend validator tests:

```bash
cd "$ONYX_ROOT"
source .venv/bin/activate
pytest -xv backend/tests/unit/onyx/skills/trust_packet
```

Expected result:

```text
passed
```

Run the offline CLI validator:

```bash
cd "$ONYX_ROOT/cli"
go build -o /tmp/onyx-cli-trust-packet .
/tmp/onyx-cli-trust-packet trust-packet validate "$TRUST_PACKET_FIXTURE"
```

Expected result:

```text
Trust packet valid: <fixture path under $ONYX_ROOT>
```

## Required Folder Shape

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

`SKILL.md` is the runtime instruction file. It must not contain URLs, source IDs, retrieval snippets, `sources.json`, or `approved_sources.json` references.

`runtimes/elevenlabs.md` tells Swish how to install and test the same agent-agnostic Skill Folder in ElevenLabs. It must not fork or add runtime-specific decision rules.

## Canonical Schema

The canonical schema version is `trust_packet.v1`.

`trust_packet.json` must contain:

- `schema_version`
- `skill_slug`
- `generated_at`
- `source_bundle_hash`
- `review_status`
- `approved_sources`
- `evidence`
- `claims`
- `tests`
- `blockers`
- `runtime_profiles`

`skill_slug` must use lowercase letters, numbers, underscores, or hyphens. The checked-in fixture uses `refund_eligibility`.

Every claim must reference approved evidence or a blocker. Every evidence record must reference an approved source. At least five pilot tests must exist before a packet can be considered ready.

## Error Catalog

`backend/onyx/skills/trust_packet/errors.py` is the canonical source for trust-packet error specs.

Each error spec defines the reviewer-facing contract:

- `code`: stable error identifier.
- `problem`: what failed.
- `cause`: why validation failed.
- `fix`: direct recovery step.
- `docs_url`: link to the relevant documentation.
- `retryable`: whether rerunning without edits can succeed.
- `owner`: the team or role responsible for recovery.
- `cli_exit_code`: process exit code for CLI callers.
- `api_json_shape`: API error response shape.
- `ui_copy`: concise text for reviewer UI surfaces.

| Code | Meaning | Recovery |
| --- | --- | --- |
| `TP_MISSING_REQUIRED_FILE` | Required review file is missing. | Restore the file and rerun validation. |
| `TP_SCHEMA_INVALID` | `trust_packet.json` does not match `trust_packet.v1`. | Fix the field or relationship named by the validator. |
| `TP_UNSUPPORTED_SCHEMA_VERSION` | Reserved for future migration-aware validation paths when a schema version is known but no longer accepted directly. | In Phase 2, non-v1 packets fail as `TP_SCHEMA_INVALID`; later migrations should print the supported upgrade path. |
| `TP_UNKNOWN_EVIDENCE` | A claim or test references evidence that does not exist. | Add the evidence or remove the reference. |
| `TP_UNAPPROVED_SOURCE` | Evidence references a source outside the approved bundle. | Remove the evidence or block the claim. |
| `TP_RUNTIME_SKILL_HAS_CITATION` | Runtime `SKILL.md` contains review-only provenance. | Move provenance to review artifacts. |
| `TP_TOO_FEW_TESTS` | Fewer than five pilot tests exist. | Add the approved pilot cases. |
| `TP_IMPOSSIBLE_READY_STATE` | Packet claims Ready with blockers present. | Recompute readiness and keep it blocked. |
| `TP_REVIEWED_IMPORT_BLOCKED` | Reviewed/import evidence is missing, stale, unsafe, or unverifiable. | Refresh trusted source, generation, projection, GitHub review, and runtime-owner evidence before retrying import. |

## Dry-Run PR Preview

Phase 2 does not publish GitHub PRs. To preview what a later PR body must summarize, inspect:

- `$TRUST_PACKET_FIXTURE/REVIEW.md`
- `$TRUST_PACKET_FIXTURE/sources.json`
- `$TRUST_PACKET_FIXTURE/edge_cases.md`
- `$TRUST_PACKET_FIXTURE/runtimes/elevenlabs.md`

The later GitHub publisher must derive PR body sections from `trust_packet.json` and these review artifacts, not from ad hoc strings.

## Versioning, Migration, Deprecation, And Overrides

`trust_packet.v1` is the only accepted schema in Phase 2.

Migration rule:

1. Reject any non-v1 packet with `TP_SCHEMA_INVALID`.
2. Add a dedicated migration function in a later phase before accepting a new version.
3. Keep old fixtures for each accepted version.
4. Add tests that prove old packets either migrate cleanly or fail with a reviewer-safe error.

Deprecation rule:

1. A schema version cannot be removed until all generated customer packets using that version are migrated.
2. Deprecation must be documented in this file and in the validator tests.
3. The CLI must print a direct recovery path for deprecated versions.

Override rule:

1. Overrides may change review metadata only.
2. Overrides may not bypass required files, approved-source evidence, five-test minimum, citation-free `SKILL.md`, or readiness precedence.
3. Override records must identify owner, reason, timestamp, and affected field.

## Recovery Paths

Missing file:

```bash
git checkout -- backend/tests/fixtures/trust_packet/refund_eligibility_valid/REVIEW.md
```

Schema invalid:

```bash
cd "$ONYX_ROOT"
source .venv/bin/activate
pytest -xv backend/tests/unit/onyx/skills/trust_packet/test_schema.py
```

Runtime citation leak:

Move source IDs, URLs, retrieval snippets, and provenance text from `SKILL.md` into `sources.json`, `approved_sources.json`, `REVIEW.md`, or a GitHub PR body section.

Skills integration baseline:

```bash
cd "$ONYX_ROOT"
source .venv/bin/activate
python -m dotenv -f .vscode/.env run -- pytest -xv backend/tests/integration/tests/skills
```

## Approved source snapshot boundary

Phase 3 adds an immutable approved-source snapshot before generation. A trust-packet generation path must load or create an approved snapshot, retrieve only from the snapshot's document IDs, verify returned chunks against the snapshot, and run disclosure safety before evidence can be written to review artifacts.

Snapshot entries persist:

- tenant ID
- connector ID and credential ID when the source came through an Onyx connector
- document ID
- chunk ID when the evidence is chunk scoped
- chunk version
- content hash
- ACL snapshot
- allowed data points
- approved excerpt hash
- approver
- approval timestamp

Fail-closed error codes:

| Code | Meaning |
| --- | --- |
| `TP_SOURCE_MISSING_IDENTITY` | Source evidence is missing required identity fields. |
| `TP_SOURCE_DRIFT` | Approved content, version, ACL, or excerpt hash changed after approval. |
| `TP_SOURCE_REVOKED` | Approved source access was revoked. |
| `TP_SOURCE_CONFLICT` | Approved snippets conflict without a reviewer precedence decision. |
| `TP_MISSING_APPROVED_EVIDENCE` | A claim has neither approved evidence nor a blocker. |
| `TP_RETRIEVAL_OUTSIDE_SNAPSHOT` | Retrieval returned a document outside the approved snapshot. |
| `TP_UNSAFE_DISCLOSURE` | Evidence contains secrets, sensitive data, unsafe instructions, or oversized snippets. |
| `TP_REVIEWED_IMPORT_BLOCKED` | Reviewed/import evidence is missing, stale, unsafe, or unverifiable. |

Phase 3 verification:

Note: The DB verification command requires a populated `.vscode/.env` and reachable Onyx Postgres; without that local env, only the unit and static verification commands can be run locally.

```bash
cd "$ONYX_ROOT"
source .venv/bin/activate
pytest -q backend/tests/unit/onyx/skills/trust_packet/test_source_snapshot.py
pytest -q backend/tests/unit/onyx/skills/trust_packet/test_disclosure.py
pytest -q backend/tests/unit/onyx/skills/trust_packet/test_retrieval.py
pytest -q backend/tests/unit/onyx/document_index/test_source_snapshot_filters.py
python -m dotenv -f .vscode/.env run -- pytest -q backend/tests/external_dependency_unit/db/test_trust_packet_source_snapshot.py
```

Expected result: every command exits with status `0`.

## Phase 3 Slack Source-Bundle Intake

Canonical approved Slack source input shapes are limited to two forms:

1. `permalink` only, where the permalink resolves to a channel message in the approved Slack workspace.
2. `identity` only, where the approved source is already expressed as a structured Slack identity.

For the `C123MARKETING` channel, the approved shapes look like this:

```json
{
  "skill_slug": "send_discount_offer",
  "approved_channel_id": "C123MARKETING",
  "approved_channel_name": "marketing",
  "approved_by": "reviewer@example.com",
  "approved_at": "2026-05-23T10:00:00+00:00",
  "allowed_data_points": ["discount details", "customer segment"],
  "include_author_metadata": true,
  "sources": [
    {
      "permalink": "https://acme.slack.com/archives/C123MARKETING/p1716400000000100"
    }
  ]
}
```

## Phase 5 send_discount_offer Status Links

Phase 5 projection links for generated `send_discount_offer` drafts must include source and run identity:

```text
/app/skills/send_discount_offer?source_bundle_hash=sha256:<64-hex>&run_id=<generation-run-uuid>
```

The slug-only `/app/skills/send_discount_offer` route remains a latest read-only overview. It is not an authoring, approval, publish, import, install, activation, sandbox, or WhatsApp runtime control surface.

Runtime copy must stay explicit: the draft PR and projection are review evidence only; WhatsApp import/use is blocked until reviewed/import verification passes.

```json
{
  "skill_slug": "send_discount_offer",
  "approved_channel_id": "C123MARKETING",
  "approved_channel_name": "marketing",
  "approved_by": "reviewer@example.com",
  "approved_at": "2026-05-23T10:00:00+00:00",
  "allowed_data_points": ["discount details", "customer segment"],
  "include_author_metadata": true,
  "sources": [
    {
      "identity": {
        "workspace_domain": "acme",
        "channel_id": "C123MARKETING",
        "message_ts": "1716400000.000100"
      }
    }
  ]
}
```

Rejected source shapes are any inputs that try to smuggle in full channel history or other unapproved Slack history, mixed permalink-and-identity entries, empty permalinks, unsupported permalink hosts, or channel-name-only identities.

`source_bundle_hash` is content-addressed. Any change to the approved source bundle, its approved-source metadata, or the approved source list must produce a new hash; the checked-in hash is a frozen contract, not a mutable label.

Focused Phase 3 checks:

```bash
cd "$ONYX_ROOT"
source .venv/bin/activate
pytest -q backend/tests/unit/onyx/skills/trust_packet/test_slack_source_intake.py::test_package_re_exports_slack_source_intake_surface
rg -n "Phase 3 Slack Source-Bundle Intake|C123MARKETING|full channel history|source_bundle_hash" docs/superpowers/trust-packet-fixture-quickstart.md
```

## Phase 4 Draft Generation Job Checks

Phase 4 adds durable draft generation state and artifact writing. It does not publish GitHub PRs, create installable Onyx `Skill` rows, push to sandboxes, or prove ElevenLabs runtime behavior.

Note: The external dependency DB verification command requires a populated `.vscode/.env` and reachable Onyx Postgres. Without that local environment, the focused unit/static Phase 4 checks can pass locally but the DB check is not runnable.

Run the focused checks:

```bash
cd "$ONYX_ROOT"
source .venv/bin/activate
pytest -q backend/tests/unit/onyx/skills/trust_packet/test_jobs.py
pytest -q backend/tests/unit/onyx/skills/trust_packet/test_artifacts.py
pytest -q backend/tests/unit/onyx/skills/trust_packet/test_generation.py
pytest -q backend/tests/unit/onyx/skills/trust_packet/test_draft_lifecycle.py
pytest -q backend/tests/unit/onyx/background/celery/tasks/test_trust_packet_generation.py
python -m dotenv -f .vscode/.env run -- pytest -q backend/tests/external_dependency_unit/db/test_trust_packet_generation.py
```

Expected result: all focused Phase 4 tests pass. A passing Phase 4 run means draft artifacts can be generated and validated locally, while GitHub publishing and reviewer UI remain later phases.

## Phase 5 GitHub Publish Contract

Phase 5 publishes a validated draft trust packet to a GitHub PR. It does not merge, approve, reject, install an Onyx Skill row, push to a sandbox, or prove ElevenLabs runtime behavior.

Branch keys are deterministic:

```text
skilllayer/<skill_slug>/<source_bundle_hash_without_sha256_prefix>
```

For the Swish fixture:

```text
skilllayer/refund_eligibility/6154ba14aaf4daed2c40e0d8a1f040efe83cb107fda495d23c6defb1df6131fe
```

Safe PR URLs must be HTTPS GitHub pull request URLs for the approved target repository:

```text
https://github.com/<approved_owner>/<approved_repo>/pull/<number>
```

The publisher refuses to write when:

- the per-bundle publish lock is already held
- the existing PR URL is unsafe or points outside the approved repo
- the expected head SHA does not match the current PR head
- the matching PR is closed or merged
- the target branch was deleted
- the target repo was renamed or transferred
- the GitHub app was uninstalled or permission was denied
- GitHub Actions are disabled
- GitHub rate limits block the update
- the latest validation check is stale for the current PR head

The generated PR body includes:

- summary
- generation run ID
- deterministic branch key
- source bundle hash
- approved sources
- policy claims
- edge cases
- generated tests
- blockers
- ElevenLabs install/test profile text
- runtime boundary statement
- risks
- reviewer checklist

The generated workflow path is:

```text
.github/workflows/skilllayer-trust-packet-validate.yml
```

The workflow checks out `github.event.pull_request.head.sha`, verifies the local checkout matches that exact SHA, checks required trust-packet files, checks `trust_packet.v1`, blocks review citations in runtime `SKILL.md`, and runs generated deterministic tests.

Local validation and local logs are review context only. A reviewer UI cannot project `Ready` until GitHub validation passes on the current PR head.

## Phase 6 Projection API

The projection API is read-only. It never approves, rejects, merges, edits, pushes, enqueues, or installs a skill. It reads the latest trust-packet projection cache row, validates the artifact folder, applies backend readiness precedence, and returns reviewer-safe state for the later UI.

Routes:

- `GET /api/trust-packet/skills`
- `GET /api/trust-packet/skills/{skill_slug}`

Both routes require an authenticated user with basic access. Unauthenticated requests are rejected. A missing skill returns `404` with the standard `NOT_FOUND` error shape, and an invalid artifact root returns `400` with the standard `INVALID_INPUT` error shape.

The V1 pilot skill slug is `refund_eligibility`.

Readiness precedence is enforced in the backend:

1. `permission_denied`
2. `validation_failed`
3. `needs_source`
4. `source_conflict`
5. `blocked`
6. `stale`
7. `ci_pending`
8. `generation_in_progress`
9. `draft`
10. `ready`

`ready` is returned only when all of these are true:

- the trust-packet folder validates
- every claim has approved evidence, and there are no unresolved blockers
- the PR URL is a safe `https://github.com/<owner>/<repo>/pull/<number>` URL for the approved target repository
- the GitHub exact-head check passed
- the validated head SHA equals the current PR head SHA
- draft generation has succeeded
- the projection cache is fresh
- GitHub projection is available

Cache behavior:

- Projection cache freshness is visible through `freshness.last_refreshed_at`, `freshness.stale_after`, `freshness.status`, and `freshness.etag`.
- If the cache is stale, the dominant state is `stale` unless a higher-precedence state such as `permission_denied` or `validation_failed` applies.
- If GitHub is unavailable, the response stays reviewer-safe and reports `freshness.status = "github_unavailable"`.

The API response may include runtime profile names such as `elevenlabs`, but the runtime profile remains packaging/install/test documentation only. The generated `SKILL.md` stays agent-agnostic and citation-free.

## Phase 7 Reviewer UI

The reviewer UI consumes the read-only Phase 6 projection through:

- `GET /api/trust-packet/skills`
- `GET /api/trust-packet/skills/{skill_slug}`

The V1 route is `/app/skills`, and the only V1 skill detail route is `/app/skills/refund_eligibility`.

The UI is read-only. It does not approve, reject, merge, edit, push, enqueue, install a skill, or write GitHub state. `Open PR` only opens a backend-validated safe GitHub PR URL in a new tab. The Open PR button is disabled with visible reviewer-safe reason text when the URL is missing, unsafe, unknown, permission denied, or inaccessible.

The detail page's first viewport must show the dominant backend readiness state, blocker count, source snapshot hash, PR head/check freshness, and claim/evidence/test/blocker matrix before raw citation or raw test detail.

The UI may display runtime profile names such as `elevenlabs`, but runtime profiles remain install/test documentation around the same agent-agnostic Skill Folder.

## Phase 6 Reviewed/Import Runtime Lock

Phase 6 records runtime import eligibility only after the backend verifies current server-side evidence for the exact `send_discount_offer` source bundle and generation run.

The request identifies the candidate only:

```json
{
  "source_bundle_hash": "sha256:<64-hex>",
  "run_id": "<generation-run-uuid>",
  "imported_at": "2026-05-24T12:00:00+00:00"
}
```

The request must not include reviewer decision, merge state, check state, PR head, validated head, runtime owner, or runtime test fields. Those facts are derived from trusted source snapshot, generation, projection, artifact validation, and GitHub evidence.

Expected blocked response when server-side evidence is missing or stale:

```json
{
  "error_code": "INVALID_INPUT",
  "detail": "TP_REVIEWED_IMPORT_BLOCKED: The trust packet is not eligible for reviewed import."
}
```

Expected eligible response after verification:

```json
{
  "skill_slug": "send_discount_offer",
  "source_bundle_hash": "sha256:<64-hex>",
  "installable_skill_slug": "send-discount-offer"
}
```

The gate does not create installable `Skill` rows, install runtime files, activate WhatsApp, push to sandbox, or execute the skill. It records eligibility only.

Success metric timestamps are documented success metrics derived from trusted lifecycle state; they are not fields in the eligible response payload shown above unless the API explicitly adds them.

- `source_accepted_at`: approved source snapshot creation time.
- `generation_queued_at`: generation run creation time.
- `draft_pr_opened_at`: first safe GitHub publish projection time.
- `reviewer_decision_observed_at`: verified GitHub review or merge observation time.
- `reviewed_import_gate_passed_at`: reviewed/import gate creation time.
- `first_blocker_observed_at`: first terminal blocker state observed in generation, publish, projection, or reviewed/import verification.

## Phase 8 End-to-End Pilot Dry Run

Phase 8 verifies the Swish pilot path without requiring GitHub credentials, Swish credentials, full Onyx services, Celery workers, DB writes, LLM calls, installable Skill rows, or sandbox pushes.

Run:

```bash
ONYX_ROOT="$(git rev-parse --show-toplevel)" || exit 1
export ONYX_ROOT
export TRUST_PACKET_FIXTURE="$ONYX_ROOT/backend/tests/fixtures/trust_packet/refund_eligibility_valid"

cd "$ONYX_ROOT/cli"
go build -o /tmp/onyx-cli-trust-packet .
/tmp/onyx-cli-trust-packet trust-packet demo "$TRUST_PACKET_FIXTURE"
/tmp/onyx-cli-trust-packet trust-packet validate "$TRUST_PACKET_FIXTURE"
/tmp/onyx-cli-trust-packet trust-packet publish "$TRUST_PACKET_FIXTURE" --draft --dry-run
```

Expected:

```text
Trust packet demo dry run complete
Trust packet valid: <fixture path under $ONYX_ROOT>
No GitHub writes were performed.
```

The dry-run publish preview is review context only. It does not open, update, approve, reject, merge, or close a GitHub PR.

Reviewer success metric: the Swish reviewer can inspect the validated PR and decide merge or request changes in under five minutes. If this takes longer, record the blocker instead of treating repo or PR creation alone as success.

## Phase 8 Pilot Outcome Record

After Swish reviews the GitHub PR, record the outcome through the trust-packet API. This records evidence; it does not approve or merge on Swish's behalf.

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

The reviewed/import gate may be recorded only after merged GitHub state, matching exact-head validation, clear blocker state, and Swish-owned ElevenLabs runtime result are present. The gate records eligibility for a later installable import; Phase 8 does not create an installable Onyx `Skill` row and does not push sandboxes.
