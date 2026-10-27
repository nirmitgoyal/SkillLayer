from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from onyx.db.anthropic_seed import ensure_anthropic_default_provider


@pytest.mark.parametrize("api_key", [None, "", "   "])
def test_anthropic_seed_requires_key(api_key: str | None) -> None:
    with (
        patch("onyx.db.anthropic_seed.ANTHROPIC_API_KEY", api_key),
        patch("onyx.db.anthropic_seed.upsert_llm_provider") as upsert,
        pytest.raises(ValueError, match="ANTHROPIC_API_KEY"),
    ):
        ensure_anthropic_default_provider(MagicMock())
    upsert.assert_not_called()


@pytest.mark.parametrize("existing_id", [None, 12])
def test_anthropic_seed_replaces_default_without_storing_key(
    existing_id: int | None,
) -> None:
    db = MagicMock()
    existing = MagicMock(id=existing_id) if existing_id is not None else None
    with (
        patch("onyx.db.anthropic_seed.ANTHROPIC_API_KEY", "test-key"),
        patch(
            "onyx.db.anthropic_seed.fetch_existing_llm_provider",
            return_value=existing,
        ),
        patch("onyx.db.anthropic_seed.upsert_llm_provider") as upsert,
        patch("onyx.db.anthropic_seed.update_default_provider") as default,
    ):
        upsert.return_value.id = 7
        ensure_anthropic_default_provider(db)

    request = upsert.call_args.args[0]
    assert request.id == existing_id
    assert request.provider == "anthropic"
    assert request.api_key is None
    assert request.api_base is None
    assert request.deployment_name is None
    assert [model.name for model in request.model_configurations] == ["claude-sonnet-5"]
    default.assert_called_once_with(7, "claude-sonnet-5", db)
