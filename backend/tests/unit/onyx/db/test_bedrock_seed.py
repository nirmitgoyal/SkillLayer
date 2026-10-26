from unittest.mock import MagicMock
from unittest.mock import patch

from onyx.db.bedrock_seed import ensure_bedrock_default_provider
from onyx.llm.constants import LlmProviderNames


@patch("onyx.db.bedrock_seed.update_default_provider")
@patch("onyx.db.bedrock_seed.upsert_llm_provider")
def test_seeds_bedrock_provider_and_sets_sonnet_default(
    mock_upsert: MagicMock, mock_default: MagicMock
) -> None:
    from onyx.llm.model_pins import BEDROCK_CHAT_MODEL
    from onyx.llm.model_pins import BEDROCK_GENERATION_MODEL

    provider = MagicMock()
    provider.id = 7
    mock_upsert.return_value = provider
    db = MagicMock()

    ensure_bedrock_default_provider(db)

    # provider upserted as bedrock
    req = mock_upsert.call_args.args[0]
    assert req.provider == LlmProviderNames.BEDROCK
    model_names = {m.name for m in req.model_configurations}
    assert BEDROCK_CHAT_MODEL in model_names
    assert BEDROCK_GENERATION_MODEL in model_names
    assert len(req.model_configurations) == len(model_names)
    # default set to the chat (Sonnet) model
    mock_default.assert_called_once_with(provider.id, BEDROCK_CHAT_MODEL, db)
