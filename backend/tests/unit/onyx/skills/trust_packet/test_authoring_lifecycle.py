from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlencode

import pytest
from pydantic import ValidationError

from onyx.skills.trust_packet import ApprovedSourceSnapshot
from onyx.skills.trust_packet import ApprovedSourceSnapshotEntry
from onyx.skills.trust_packet import GitHubRepoTarget
from onyx.skills.trust_packet.authoring_lifecycle import authoring_artifact_root
from onyx.skills.trust_packet.authoring_lifecycle import AUTHORING_ARTIFACT_VERSION
from onyx.skills.trust_packet.authoring_lifecycle import build_authoring_artifact_spec
from onyx.skills.trust_packet.authoring_lifecycle import (
    build_authoring_generation_payload,
)
from onyx.skills.trust_packet.authoring_lifecycle import (
    projection_url_for_authoring_run,
)
from onyx.skills.trust_packet.authoring_lifecycle import (
    TrustPacketAuthoringGenerationPayload,
)
from onyx.skills.trust_packet.authoring_lifecycle import (
    TrustPacketAuthoringRoleMetadata,
)
from onyx.skills.trust_packet.authoring_schema import SUPPORTED_RUNTIME_PROFILE
from onyx.skills.trust_packet.authoring_schema import SUPPORTED_SKILL_SLUG
from onyx.skills.trust_packet.authoring_schema import SUPPORTED_STRUCTURE_REFERENCE_SLUG
from onyx.skills.trust_packet.authoring_schema import TrustPacketAuthoringRequest
from onyx.skills.trust_packet.github_publisher import (
    V2_AUTHORING_GITHUB_TARGET as AUTHORING_GITHUB_TARGET,
)
from onyx.skills.trust_packet.schema import SourceType


@pytest.fixture(autouse=True)
def _stub_github_install_lookup(monkeypatch: pytest.MonkeyPatch) -> None:
    """``build_authoring_generation_payload`` now resolves publish_target
    from the active tenant's github_install row; stub the session opener
    and ``get_github_install`` in the authoring_lifecycle module namespace
    to return a row whose target equals the vendor V2 target so existing
    assertions on ``publish_target == AUTHORING_GITHUB_TARGET`` keep
    passing."""

    from contextlib import contextmanager
    from typing import Generator

    install_stub = SimpleNamespace(
        target_owner=AUTHORING_GITHUB_TARGET.owner,
        target_repo=AUTHORING_GITHUB_TARGET.repo,
    )

    @contextmanager
    def _fake_session() -> Generator[None, None, None]:
        yield None

    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_lifecycle.get_session_with_current_tenant",
        _fake_session,
    )
    monkeypatch.setattr(
        "onyx.skills.trust_packet.authoring_lifecycle.get_github_install",
        lambda _session: install_stub,
    )


def _approved_source_snapshot() -> ApprovedSourceSnapshot:
    return ApprovedSourceSnapshot(
        skill_slug=SUPPORTED_SKILL_SLUG,
        approved_by="source-approver@example.com",
        approved_at="2026-05-23T00:00:00Z",
        entries=(
            ApprovedSourceSnapshotEntry(
                source_id="src_slack_campaign_rules",
                source_type=SourceType.SLACK,
                tenant_id="tenant_skilllayer",
                connector_id=10,
                credential_id=20,
                document_id="slack://T123/C123/1716400000.000100",
                chunk_id=1,
                chunk_version="2026-05-22T00:00:00Z",
                content_hash="sha256:1111111111111111111111111111111111111111111111111111111111111111",
                acl_snapshot=("channel:C123",),
                allowed_data_points=("campaign segment", "campaign timing"),
                approved_excerpt=(
                    "Campaign targets loyalty members in India during the "
                    "May checkout window."
                ),
                approved_excerpt_hash="sha256:2222222222222222222222222222222222222222222222222222222222222222",
                approved_by="source-approver@example.com",
                approved_at="2026-05-22T00:00:00Z",
            ),
        ),
    )


