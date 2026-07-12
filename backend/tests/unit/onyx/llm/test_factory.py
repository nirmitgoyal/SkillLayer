from contextlib import contextmanager
from typing import Generator
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from onyx.llm.constants import LlmProviderNames
from onyx.llm.factory import _build_provider_extra_headers
from onyx.llm.factory import get_default_llm_for_model_name
from onyx.llm.factory import get_llm
from onyx.llm.factory import llm_from_provider
from onyx.llm.well_known_providers.constants import OLLAMA_API_KEY_CONFIG_KEY
from onyx.server.manage.llm.models import LLMProviderView
from onyx.server.manage.llm.models import ModelConfigurationView


def test_build_provider_extra_headers_adds_bearer_for_ollama_api_key() -> None:
    headers = _build_provider_extra_headers(
        LlmProviderNames.OLLAMA_CHAT,
        {OLLAMA_API_KEY_CONFIG_KEY: "  test-key  "},
    )

    assert headers == {"Authorization": "Bearer test-key"}


def test_build_provider_extra_headers_keeps_existing_bearer_prefix() -> None:
    headers = _build_provider_extra_headers(
        LlmProviderNames.OLLAMA_CHAT,
        {OLLAMA_API_KEY_CONFIG_KEY: "bearer test-key"},
    )

    assert headers == {"Authorization": "bearer test-key"}


def test_build_provider_extra_headers_ignores_empty_ollama_api_key() -> None:
    headers = _build_provider_extra_headers(
        LlmProviderNames.OLLAMA_CHAT,
        {OLLAMA_API_KEY_CONFIG_KEY: "   "},
    )

    assert headers == {}


def _build_provider_view(
    provider: str,
    max_input_tokens: int | None,
) -> LLMProviderView:
    return LLMProviderView(
        id=1,
        name="test-provider",
        provider=provider,
        model_configurations=[
            ModelConfigurationView(
                name="test-model",
                is_visible=True,
                max_input_tokens=max_input_tokens,
                supports_image_input=False,
            )
        ],
        api_key=None,
        api_base="http://localhost:11434",
        api_version=None,
        custom_config=None,
        is_public=True,
        is_auto_mode=False,
        groups=[],
        personas=[],
        deployment_name=None,
    )


def test_get_llm_sets_ollama_num_ctx_model_kwarg() -> None:
    with patch("onyx.llm.factory.LitellmLLM") as mock_litellm_llm:
        get_llm(
            provider=LlmProviderNames.OLLAMA_CHAT,
            model="test-model",
            deployment_name=None,
            max_input_tokens=4096,
            model_kwargs={"num_ctx": 8192},
        )

        kwargs = mock_litellm_llm.call_args.kwargs
        assert kwargs["model_kwargs"] == {"num_ctx": 8192}


def test_get_llm_does_not_set_ollama_num_ctx_for_non_ollama_provider() -> None:
    with patch("onyx.llm.factory.LitellmLLM") as mock_litellm_llm:
        get_llm(
            provider=LlmProviderNames.OPENAI,
            model="gpt-4o-mini",
            deployment_name=None,
            max_input_tokens=4096,
        )

        kwargs = mock_litellm_llm.call_args.kwargs
        assert kwargs["model_kwargs"] == {}


def test_llm_from_provider_passes_configured_ollama_num_ctx() -> None:
    provider = _build_provider_view(
        provider=LlmProviderNames.OLLAMA_CHAT,
        max_input_tokens=16384,
    )

    with patch("onyx.llm.factory.get_llm") as mock_get_llm:
        llm_from_provider(
            model_name="test-model",
            llm_provider=provider,
        )

        kwargs = mock_get_llm.call_args.kwargs
        assert kwargs["max_input_tokens"] == 16384
        assert kwargs["model_kwargs"] == {"num_ctx": 16384}


def test_llm_from_provider_omits_ollama_num_ctx_when_model_context_unknown() -> None:
    provider = _build_provider_view(
        provider=LlmProviderNames.OLLAMA_CHAT,
        max_input_tokens=None,
    )

    with (
        patch(
            "onyx.llm.factory.get_max_input_tokens_from_llm_provider",
            return_value=32000,
        ),
        patch("onyx.llm.factory.get_llm") as mock_get_llm,
    ):
        llm_from_provider(
            model_name="test-model",
            llm_provider=provider,
        )

        kwargs = mock_get_llm.call_args.kwargs
        assert kwargs["max_input_tokens"] == 32000
        assert kwargs["model_kwargs"] == {}


def test_llm_from_provider_never_sets_ollama_num_ctx_for_non_ollama_provider() -> None:
    provider = _build_provider_view(
        provider=LlmProviderNames.OPENAI,
        max_input_tokens=16384,
    )

    with patch("onyx.llm.factory.get_llm") as mock_get_llm:
        llm_from_provider(
            model_name="test-model",
            llm_provider=provider,
        )

        kwargs = mock_get_llm.call_args.kwargs
        assert kwargs["max_input_tokens"] == 16384
        assert kwargs["model_kwargs"] == {}


# ---------------------------------------------------------------------------
# get_default_llm_for_model_name
# ---------------------------------------------------------------------------


@contextmanager
def _fake_session_cm(db_session_mock: MagicMock) -> Generator[MagicMock, None, None]:
    yield db_session_mock


def test_get_default_llm_for_model_name_raises_when_no_default_model() -> None:
    db_session_mock = MagicMock()

    with (
        patch(
            "onyx.llm.factory.get_session_with_current_tenant",
            return_value=_fake_session_cm(db_session_mock),
        ),
        patch(
            "onyx.llm.factory.fetch_default_llm_model",
            return_value=None,
        ),
        pytest.raises(ValueError, match="No default LLM model found"),
    ):
        get_default_llm_for_model_name("claude-sonnet-4-6")


def test_get_default_llm_for_model_name_returns_llm_with_swapped_model() -> None:
    db_session_mock = MagicMock()
    fake_llm = MagicMock()

    # Build a minimal model stub with an llm_provider that LLMProviderView.from_model can use
    fake_provider_view = MagicMock(spec=LLMProviderView)
    model_stub = MagicMock()
    model_stub.llm_provider = MagicMock()

    with (
        patch(
            "onyx.llm.factory.get_session_with_current_tenant",
            return_value=_fake_session_cm(db_session_mock),
        ),
        patch(
            "onyx.llm.factory.fetch_default_llm_model",
            return_value=model_stub,
        ),
        patch(
            "onyx.llm.factory.LLMProviderView.from_model",
            return_value=fake_provider_view,
        ),
        patch(
            "onyx.llm.factory.llm_from_provider",
            return_value=fake_llm,
        ) as mock_llm_from_provider,
    ):
        result = get_default_llm_for_model_name("claude-haiku-4-5")

    assert result is fake_llm
    call_kwargs = mock_llm_from_provider.call_args.kwargs
    assert call_kwargs["model_name"] == "claude-haiku-4-5"
    assert call_kwargs["llm_provider"] is fake_provider_view
