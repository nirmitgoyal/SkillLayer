# Chat-driven Notion source approval for Trust-Packet authoring

Status: draft / unblocked, not implemented
Origin: 2026-06-12 session on branch `claude/cranky-jang-55b889`
Owner: TBD

## Problem

User asked "create refund eligibility skills from my Notion refund policy" in
regular Onyx chat. Expected: a draft PR in `/app/skills` reviewer surface.
Actual: chat answered with inline markdown / `python` tool output, no PR.

Two root causes are now fixed in DB:

1. `TrustPacketAuthoringTool` row was missing from the `tool` table even though
   alembic head was past `e4b27f7f1d9c`. Seeded manually + attached to persona 0
   (default `Assistant`).
2. Tool description was too Slack-centric to win against `internal_search` /
   `python`. Updated DB description to be explicitly pushy about
   "create / author / generate / make / build" intents.

The third blocker is structural and is what this PRD covers:

3. `trust_packet_source_snapshot` is empty. The authoring service's direct path
   (`_author_request_in_session`) requires an approved `source_bundle_hash`, and
   the existing approval paths all assume Slack-channel evidence. No code path
   exists today to approve a Notion-source bundle, so the tool — even when
   correctly selected — returns "source rejected / evidence missing" and no PR
   is opened.

Trust-Packet rule (from `backend/CLAUDE.md`):
"Source snapshots, runtime profile, decisive evidence, and selected candidate
metadata must come from server-approved indexed evidence. Never treat
client-supplied candidate metadata as approval evidence."

So the design must keep the _reference_ client-supplied (chat passes a Notion
URL or document_id) but the _evidence_ server-resolved against the
already-indexed Notion connector corpus. That corpus is already
connector-approved by an admin, so a server-resolved hit qualifies as
"server-approved indexed evidence".

## In scope

- New chat-driven authoring path that:
  - Accepts a list of references to _internal indexed documents_ (Notion to
    start; Confluence/Gdrive can reuse the same path later).
  - Server-resolves each reference against the indexed corpus.
  - Persists an approved `trust_packet_source_snapshot` row (+ entries) with
    the current user as approver.
  - Delegates to the existing direct authoring path so the rest of the
    pipeline (generation run → PR → projection cache → `/app/skills` row)
    runs unchanged.

## Out of scope

- Confluence / Gdrive / web-search authoring sources (same shape, follow-ups).
- Approval UI in `/app/skills` (reviewer surface only — already in
  CLAUDE.md as a non-negotiable).
- Letting the chat LLM pass arbitrary URLs not surfaced by retrieval — design
  restricts refs to document IDs the server can resolve in the indexed corpus.

## Implementation plan (file-by-file)

### 1. Schema — `backend/onyx/skills/trust_packet/authoring_schema.py`

`TrustPacketAuthoringIntentRequest` (line ~338) gains a new field:

```python
internal_doc_references: list[str] | None = Field(default=None, min_length=1)
```

Extend `_validate_source_input`:

```python
source_inputs = (
    self.source_bundle_hash is not None,
    self.slack_source_bundle is not None,
    self.slack_channel_discovery is not None,
    self.slack_candidate_selection is not None,
    self.internal_doc_references is not None,   # NEW
)
if sum(source_inputs) != 1:
    raise PydanticCustomError(...)
```

A new `TrustPacketAuthoringSourceMode` enum value
`INTERNAL_INDEXED_DOCUMENT_BUNDLE` is also added.

### 2. DB layer — `backend/onyx/db/trust_packet_source_snapshot.py`

Existing module exposes `get_approved_source_snapshot_by_hash`. Add:

```python
def create_approved_source_snapshot(
    db_session: Session,
    *,
    skill_slug: str,
    source_bundle_hash: str,
    approved_by: str,
    entries: list[TrustPacketSourceSnapshotEntryInput],
) -> TrustPacketSourceSnapshot:
    """Insert snapshot + its entries idempotently.

    If a snapshot with (skill_slug, source_bundle_hash) already exists, returns
    it untouched. Otherwise inserts both rows in one transaction.
    """
```

`TrustPacketSourceSnapshotEntryInput` is a small dataclass / TypedDict carrying
`document_id`, `chunk_ids: list[int]`, `source_type: str`, `link: str | None`,
`content_hash: str`.

### 3. Service — `backend/onyx/skills/trust_packet/authoring_service.py`

In `TrustPacketAuthoringService.author_intent`, add a branch after the
`slack_candidate_selection` branch and before the final
`_author_request_in_session` fallthrough:

```python
if intent.internal_doc_references is not None:
    return self._author_from_internal_docs_in_session(
        db_session=db_session, user=user, intent=intent
    )
```

New private method:

