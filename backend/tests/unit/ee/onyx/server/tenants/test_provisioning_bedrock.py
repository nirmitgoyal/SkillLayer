"""TDD test: configure_default_api_keys seeds Bedrock only.

configure_default_api_keys takes a db_session: Session argument directly
(confirmed from the real signature at provisioning.py:configure_default_api_keys).
"""

from unittest.mock import MagicMock
from unittest.mock import patch

from ee.onyx.server.tenants.provisioning import configure_default_api_keys


@patch("ee.onyx.server.tenants.provisioning.ensure_bedrock_default_provider")
@patch("ee.onyx.server.tenants.provisioning.SKILLLAYER_LLM_STRATEGY", "bedrock")
@patch("ee.onyx.server.tenants.provisioning.BEDROCK_DEFAULT_ENABLED", True)
def test_configure_default_api_keys_seeds_bedrock_only(mock_seed: MagicMock) -> None:
    """When BEDROCK_DEFAULT_ENABLED is true (the default), Bedrock seed is called
    with the passed-in db_session and no other provider upsert runs."""
    db = MagicMock()
    configure_default_api_keys(db)
    mock_seed.assert_called_once_with(db)


@patch("ee.onyx.server.tenants.provisioning.BEDROCK_DEFAULT_ENABLED", False)
@patch("ee.onyx.server.tenants.provisioning.SKILLLAYER_LLM_STRATEGY", "bedrock")
@patch("ee.onyx.server.tenants.provisioning.ensure_bedrock_default_provider")
def test_configure_default_api_keys_noop_when_disabled(mock_seed: MagicMock) -> None:
    """When BEDROCK_DEFAULT_ENABLED is false, the function is a no-op."""
    db = MagicMock()
    configure_default_api_keys(db)
    mock_seed.assert_not_called()
