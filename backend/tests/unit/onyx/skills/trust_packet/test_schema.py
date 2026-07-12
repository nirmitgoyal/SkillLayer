from __future__ import annotations

from copy import deepcopy
from types import TracebackType
from typing import cast

import pytest
from pydantic import ValidationError

from onyx.skills.trust_packet.schema import SCHEMA_VERSION
from onyx.skills.trust_packet.schema import TrustPacket

JsonObject = dict[str, object]
PacketPayload = dict[str, object]


def _valid_packet_payload() -> PacketPayload:
    return {
        "schema_version": SCHEMA_VERSION,
        "skill_slug": "refund_eligibility",
        "generated_at": "2026-05-18T00:00:00Z",
        "source_bundle_hash": "sha256:1111111111111111111111111111111111111111111111111111111111111111",
        "review_status": "draft",
        "approved_sources": [
            {
                "source_id": "src_notion_refund_policy",
                "source_type": "notion",
                "title": "Refund policy",
                "url_or_document_id": "notion://refund-policy",
                "approved_by": "swish-tech-lead@example.com",
                "approved_at": "2026-05-18T00:00:00Z",
                "allowed_scope": "Refund eligibility rules only",
                "allowed_data_points": ["refund window", "duplicate payment"],
                "connector_or_import_source": "notion",
            }
        ],
        "evidence": [
            {
                "id": "evidence_refund_window",
                "source_id": "src_notion_refund_policy",
                "claim_ids": ["claim_refund_window"],
                "retrieval_snippet": "Refunds are available within 24 hours when an order was not delivered.",
                "synced_at": "2026-05-18T00:00:00Z",
                "content_hash": "sha256:2222222222222222222222222222222222222222222222222222222222222222",
            }
        ],
        "claims": [
            {
                "id": "claim_refund_window",
                "text": "A customer can be eligible when the order was not delivered and the request is within 24 hours.",
                "evidence_ids": ["evidence_refund_window"],
                "blocker_ids": [],
            }
        ],
        "tests": [
            {
                "id": "test_refund_window",
                "name": "undelivered order within refund window",
                "expected_behavior": "eligible",
                "status": "pass",
                "claim_ids": ["claim_refund_window"],
                "evidence_ids": ["evidence_refund_window"],
            }
        ],
        "blockers": [],
        "runtime_profiles": [
            {
                "runtime": "elevenlabs",
                "profile_path": "runtimes/elevenlabs.md",
                "install_instructions": "Install the same Skill Folder in the Swish ElevenLabs agent.",
                "test_instructions": "Swish runs the approved pilot cases in ElevenLabs.",
                "owner": "swish",
            }
        ],
    }


def _payload_objects(payload: PacketPayload, field_name: str) -> list[JsonObject]:
    value = payload[field_name]
    assert isinstance(value, list)
    return cast(list[JsonObject], value)


def test_valid_packet_parses() -> None:
    packet = TrustPacket.model_validate(_valid_packet_payload())

    assert packet.schema_version == SCHEMA_VERSION
    assert packet.skill_slug == "refund_eligibility"
    assert packet.runtime_profiles[0].runtime == "elevenlabs"


def test_accepts_generic_skill_slug_and_runtime_profile() -> None:
    payload = _valid_packet_payload()
    payload["skill_slug"] = "invoice_triage"
    runtime_profiles = _payload_objects(payload, "runtime_profiles")
    runtime_profiles[0]["runtime"] = "voice_agent"
    runtime_profiles[0]["profile_path"] = "runtimes/voice_agent.md"
    runtime_profiles[0]["owner"] = "customer-ops"

    packet = TrustPacket.model_validate(payload)

    assert packet.skill_slug == "invoice_triage"
    assert packet.runtime_profiles[0].runtime == "voice_agent"


def test_stable_json_round_trips() -> None:
    packet = TrustPacket.model_validate(_valid_packet_payload())
    serialized = packet.stable_json()

    assert '"skill_slug":"refund_eligibility"' in serialized
    assert TrustPacket.model_validate_json(serialized).stable_json() == serialized


