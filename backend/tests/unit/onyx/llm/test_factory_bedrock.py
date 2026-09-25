from unittest.mock import MagicMock
from unittest.mock import patch

from onyx.llm.factory import get_detection_llm
from onyx.llm.factory import get_generation_llm
from onyx.llm.model_pins import BEDROCK_DETECTION_MODEL
from onyx.llm.model_pins import BEDROCK_GENERATION_MODEL


@patch("onyx.llm.factory.get_default_llm_for_model_name")
@patch("onyx.llm.factory.get_default_llm")
def test_detection_llm_uses_haiku_pin(
    mock_default: MagicMock, mock_get: MagicMock
) -> None:
    mock_default.return_value.config.model_provider = "bedrock"
    get_detection_llm()
    mock_get.assert_called_once_with(BEDROCK_DETECTION_MODEL)


@patch("onyx.llm.factory.get_default_llm_for_model_name")
@patch("onyx.llm.factory.get_default_llm")
def test_generation_llm_uses_sonnet_pin(
    mock_default: MagicMock, mock_get: MagicMock
) -> None:
    mock_default.return_value.config.model_provider = "bedrock"
    get_generation_llm()
    mock_get.assert_called_once_with(BEDROCK_GENERATION_MODEL)


@patch("onyx.llm.factory.get_default_llm_for_model_name")
@patch("onyx.llm.factory.get_default_llm")
def test_azure_default_serves_detection_and_generation(
    mock_default: MagicMock, mock_pinned: MagicMock
) -> None:
    mock_default.return_value.config.model_provider = "azure"
    assert get_detection_llm() is mock_default.return_value
    assert get_generation_llm() is mock_default.return_value
    mock_pinned.assert_not_called()