```python
def _author_from_internal_docs_in_session(
    self, *, db_session, user, intent
) -> TrustPacketAuthoringResult:
    enforce_trust_packet_authoring_permission(user)

    # 1. Resolve docs server-side. Reject unknowns.
    docs = get_documents_by_ids(
        db_session, document_ids=intent.internal_doc_references
    )
    if len(docs) != len(intent.internal_doc_references):
        return _build_result(
            state=TrustPacketAuthoringState.SOURCE_REJECTED,
            human_message="One or more referenced documents were not found in the indexed corpus.",
            next_action="Ask the user to re-run internal_search and pass document IDs returned by retrieval.",
        )

    # 2. Compute deterministic hash.
    bundle_hash = sha256(
        b"|".join(
            sorted(
                f"{d.id}::{d.semantic_identifier}::{d.doc_updated_at.isoformat()}".encode()
                for d in docs
            )
        )
    ).hexdigest()

    # 3. Idempotent persist.
    existing = get_approved_source_snapshot_by_hash(
        db_session, skill_slug=intent.skill_slug, source_bundle_hash=bundle_hash
    )
    if existing is None:
        create_approved_source_snapshot(
            db_session,
            skill_slug=intent.skill_slug,
            source_bundle_hash=bundle_hash,
            approved_by=user.email,
            entries=[_entry_from_document(d) for d in docs],
        )

    # 4. Build the downstream request with sensible defaults and delegate.
    request = TrustPacketAuthoringRequest(
        skill_name=intent.skill_name,
        skill_slug=intent.skill_slug,
        source_bundle_hash=bundle_hash,
        source_mode=TrustPacketAuthoringSourceMode.INTERNAL_INDEXED_DOCUMENT_BUNDLE,
        structure_reference_slug=intent.structure_reference_slug or "default_skill",
        runtime_profile=intent.runtime_profile or "default_runtime",
        role_metadata=_default_role_metadata(),
        required_customer_fields=_generic_default_required_fields(),
        deterministic_tests=_generic_default_deterministic_tests(),
        publish_intent=TrustPacketPublishIntent.AUTO_PR,
    )
    return self._author_request_in_session(
        db_session=db_session, user=user, request=request
    )
```

### 4. Celery generation worker — load-bearing unknown

`backend/onyx/background/celery/tasks/trust_packet_generation/tasks.py` reads
`source_bundle_hash` and resolves source content. Today that resolution assumes
Slack channel evidence. The Notion path needs an analogous reader that:

- Looks up `trust_packet_source_snapshot_entry` rows for the hash.
- For each entry, reads the indexed `document` row + Vespa chunks.
- Hands a `DraftEvidenceInput`-shaped payload to
  `write_draft_skill_artifacts` (already generic over source type).

Audit `write_draft_skill_artifacts`, `DraftEvidenceInput`, and the celery
payload assembly to confirm whether a non-Slack source survives the round-trip
or needs a new evidence variant. **This is the load-bearing risk for the PRD —
estimate accordingly.**

### 5. Tool description (DB)

Already aggressive; extend with:

> When the user names internal documents (Notion pages, etc.), pass their
> document IDs as `internal_doc_references`. Use document IDs returned by the
> most recent `internal_search` call in the same turn — never invent URLs.

Apply as a DB UPDATE so existing personas pick it up at next chat turn.

### 6. Tests

`backend/tests/unit/onyx/skills/test_authoring_service.py`:

- Branch picked when `internal_doc_references` present.
- Resolution miss → `SOURCE_REJECTED` result, no snapshot row.
- Resolution hit → snapshot row inserted, request delegated.
- Idempotency: same refs called twice → one snapshot row, one delegation.
- Hash determinism: order-independent in input, stable across runs.
- Permission denial: user without authoring permission → `enforce_*` raises.

`backend/tests/integration/tests/trust_packet/test_internal_doc_authoring.py`:

- Full happy path: index a fake Notion doc, run intent, assert
  `trust_packet_generation_run` row created with the expected hash.

### 7. Migration

None unless `TrustPacketSourceSnapshotEntry` needs a `source_type` enum value
for Notion. Likely already a free-form string — confirm in
`backend/onyx/db/models.py`.

## Open questions

1. Is `source_type` on `trust_packet_source_snapshot_entry` a free-form string
   or an enum? If enum, add value.
2. Should the chat tool also pass `skill_name` / `skill_slug`, or should the
   service infer them from the first referenced doc's title? Recommendation:
   require `skill_slug` (already in the schema) but allow service to default
   `skill_name` from the doc title.
3. Audit step 4 first — if the generation worker can't load Notion entries,
   nothing else in the chain produces a PR even with all the wiring above.

## Acceptance criteria

- Chat prompt "create refund eligibility skills from my Notion refund policy"
  with at least one Notion doc in the indexed corpus produces:
  - A new `trust_packet_source_snapshot` row with `approved_by=<user email>`.
  - A new `trust_packet_generation_run` row in `PENDING` then `SUCCEEDED` state.
  - A PR opened by the existing github_publisher path.
  - A row visible in `/app/skills` reviewer surface for the skill.
- Re-running the same prompt: idempotent. No duplicate snapshot, no duplicate
  PR.
- User without authoring permission: 403-shaped `OnyxError` surfaced to chat.

## Session log (what was done today vs what remains)

Done in this session:

- Pinned Python to 3.11 (`.python-version`).
- Restored `.vscode/.env` in worktree.
- `_DESCRIPTION_MAX_LEN` 120 → 300 in `agent_instructions.py` (Onyx Craft
  sandbox).
- Skill-routing block added to
  `backend/onyx/server/features/build/AGENTS.template.md` (Onyx Craft sandbox
  surface — does NOT affect regular chat).
- Seeded `TrustPacketAuthoringTool` row + attached to persona 0 in local DB.
- Bumped tool DB description to be aggressive about skill-creation intents.
- Verified at runtime: chat persona now constructs the tool (`tool_constructor`
  log line lists `trust_packet_authoring`), but the LLM still picked
  `internal_search` + `python` because no internal_doc resolution path exists.

Remaining: items 1–7 above.
