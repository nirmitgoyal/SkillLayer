from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from onyx.llm.factory import get_detection_llm
from onyx.llm.factory import get_generation_llm
from onyx.llm.factory import get_llm
from onyx.llm.model_pins import BEDROCK_DETECTION_MODEL
from onyx.llm.model_pins import BEDROCK_GENERATION_MODEL


@patch("onyx.llm.factory.get_default_llm_for_model_name")
@patch("onyx.llm.factory.get_default_llm")
def test_detection_llm_uses_bedrock_pin(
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
@pytest.mark.parametrize("provider", ["azure", "anthropic"])
def test_direct_default_serves_detection_and_generation(
    mock_default: MagicMock, mock_pinned: MagicMock, provider: str
) -> None:
    mock_default.return_value.config.model_provider = provider
    assert get_detection_llm() is mock_default.return_value
    assert get_generation_llm() is mock_default.return_value
    mock_pinned.assert_not_called()


def test_direct_anthropic_uses_environment_key() -> None:
    with (
        patch("onyx.llm.factory.ANTHROPIC_API_KEY", "environment-key"),
        patch("onyx.llm.factory.LitellmLLM") as llm,
    ):
        get_llm(
            provider="anthropic",
            model="claude-sonnet-5",
            max_input_tokens=1_000_000,
            deployment_name=None,
            api_key="obsolete-database-key",
        )
    assert llm.call_args.kwargs["model_provider"] == "anthropic"
    assert llm.call_args.kwargs["model_name"] == "claude-sonnet-5"
    assert llm.call_args.kwargs["api_key"] == "environment-key"
    assert llm.call_args.kwargs["api_base"] is None
