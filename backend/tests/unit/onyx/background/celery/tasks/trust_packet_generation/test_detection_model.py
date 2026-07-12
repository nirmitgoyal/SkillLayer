from unittest.mock import MagicMock
from unittest.mock import patch

from onyx.background.celery.tasks.trust_packet_generation.detection import (
    _resolve_detection_llm,
)
from onyx.background.celery.tasks.trust_packet_generation.detection import (
    run_trust_packet_detection,
)


@patch(
    "onyx.background.celery.tasks.trust_packet_generation.detection.get_detection_llm"
)
def test_resolve_detection_llm_always_uses_haiku_pin(mock_get: MagicMock) -> None:
    haiku = MagicMock()
    mock_get.return_value = haiku
    assert _resolve_detection_llm() is haiku
    mock_get.assert_called_once_with()


@patch(
    "onyx.background.celery.tasks.trust_packet_generation.detection._run_auto_pr_cycle"
)
@patch(
    "onyx.background.celery.tasks.trust_packet_generation.detection."
    "run_scheduled_detection_for_tenant"
)
@patch(
    "onyx.background.celery.tasks.trust_packet_generation.detection._resolve_detection_llm"
)
def test_run_detection_skips_gracefully_when_no_default_llm(
    mock_resolve_llm: MagicMock,
    mock_run_detection: MagicMock,
    mock_auto_pr: MagicMock,
) -> None:
    # An un-seeded tenant (no default LLM provider yet) must not crash the beat
    # task: resolution raises ValueError, the task logs and returns without
    # running the detection sweep or the auto-PR cycle.
    mock_resolve_llm.side_effect = ValueError("No default LLM model found")

    run_trust_packet_detection.run(tenant_id="tenant-1")

    mock_run_detection.assert_not_called()
    mock_auto_pr.assert_not_called()