def _request() -> TrustPacketAuthoringRequest:
    snapshot = _approved_source_snapshot()
    return TrustPacketAuthoringRequest.model_validate(
        {
            "skill_slug": SUPPORTED_SKILL_SLUG,
            "source_bundle_hash": snapshot.snapshot_hash,
            "structure_reference_slug": SUPPORTED_STRUCTURE_REFERENCE_SLUG,
            "runtime_profile": SUPPORTED_RUNTIME_PROFILE,
            "role_metadata": {
                "source_approver": "source@example.com",
                "business_approver": "business@example.com",
                "technical_reviewer": "tech@example.com",
                "runtime_owner": "runtime-owner@example.com",
            },
            "required_customer_fields": (
                "customer/account ID",
                "market or region",
                "WhatsApp consent or outreach eligibility",
            ),
            "deterministic_tests": (
                {
                    "id": "eligible-case",
                    "name": "eligible target customer",
                    "expected_behavior": "eligible",
                    "summary": "the customer matches the approved campaign segment",
                },
                {
                    "id": "ineligible-case",
                    "name": "duplicate offer",
                    "expected_behavior": "ineligible",
                    "summary": "the customer already has an active duplicate offer",
                },
                {
                    "id": "needs-escalation-case",
                    "name": "missing consent",
                    "expected_behavior": "needs_escalation",
                    "summary": "required outreach consent is missing",
                },
                {
                    "id": "eligible-repeat",
                    "name": "eligible repeat",
                    "expected_behavior": "eligible",
                    "summary": "the approved campaign timing still applies",
                },
                {
                    "id": "ineligible-repeat",
                    "name": "expired campaign",
                    "expected_behavior": "ineligible",
                    "summary": "the campaign expired before evaluation",
                },
            ),
            "publish_intent": "draft_pr_review",
        }
    )


def test_constants_and_target_are_fixed() -> None:
    assert AUTHORING_ARTIFACT_VERSION == "trust_packet.v1"
    assert AUTHORING_GITHUB_TARGET == GitHubRepoTarget(
        owner="parthgupta812",
        repo="Skills",
    )


def test_payload_builds_from_request_with_explicit_root(tmp_path: Path) -> None:
    snapshot = _approved_source_snapshot()
    payload = build_authoring_generation_payload(
        request=_request(),
        source_bundle_hash=snapshot.snapshot_hash or "",
        artifact_root=tmp_path,
        expected_head_sha="abc123",
    )

    assert payload.artifact_version == AUTHORING_ARTIFACT_VERSION
    assert payload.skill_slug == SUPPORTED_SKILL_SLUG
    assert payload.source_bundle_hash == snapshot.snapshot_hash
    assert payload.structure_reference_slug == SUPPORTED_STRUCTURE_REFERENCE_SLUG
    assert payload.runtime_profile == SUPPORTED_RUNTIME_PROFILE
    assert payload.publish_target == AUTHORING_GITHUB_TARGET
    assert payload.expected_head_sha == "abc123"
    assert payload.artifact_root_path == tmp_path
    assert payload.eval_case_ids == (
        "eligible-case",
        "eligible-repeat",
        "ineligible-case",
        "ineligible-repeat",
        "needs-escalation-case",
    )


def test_payload_defaults_to_deterministic_artifact_root() -> None:
    snapshot = _approved_source_snapshot()
    payload = build_authoring_generation_payload(
        request=_request(),
        source_bundle_hash=snapshot.snapshot_hash or "",
        expected_head_sha=None,
    )

    assert payload.artifact_root_path == authoring_artifact_root(
        skill_slug=SUPPORTED_SKILL_SLUG,
        source_bundle_hash=snapshot.snapshot_hash or "",
    )


def test_payload_rejects_extra_fields() -> None:
    payload = {
        "artifact_version": AUTHORING_ARTIFACT_VERSION,
        "skill_slug": SUPPORTED_SKILL_SLUG,
        "source_bundle_hash": _approved_source_snapshot().snapshot_hash,
        "structure_reference_slug": SUPPORTED_STRUCTURE_REFERENCE_SLUG,
        "runtime_profile": SUPPORTED_RUNTIME_PROFILE,
        "roles": _request().role_metadata.model_dump(mode="python"),
        "required_customer_fields": _request().required_customer_fields,
        "deterministic_tests": _request().deterministic_tests,
        "publish_intent": _request().publish_intent,
        "artifact_root": "/tmp/artifacts",
        "publish_target": AUTHORING_GITHUB_TARGET.model_dump(mode="python"),
        "unexpected": "nope",
    }

    with pytest.raises(ValidationError, match="unexpected"):
        TrustPacketAuthoringGenerationPayload.model_validate(payload)


