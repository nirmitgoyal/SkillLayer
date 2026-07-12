from __future__ import annotations

import pytest
from pydantic import ValidationError

from onyx.skills.trust_packet.schema import ReviewBlocker
from onyx.skills.trust_packet.schema import SourceType
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshot
from onyx.skills.trust_packet.source_snapshot import ApprovedSourceSnapshotEntry
from onyx.skills.trust_packet.source_snapshot import compare_snapshot_entry
from onyx.skills.trust_packet.source_snapshot import source_boundary_issues_for_claims
from onyx.skills.trust_packet.source_snapshot import SourceDriftReason


def _entry(source_id: str = "src_notion_refund_policy") -> ApprovedSourceSnapshotEntry:
    return ApprovedSourceSnapshotEntry(
        source_id=source_id,
        source_type=SourceType.NOTION,
        tenant_id="tenant_swish",
        connector_id=11,
        credential_id=22,
        document_id="notion://refund-policy",
        chunk_id=3,
        chunk_version="2026-05-18T00:00:00Z",
        content_hash="sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        acl_snapshot=("group:swish-support", "user:lead@swish.example"),
        allowed_data_points=("refund window", "duplicate payment"),
        approved_excerpt="Refunds are available within 24 hours for undelivered orders.",
        approved_excerpt_hash="sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
        approved_by="lead@swish.example",
        approved_at="2026-05-18T00:00:00Z",
    )


def _slack_entry(
    *,
    source_id: str = "src_slack_c123_1716400000000100",
    approved_by: str = "marketing-approver@example.com",
    approved_at: str = "2026-05-22T00:00:00Z",
    acl_snapshot: tuple[str, ...] = ("channel:C123MARKETING",),
    content_hash: str = "sha256:1111111111111111111111111111111111111111111111111111111111111111",
    approved_excerpt_hash: str = "sha256:2222222222222222222222222222222222222222222222222222222222222222",
    allowed_data_points: tuple[str, ...] = ("campaign segment", "campaign timing"),
    disclosure_status: str = "allow",
) -> ApprovedSourceSnapshotEntry:
    return ApprovedSourceSnapshotEntry(
        source_id=source_id,
        source_type=SourceType.SLACK,
        tenant_id="tenant_skilllayer",
        connector_id=10,
        credential_id=20,
        document_id="slack://T123/C123MARKETING/1716400000.000100",
        chunk_id=None,
        chunk_version="1716400000.000100",
        content_hash=content_hash,
        acl_snapshot=acl_snapshot,
        allowed_data_points=allowed_data_points,
        approved_excerpt="Campaign targets loyalty members in India during May.",
        approved_excerpt_hash=approved_excerpt_hash,
        approved_by=approved_by,
        approved_at=approved_at,
        source_metadata={
            "source_kind": "slack_message",
            "workspace_id": "T123",
            "workspace_domain": "acme",
            "channel_id": "C123MARKETING",
            "channel_name": "marketing",
            "message_ts": "1716400000.000100",
            "thread_ts": None,
            "permalink": "https://acme.slack.com/archives/C123MARKETING/p1716400000000100",
            "author_user_id": "U123",
            "author_display_name": "Marketing Ops",
            "disclosure_status": disclosure_status,
        },
    )


def _snapshot() -> ApprovedSourceSnapshot:
    return ApprovedSourceSnapshot(
        skill_slug="refund_eligibility",
        approved_by="lead@swish.example",
        approved_at="2026-05-18T00:00:00Z",
        entries=(_entry(),),
    )


def test_snapshot_hash_is_stable_and_uses_source_identity() -> None:
    snapshot = _snapshot()

    assert snapshot.snapshot_hash == snapshot.compute_snapshot_hash()
    assert snapshot.snapshot_hash is not None
    assert snapshot.snapshot_hash.startswith("sha256:")
    assert snapshot.document_ids == ("notion://refund-policy",)
    assert snapshot.source_ids == ("src_notion_refund_policy",)


def test_source_entry_allows_typed_source_metadata() -> None:
    entry = _slack_entry()

    assert entry.source_metadata["channel_id"] == "C123MARKETING"
    assert entry.source_metadata["message_ts"] == "1716400000.000100"


def test_snapshot_hash_ignores_approval_and_acl_metadata() -> None:
    baseline = ApprovedSourceSnapshot(
        skill_slug="send_discount_offer",
        approved_by="source-approver@example.com",
        approved_at="2026-05-22T00:00:00Z",
        entries=(_slack_entry(),),
    )
    reapproved = ApprovedSourceSnapshot(
        skill_slug="send_discount_offer",
        approved_by="new-approver@example.com",
        approved_at="2026-05-23T00:00:00Z",
        entries=(
            _slack_entry(
                approved_by="new-approver@example.com",
                approved_at="2026-05-23T00:00:00Z",
                acl_snapshot=("channel:C123MARKETING", "user:new-reviewer@example.com"),
            ),
        ),
    )

    assert reapproved.snapshot_hash == baseline.snapshot_hash


