"""T15: catalog_version is stamped onto catalog-fill candidate rows at write
time so the read-time compose can flag superseded fills as stale.

Tests the pure column mapper ``candidate_skill_values`` — a stamped cluster
carries its ``catalog_version`` into the ``candidate_payload`` JSONB (no schema
migration), a legacy cluster (None) does not.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from onyx.db.trust_packet_candidate import candidate_skill_values


def _cluster(catalog_version: str | None) -> Any:
    candidate = SimpleNamespace(
        title="Refund eligibility",
        skill_slug="refund_eligibility",
        skill_summary="Is this refund within policy?",
        evidence_refs=[
            SimpleNamespace(model_dump=lambda **_kwargs: {"document_id": "d1"})
        ],
        model_dump=lambda **_kwargs: {"skill_slug": "refund_eligibility"},
    )
    return SimpleNamespace(
        cluster_hash="cluster_sha256:abc",
        candidate=candidate,
        confidence=0.7,
        member_candidate_ids=("c1",),
        catalog_version=catalog_version,
    )


def test_catalog_version_stamped_into_candidate_payload() -> None:
    values = candidate_skill_values(
        cluster=_cluster("2026-06-20-v1"),
        channel_id="C1",
        channel_name="#support",
        workspace_domain="acme",
        documents_considered=3,
    )
    assert values["candidate_payload"]["catalog_version"] == "2026-06-20-v1"


def test_legacy_cluster_does_not_stamp_catalog_version() -> None:
    values = candidate_skill_values(
        cluster=_cluster(None),
        channel_id="C1",
        channel_name="#support",
        workspace_domain="acme",
        documents_considered=3,
    )
    assert "catalog_version" not in values["candidate_payload"]
