from unittest.mock import patch

from onyx.llm.factory import get_detection_llm
from onyx.llm.factory import get_generation_llm
from onyx.llm.model_pins import BEDROCK_DETECTION_MODEL
from onyx.llm.model_pins import BEDROCK_GENERATION_MODEL


@patch("onyx.llm.factory.get_default_llm_for_model_name")
def test_detection_llm_uses_haiku_pin(mock_get: patch) -> None:
    get_detection_llm()
    mock_get.assert_called_once_with(BEDROCK_DETECTION_MODEL)


@patch("onyx.llm.factory.get_default_llm_for_model_name")
def test_generation_llm_uses_sonnet_pin(mock_get: patch) -> None:
    get_generation_llm()
    mock_get.assert_called_once_with(BEDROCK_GENERATION_MODEL)