def test_rejects_unsupported_schema_version() -> None:
    payload = _valid_packet_payload()
    payload["schema_version"] = "trust_packet.v2"

    with pytest_raises_validation_error("schema_version"):
        TrustPacket.model_validate(payload)


def test_rejects_missing_blockers_field() -> None:
    payload = _valid_packet_payload()
    payload.pop("blockers")

    with pytest_raises_validation_error("blockers"):
        TrustPacket.model_validate(payload)


def test_rejects_claim_with_unknown_evidence() -> None:
    payload = _valid_packet_payload()
    claims = _payload_objects(payload, "claims")
    claim = claims[0]
    claim["evidence_ids"] = ["missing_evidence"]

    with pytest_raises_validation_error("unknown evidence"):
        TrustPacket.model_validate(payload)


def test_rejects_evidence_from_unapproved_source() -> None:
    payload = _valid_packet_payload()
    evidence = _payload_objects(payload, "evidence")
    item = evidence[0]
    item["source_id"] = "src_unapproved"

    with pytest_raises_validation_error("unapproved source"):
        TrustPacket.model_validate(payload)


def test_rejects_blocker_with_unknown_claim() -> None:
    payload = _valid_packet_payload()
    payload["blockers"] = [
        {
            "id": "blocker_missing_claim",
            "code": "missing_claim",
            "message": "Claim needs review.",
            "owner": "skilllayer",
            "retryable": True,
            "claim_ids": ["missing_claim"],
        }
    ]

    with pytest_raises_validation_error("unknown claims"):
        TrustPacket.model_validate(payload)


@pytest.mark.parametrize(
    ("field_name", "id_field", "match"),
    [
        ("approved_sources", "source_id", "duplicate approved source"),
        ("evidence", "id", "duplicate evidence"),
        ("claims", "id", "duplicate claim"),
        ("blockers", "id", "duplicate blocker"),
        ("tests", "id", "duplicate generated test"),
    ],
)
def test_rejects_duplicate_ids(
    field_name: str,
    id_field: str,
    match: str,
) -> None:
    payload = _valid_packet_payload()
    items = _payload_objects(payload, field_name)
    if items:
        item = items[0]
    else:
        item: JsonObject = {
            "id": "blocker_refund_window",
            "code": "needs_review",
            "message": "Needs review.",
            "owner": "skilllayer",
            "retryable": True,
            "claim_ids": ["claim_refund_window"],
        }
        items.append(item)
    duplicate = deepcopy(item)
    duplicate[id_field] = item[id_field]
    items.append(duplicate)

    with pytest_raises_validation_error(match):
        TrustPacket.model_validate(payload)


def test_rejects_evidence_claim_link_missing_from_claim() -> None:
    payload = _valid_packet_payload()
    evidence = _payload_objects(payload, "evidence")
    item = evidence[0]
    other_evidence = deepcopy(item)
    other_evidence["id"] = "evidence_other_refund_window"
    other_evidence["content_hash"] = (
        "sha256:3333333333333333333333333333333333333333333333333333333333333333"
    )
    evidence.append(other_evidence)
    claims = _payload_objects(payload, "claims")
    claim = claims[0]
    claim["evidence_ids"] = ["evidence_other_refund_window"]

    with pytest_raises_validation_error("does not list evidence"):
        TrustPacket.model_validate(payload)


def test_rejects_claim_evidence_link_missing_from_evidence() -> None:
    payload = _valid_packet_payload()
    evidence = _payload_objects(payload, "evidence")
    item = evidence[0]
    item["claim_ids"] = ["claim_other_refund_window"]
    claims = _payload_objects(payload, "claims")
    claim = claims[0]
    other_claim = deepcopy(claim)
    other_claim["id"] = "claim_other_refund_window"
    claims.append(other_claim)

    with pytest_raises_validation_error("does not list claim"):
        TrustPacket.model_validate(payload)


class pytest_raises_validation_error:
    def __init__(self, match: str) -> None:
        self.match = match

    def __enter__(self) -> None:
        return None

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> bool:
        if exc_type is None:
            raise AssertionError("expected ValidationError")
        if not issubclass(exc_type, ValidationError):
            return False
        assert exc is not None
        if self.match not in str(exc):
            raise AssertionError(f"expected {self.match!r} in {exc!r}")
        return True