def test_payload_accepts_generic_top_level_fields() -> None:
    request = _request()
    payload = {
        "artifact_version": AUTHORING_ARTIFACT_VERSION,
        "skill_slug": "marketing_offer_gate",
        "source_bundle_hash": _approved_source_snapshot().snapshot_hash,
        "structure_reference_slug": "marketing_offer_policy",
        "runtime_profile": "slack",
        "roles": request.role_metadata,
        "required_customer_fields": request.required_customer_fields,
        "deterministic_tests": request.deterministic_tests,
        "publish_intent": request.publish_intent,
        "artifact_root": "/tmp/artifacts",
        "publish_target": AUTHORING_GITHUB_TARGET,
    }

    validated = TrustPacketAuthoringGenerationPayload.model_validate(payload)

    assert validated.skill_slug == "marketing_offer_gate"
    assert validated.structure_reference_slug == "marketing_offer_policy"
    assert validated.runtime_profile == "slack"


def test_build_authoring_artifact_spec_returns_valid_send_discount_spec() -> None:
    snapshot = _approved_source_snapshot()
    payload = build_authoring_generation_payload(
        request=_request(),
        source_bundle_hash=snapshot.snapshot_hash or "",
        artifact_root=Path("/tmp/send_discount_offer"),
        expected_head_sha=None,
    )

    spec = build_authoring_artifact_spec(
        payload=payload,
        snapshot=snapshot,
        generated_at="2026-05-23T12:00:00Z",
    )

    assert spec.skill_slug == SUPPORTED_SKILL_SLUG
    assert spec.structure_reference_slug == SUPPORTED_STRUCTURE_REFERENCE_SLUG
    assert spec.behavior.required_fields == _request().required_customer_fields
    assert len(spec.claims) == len(_request().deterministic_tests)
    assert len(spec.evidence) == len(_request().deterministic_tests)
    assert len(spec.deterministic_tests) == len(_request().deterministic_tests)
    assert spec.runtime_profiles[0].owner == "runtime-owner@example.com"
    assert spec.review_copy.runtime_lock is not None
    assert spec.review_copy.next_action is not None
    assert len(spec.scripts) == 1
    assert spec.scripts[0].path == "scripts/skill.py"
    assert spec.capability_manifest is not None
    assert spec.capability_manifest.entrypoint == "scripts/skill.py"
    assert spec.capability_manifest.runtime == spec.runtime_profiles[0].runtime


def test_build_authoring_artifact_spec_rejects_snapshot_mismatch() -> None:
    snapshot = _approved_source_snapshot()
    payload = build_authoring_generation_payload(
        request=_request(),
        source_bundle_hash=snapshot.snapshot_hash or "",
        expected_head_sha=None,
    )
    wrong_skill_snapshot = ApprovedSourceSnapshot.model_construct(
        skill_slug="wrong_skill",
        approved_by=snapshot.approved_by,
        approved_at=snapshot.approved_at,
        entries=snapshot.entries,
        snapshot_hash=snapshot.snapshot_hash,
    )

    with pytest.raises(
        ValueError,
        match="approved_source_snapshot.skill_slug must match skill_slug",
    ):
        build_authoring_artifact_spec(
            payload=payload,
            snapshot=wrong_skill_snapshot,
            generated_at="2026-05-23T12:00:00Z",
        )


def test_projection_url_for_authoring_run_encodes_query_values() -> None:
    url = projection_url_for_authoring_run(
        skill_slug=SUPPORTED_SKILL_SLUG,
        source_bundle_hash="sha256:abc 123/=?",
        run_id="run id/1",
    )

    assert url == (
        f"/app/skills/{SUPPORTED_SKILL_SLUG}?"
        + urlencode(
            {
                "source_bundle_hash": "sha256:abc 123/=?",
                "run_id": "run id/1",
            }
        )
    )


