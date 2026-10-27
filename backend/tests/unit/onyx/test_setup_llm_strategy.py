from unittest.mock import MagicMock
from unittest.mock import patch

from onyx.setup import setup_postgres


def test_anthropic_startup_replaces_existing_azure_default() -> None:
    db = MagicMock()
    with (
        patch("onyx.setup.SKILLLAYER_LLM_STRATEGY", "anthropic"),
        patch("onyx.setup.create_initial_public_credential"),
        patch("onyx.setup.create_initial_default_connector"),
        patch("onyx.setup.associate_default_cc_pair"),
        patch("onyx.setup.fetch_default_llm_model") as fetch_default,
        patch("onyx.setup.ensure_anthropic_default_provider") as anthropic,
        patch("onyx.setup.ensure_azure_default_provider") as azure,
        patch("onyx.setup.ensure_bedrock_default_provider") as bedrock,
    ):
        fetch_default.return_value.llm_provider.provider = "azure"
        setup_postgres(db)
    anthropic.assert_called_once_with(db)
    azure.assert_not_called()
    bedrock.assert_not_called()
