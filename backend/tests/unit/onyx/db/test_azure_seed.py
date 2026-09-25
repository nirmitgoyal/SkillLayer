from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from onyx.db.azure_seed import ensure_azure_default_provider
from onyx.llm.constants import LlmProviderNames


def test_azure_seed_requires_complete_configuration() -> None:
    with patch("onyx.db.azure_seed.AZURE_OPENAI_DEPLOYMENT_NAME", None):
        with pytest.raises(ValueError, match="AZURE_OPENAI_DEPLOYMENT_NAME"):
            ensure_azure_default_provider(MagicMock())


@patch("onyx.db.azure_seed.update_default_provider")
@patch("onyx.db.azure_seed.upsert_llm_provider")
@patch("onyx.db.azure_seed.fetch_existing_llm_provider", return_value=None)
def test_azure_seed_sets_default_deployment(
    mock_existing: MagicMock, mock_upsert: MagicMock, mock_default: MagicMock
) -> None:
    mock_upsert.return_value.id = 7
    db = MagicMock()
    with (
        patch(
            "onyx.db.azure_seed.AZURE_OPENAI_API_BASE",
            "https://skilllayer.services.ai.azure.com/openai/v1/responses",
        ),
        patch("onyx.db.azure_seed.AZURE_OPENAI_API_KEY", "test-key"),
        patch("onyx.db.azure_seed.AZURE_OPENAI_API_VERSION", "v1"),
        patch("onyx.db.azure_seed.AZURE_OPENAI_DEPLOYMENT_NAME", "test-deployment"),
        patch("onyx.db.azure_seed.AZURE_OPENAI_MODEL_NAME", "gpt-6-sol"),
    ):
        ensure_azure_default_provider(db)

    request = mock_upsert.call_args.args[0]
    assert request.provider == LlmProviderNames.AZURE
    assert request.api_base == "https://skilllayer.services.ai.azure.com"
    assert request.api_version == "v1"
    assert request.deployment_name == "test-deployment"
    assert [model.name for model in request.model_configurations] == ["gpt-6-sol"]
    assert request.model_configurations[0].max_input_tokens == 922_000
    assert request.model_configurations[0].supports_reasoning is True
    assert request.model_configurations[0].supports_image_input is True
    mock_default.assert_called_once_with(7, "gpt-6-sol", db)
    mock_existing.assert_called_once()
