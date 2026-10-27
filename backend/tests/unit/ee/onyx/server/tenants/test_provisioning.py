"""Unit tests for tenant provisioning helpers."""

from unittest.mock import MagicMock
from unittest.mock import patch

from ee.onyx.server.tenants.provisioning import configure_default_api_keys

_PROVISIONING_MODULE = "ee.onyx.server.tenants.provisioning"


def test_configure_default_api_keys_seeds_bedrock_when_enabled() -> None:
    db_session = MagicMock()
    with (
        patch(f"{_PROVISIONING_MODULE}.SKILLLAYER_LLM_STRATEGY", "bedrock"),
        patch(f"{_PROVISIONING_MODULE}.BEDROCK_DEFAULT_ENABLED", True),
        patch(f"{_PROVISIONING_MODULE}.ensure_bedrock_default_provider") as seed_mock,
    ):
        configure_default_api_keys(db_session)

    seed_mock.assert_called_once_with(db_session)


def test_configure_default_api_keys_noop_when_disabled() -> None:
    db_session = MagicMock()
    with (
        patch(f"{_PROVISIONING_MODULE}.SKILLLAYER_LLM_STRATEGY", "bedrock"),
        patch(f"{_PROVISIONING_MODULE}.BEDROCK_DEFAULT_ENABLED", False),
        patch(f"{_PROVISIONING_MODULE}.ensure_bedrock_default_provider") as seed_mock,
    ):
        configure_default_api_keys(db_session)

    seed_mock.assert_not_called()


def test_configure_default_api_keys_seeds_azure_when_selected() -> None:
    db_session = MagicMock()
    with (
        patch(f"{_PROVISIONING_MODULE}.SKILLLAYER_LLM_STRATEGY", "azure"),
        patch(f"{_PROVISIONING_MODULE}.ensure_azure_default_provider") as azure_seed,
        patch(
            f"{_PROVISIONING_MODULE}.ensure_bedrock_default_provider"
        ) as bedrock_seed,
    ):
        configure_default_api_keys(db_session)

    azure_seed.assert_called_once_with(db_session)
    bedrock_seed.assert_not_called()


def test_configure_default_api_keys_seeds_direct_anthropic() -> None:
    db_session = MagicMock()
    with (
        patch(f"{_PROVISIONING_MODULE}.SKILLLAYER_LLM_STRATEGY", "anthropic"),
        patch(f"{_PROVISIONING_MODULE}.ensure_anthropic_default_provider") as seed,
        patch(f"{_PROVISIONING_MODULE}.ensure_azure_default_provider") as azure,
        patch(f"{_PROVISIONING_MODULE}.ensure_bedrock_default_provider") as bedrock,
    ):
        configure_default_api_keys(db_session)
    seed.assert_called_once_with(db_session)
    azure.assert_not_called()
    bedrock.assert_not_called()