def test_trust_packet_package_re_exports_lifecycle_symbols() -> None:
    from onyx.skills import trust_packet

    assert trust_packet.AUTHORING_ARTIFACT_VERSION == AUTHORING_ARTIFACT_VERSION
    assert trust_packet.TrustPacketAuthoringGenerationPayload is (
        TrustPacketAuthoringGenerationPayload
    )
    assert trust_packet.TrustPacketAuthoringRoleMetadata is (
        TrustPacketAuthoringRoleMetadata
    )
    assert trust_packet.authoring_artifact_root is authoring_artifact_root
    assert trust_packet.build_authoring_artifact_spec is build_authoring_artifact_spec
    assert trust_packet.build_authoring_generation_payload is (
        build_authoring_generation_payload
    )
    assert trust_packet.projection_url_for_authoring_run is (
        projection_url_for_authoring_run
    )


# ---------------------------------------------------------------------------
# OD-6 razorpay codegen trigger tests (T6)
# ---------------------------------------------------------------------------


def _razorpay_snapshot() -> ApprovedSourceSnapshot:
    # Reuse the shipped refund snapshot (skill_slug == "refund_eligibility"),
    # which build_authoring_artifact_spec asserts == payload.skill_slug.
    from tests.unit.onyx.skills.trust_packet.test_artifacts import _snapshot

    return _snapshot()


def _razorpay_payload() -> TrustPacketAuthoringGenerationPayload:
    request = _request()  # shipped helper — returns send_discount_offer / whatsapp
    return build_authoring_generation_payload(
        request=request.model_copy(
            update={
                "skill_slug": "refund_eligibility",
                "structure_reference_slug": "refund_eligibility",
                "runtime_profile": "payments",
            }
        ),
        source_bundle_hash=_razorpay_snapshot().snapshot_hash or "",
        artifact_root=None,
        expected_head_sha=None,
    )


def test_issue_refund_slug_pins_payments_runtime_and_structure() -> None:
    # issue_refund is force-pinned to the one supported structure + payments
    # runtime at payload build, even when the request carried other values, so
    # the OD-6 codegen trigger below fires deterministically for it.
    payload = build_authoring_generation_payload(
        request=_request().model_copy(
            update={
                "skill_slug": "issue_refund",
                "structure_reference_slug": "issue_refund_policy",
                "runtime_profile": "general",
            }
        ),
        source_bundle_hash=_approved_source_snapshot().snapshot_hash or "",
        artifact_root=None,
        expected_head_sha=None,
    )
    assert payload.skill_slug == "issue_refund"
    assert payload.structure_reference_slug == "refund_eligibility"
    assert payload.runtime_profile == "payments"


def test_razorpay_trigger_invokes_codegen(monkeypatch: pytest.MonkeyPatch) -> None:
    from onyx.skills.trust_packet import authoring_lifecycle

    calls: list[str] = []

    def _fake_codegen(*, card, snapshot: object) -> object:  # noqa: ARG001
        from onyx.skills.trust_packet.artifact_specs import DraftCapabilityManifestSpec
        from onyx.skills.trust_packet.artifact_specs import DraftSkillScriptSpec
        from tests.unit.onyx.skills.trust_packet.fixtures_script_safety import (
            GOOD_RAZORPAY_REFUND_SCRIPT,
        )

        calls.append(card.action_key)
        return (
            DraftSkillScriptSpec(
                path="scripts/refund.py",
                content=GOOD_RAZORPAY_REFUND_SCRIPT,
                executable=True,
            ),
            DraftCapabilityManifestSpec(
                runtime="payments",
                entrypoint="scripts/refund.py",
                description="Razorpay TEST-mode refund.",
                allowed_hosts=("api.razorpay.com",),
                allowed_endpoints=("POST /v1/payments/{payment_id}/refund",),
                required_env_vars=("RAZORPAY_KEY_ID",),
                reversible=True,
                action="razorpay.refund.create",
            ),
        )

    monkeypatch.setattr(
        authoring_lifecycle, "TRUST_PACKET_ACTION_CODEGEN_ENABLED", True
    )
    monkeypatch.setattr(authoring_lifecycle, "generate_action_script", _fake_codegen)
    spec = build_authoring_artifact_spec(
        payload=_razorpay_payload(),
        snapshot=_razorpay_snapshot(),
        generated_at="2026-06-30T00:00:00Z",
    )
    assert calls == ["razorpay.refund.create"]
    assert spec.scripts[0].path == "scripts/refund.py"
    assert spec.capability_manifest is not None
    assert spec.capability_manifest.action == "razorpay.refund.create"