def test_snapshot_hash_changes_for_material_slack_source_changes() -> None:
    baseline = ApprovedSourceSnapshot(
        skill_slug="send_discount_offer",
        approved_by="source-approver@example.com",
        approved_at="2026-05-22T00:00:00Z",
        entries=(_slack_entry(),),
    )
    changed_excerpt = ApprovedSourceSnapshot(
        skill_slug="send_discount_offer",
        approved_by="source-approver@example.com",
        approved_at="2026-05-22T00:00:00Z",
        entries=(
            _slack_entry(
                approved_excerpt_hash="sha256:3333333333333333333333333333333333333333333333333333333333333333",
            ),
        ),
    )
    changed_scope = ApprovedSourceSnapshot(
        skill_slug="send_discount_offer",
        approved_by="source-approver@example.com",
        approved_at="2026-05-22T00:00:00Z",
        entries=(
            _slack_entry(
                allowed_data_points=("campaign segment", "discount amount"),
            ),
        ),
    )
    changed_disclosure = ApprovedSourceSnapshot(
        skill_slug="send_discount_offer",
        approved_by="source-approver@example.com",
        approved_at="2026-05-22T00:00:00Z",
        entries=(_slack_entry(disclosure_status="redact"),),
    )

    assert changed_excerpt.snapshot_hash != baseline.snapshot_hash
    assert changed_scope.snapshot_hash != baseline.snapshot_hash
    assert changed_disclosure.snapshot_hash != baseline.snapshot_hash


def test_snapshot_hash_ignores_acl_access_metadata() -> None:
    snapshot = _snapshot()
    changed = ApprovedSourceSnapshot(
        skill_slug="refund_eligibility",
        approved_by="lead@swish.example",
        approved_at="2026-05-18T00:00:00Z",
        entries=(
            _entry().model_copy(update={"acl_snapshot": ("group:swish-support",)}),
        ),
    )

    assert changed.snapshot_hash == snapshot.snapshot_hash


def test_duplicate_source_id_fails_closed() -> None:
    with pytest.raises(ValidationError, match="duplicate source ids"):
        ApprovedSourceSnapshot(
            skill_slug="refund_eligibility",
            approved_by="lead@swish.example",
            approved_at="2026-05-18T00:00:00Z",
            entries=(_entry(), _entry()),
        )


def test_missing_source_identity_fails_closed() -> None:
    with pytest.raises(ValidationError, match="connector_id and credential_id"):
        _entry().model_copy(update={"connector_id": None})


def test_compare_snapshot_entry_detects_content_version_acl_and_excerpt_drift() -> None:
    approved = _entry()
    current = approved.model_copy(
        update={
            "chunk_version": "2026-05-18T01:00:00Z",
            "content_hash": "sha256:cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc",
            "acl_snapshot": ("group:swish-refund-reviewers",),
            "approved_excerpt_hash": "sha256:dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd",
        }
    )

    reasons = {drift.reason for drift in compare_snapshot_entry(approved, current)}

    assert reasons == {
        SourceDriftReason.CONTENT_CHANGED,
        SourceDriftReason.VERSION_CHANGED,
        SourceDriftReason.ACL_CHANGED,
        SourceDriftReason.EXCERPT_CHANGED,
    }


def test_compare_snapshot_entry_detects_document_and_chunk_identity_drift() -> None:
    approved = _entry()
    current = approved.model_copy(
        update={
            "document_id": "notion://replacement-refund-policy",
            "chunk_id": 4,
        }
    )

    drifts = compare_snapshot_entry(approved, current)

    assert len(drifts) == 1
    assert drifts[0].reason == SourceDriftReason.IDENTITY_CHANGED
    assert drifts[0].reviewer_message == "Approved source identity changed."


def test_compare_snapshot_entry_detects_connector_credential_identity_drift() -> None:
    approved = _entry()
    current = approved.model_copy(
        update={
            "connector_id": 33,
            "credential_id": 44,
        }
    )

    drifts = compare_snapshot_entry(approved, current)

    assert len(drifts) == 1
    assert drifts[0].reason == SourceDriftReason.IDENTITY_CHANGED
    assert drifts[0].reviewer_message == "Approved source identity changed."


def test_claim_without_evidence_or_blocker_is_reported() -> None:
    issues = source_boundary_issues_for_claims(
        claim_ids=("claim_refund_window",),
        evidence_claim_ids=(),
        blockers=(),
    )

    assert [issue.code for issue in issues] == ["TP_MISSING_APPROVED_EVIDENCE"]


def test_claim_with_source_conflict_blocker_is_allowed_as_blocked() -> None:
    blocker = ReviewBlocker(
        id="blocker_conflict",
        code="source_conflict",
        message="Policy doc and support thread conflict.",
        owner="reviewer",
        retryable=False,
        claim_ids=["claim_refund_window"],
    )

    issues = source_boundary_issues_for_claims(
        claim_ids=("claim_refund_window",),
        evidence_claim_ids=(),
        blockers=(blocker,),
    )

    assert issues == ()
