from unittest.mock import Mock

import pytest

from onyx.chat import process_message
from onyx.chat.llm_loop import EmptyLLMResponseError
from onyx.chat.models import AnswerStream
from onyx.chat.models import StreamingError
from onyx.configs import app_configs
from onyx.llm.interfaces import LLMConfig
from onyx.llm.models import ToolChoiceOptions
from onyx.server.query_and_chat.models import MessageResponseIDInfo
from onyx.server.query_and_chat.models import SendMessageRequest


def test_mock_llm_response_requires_integration_mode() -> None:
    assert app_configs.INTEGRATION_TESTS_MODE is False, (
        "Unit tests expect INTEGRATION_TESTS_MODE=false."
    )
    assert process_message.INTEGRATION_TESTS_MODE is False, (
        "process_message should reflect INTEGRATION_TESTS_MODE=false in unit tests."
    )

    request = SendMessageRequest(
        message="test",
        mock_llm_response='{"name":"internal_search","arguments":{"queries":["alpha"]}}',
    )
    mock_user = Mock()
    mock_user.id = "user-id"
    mock_user.is_anonymous = False
    mock_user.email = "user@example.com"

    with pytest.raises(
        ValueError,
        match="mock_llm_response can only be used when INTEGRATION_TESTS_MODE=true",
    ):
        next(
            process_message.handle_stream_message_objects(
                new_msg_req=request,
                user=mock_user,
            )
        )


def test_gather_stream_returns_empty_answer_when_streaming_error_only() -> None:
    packets: AnswerStream = iter(
        [
            MessageResponseIDInfo(
                user_message_id=None,
                reserved_assistant_message_id=42,
            ),
            StreamingError(
                error="OpenAI quota exceeded",
                error_code="BUDGET_EXCEEDED",
                is_retryable=False,
            ),
        ]
    )

    result = process_message.gather_stream(packets)

    assert result.answer == ""
    assert result.answer_citationless == ""
    assert result.error_msg == "OpenAI quota exceeded"
    assert result.message_id == 42


def test_threaded_empty_llm_response_preserves_error_details() -> None:
    llm = Mock()
    llm.config = LLMConfig(
        model_provider="openai",
        model_name="gpt-4o",
        temperature=0.0,
        max_input_tokens=4096,
        api_key="sk-test-secret",
    )
    error = EmptyLLMResponseError(
        provider="openai",
        model="gpt-4o",
        tool_choice=ToolChoiceOptions.AUTO,
        client_error_msg="OpenAI quota exceeded for sk-test-secret",
        error_code="BUDGET_EXCEEDED",
        is_retryable=False,
    )

    streaming_error = process_message._streaming_error_from_model_exception(
        error,
        llm,
        model_idx=0,
    )

    assert streaming_error.error_code == "BUDGET_EXCEEDED"
    assert streaming_error.is_retryable is False
    assert "quota exceeded" in streaming_error.error
    assert "sk-test-secret" not in streaming_error.error
    assert streaming_error.details == {
        "model": "gpt-4o",
        "provider": "openai",
        "tool_choice": "auto",
        "model_index": 0,
    }
