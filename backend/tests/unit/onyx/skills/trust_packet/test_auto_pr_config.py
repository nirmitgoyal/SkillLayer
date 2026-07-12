from __future__ import annotations

from onyx.configs.app_configs import TRUST_PACKET_AUTO_PR_EVIDENCE_STRENGTH_THRESHOLD


def test_threshold_is_a_unit_interval_float() -> None:
    assert isinstance(TRUST_PACKET_AUTO_PR_EVIDENCE_STRENGTH_THRESHOLD, float)
    assert 0.0 <= TRUST_PACKET_AUTO_PR_EVIDENCE_STRENGTH_THRESHOLD <= 1.0


def test_threshold_default_recalibrated_for_evidence_strength_scale() -> None:
    # Recalibrated from the legacy 0.7 LLM-confidence gate to the
    # evidence_strength() scale: 3 distinct docs (0.5) or 2 docs seen twice
    # (0.43) clear it; 2 docs seen once (0.33) does not.
    assert TRUST_PACKET_AUTO_PR_EVIDENCE_STRENGTH_THRESHOLD == 0.4