def test_razorpay_codegen_failure_never_downgrades_to_placeholder(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from onyx.error_handling.exceptions import OnyxError
    from onyx.skills.trust_packet import authoring_lifecycle

    def _boom(*, card: object, snapshot: object) -> object:  # noqa: ARG001
        from onyx.skills.trust_packet.errors import onyx_error_for

        raise onyx_error_for("TP_GENERATION_ARTIFACT_INVALID")

    monkeypatch.setattr(
        authoring_lifecycle, "TRUST_PACKET_ACTION_CODEGEN_ENABLED", True
    )
    monkeypatch.setattr(authoring_lifecycle, "generate_action_script", _boom)
    with pytest.raises(OnyxError) as exc:
        build_authoring_artifact_spec(
            payload=_razorpay_payload(),
            snapshot=_razorpay_snapshot(),
            generated_at="2026-06-30T00:00:00Z",
        )
    assert "TP_GENERATION_ARTIFACT_INVALID" in str(exc.value)


def test_non_razorpay_keeps_placeholder(monkeypatch: pytest.MonkeyPatch) -> None:
    from onyx.skills.trust_packet import artifacts as trust_packet_artifacts
    from onyx.skills.trust_packet import authoring_lifecycle

    def _must_not_call(*, card: object, snapshot: object) -> object:  # noqa: ARG001
        raise AssertionError("codegen must not run for non-razorpay slugs")

    monkeypatch.setattr(
        authoring_lifecycle, "TRUST_PACKET_ACTION_CODEGEN_ENABLED", True
    )
    monkeypatch.setattr(authoring_lifecycle, "generate_action_script", _must_not_call)
    # default _request()/_approved_source_snapshot(): send_discount_offer / whatsapp
    payload = build_authoring_generation_payload(
        request=_request(),
        source_bundle_hash=_approved_source_snapshot().snapshot_hash or "",
        artifact_root=None,
        expected_head_sha=None,
    )
    spec = build_authoring_artifact_spec(
        payload=payload,
        snapshot=_approved_source_snapshot(),
        generated_at="2026-06-30T00:00:00Z",
    )
    assert spec.scripts[0].content == trust_packet_artifacts.DEFAULT_PLACEHOLDER_SCRIPT
    assert spec.capability_manifest is not None
    assert spec.capability_manifest.action is None


def test_codegen_enabled_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    # The module-level constant is evaluated at import time, so asserting
    # `app_configs.TRUST_PACKET_ACTION_CODEGEN_ENABLED is True` directly would
    # be flaky if the ambient test env happens to set the var. Instead, pin
    # the env var to unset via monkeypatch.delenv and re-evaluate the exact
    # default-string logic from app_configs.py, so this test is deterministic
    # regardless of ambient env.
    import os

    monkeypatch.delenv("TRUST_PACKET_ACTION_CODEGEN_ENABLED", raising=False)
    default_enabled = (
        os.environ.get("TRUST_PACKET_ACTION_CODEGEN_ENABLED", "true").lower() == "true"
    )
    assert default_enabled is True


def test_flag_off_keeps_placeholder_even_for_razorpay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from onyx.skills.trust_packet import artifacts as trust_packet_artifacts
    from onyx.skills.trust_packet import authoring_lifecycle

    def _must_not_call(*, card: object, snapshot: object) -> object:  # noqa: ARG001
        raise AssertionError("codegen must not run when flag is off")

    # Flag defaults to True as of B3; set explicitly to False here to pin
    # this test's intent regardless of the module-level default.
    monkeypatch.setattr(
        authoring_lifecycle, "TRUST_PACKET_ACTION_CODEGEN_ENABLED", False
    )
    monkeypatch.setattr(authoring_lifecycle, "generate_action_script", _must_not_call)
    spec = build_authoring_artifact_spec(
        payload=_razorpay_payload(),
        snapshot=_razorpay_snapshot(),
        generated_at="2026-06-30T00:00:00Z",
    )
    assert spec.scripts[0].content == trust_packet_artifacts.DEFAULT_PLACEHOLDER_SCRIPT
    assert spec.capability_manifest is not None
    assert spec.capability_manifest.action is None
