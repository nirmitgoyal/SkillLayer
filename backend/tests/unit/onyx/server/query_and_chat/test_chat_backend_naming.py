from collections.abc import Generator
from contextlib import contextmanager
from unittest.mock import MagicMock
from unittest.mock import patch
from uuid import uuid4

from litellm.exceptions import APIConnectionError

from onyx.server.query_and_chat.chat_backend import rename_chat_session
from onyx.server.query_and_chat.models import ChatRenameRequest


@contextmanager
def _mock_db_session() -> Generator[MagicMock, None, None]:
    yield MagicMock()


def test_auto_name_provider_credential_failure_returns_noop_response() -> None:
    llm = MagicMock()
    llm.config.api_key = None
    llm.config.custom_config = {}
    llm.config.model_name = "gemini-2.5-flash"
    llm.config.model_provider = "google"

    request = MagicMock()
    request.headers = {}

    user = MagicMock()
    user.id = 1

    provider_error = APIConnectionError(
        message=(
            "Your default credentials were not found. To set up "
            "Application Default Credentials, see docs."
        ),
        llm_provider="google",
        model="gemini-2.5-flash",
    )

    with (
        patch(
            "onyx.server.query_and_chat.chat_backend.get_default_llm",
            return_value=llm,
        ),
        patch(
            "onyx.server.query_and_chat.chat_backend.get_session_with_current_tenant",
            side_effect=_mock_db_session,
        ),
        patch(
            "onyx.server.query_and_chat.chat_backend.check_llm_cost_limit_for_provider"
        ),
        patch(
            "onyx.server.query_and_chat.chat_backend.create_chat_history_chain",
            return_value=[],
        ),
        patch(
            "onyx.server.query_and_chat.chat_backend.get_llm_token_counter",
            return_value=lambda _: 0,
        ),
        patch(
            "onyx.server.query_and_chat.chat_backend.convert_chat_history_basic",
            return_value=[],
        ),
        patch(
            "onyx.server.query_and_chat.chat_backend.generate_chat_session_name",
            side_effect=provider_error,
        ) as generate_name,
        patch("onyx.server.query_and_chat.chat_backend.update_chat_session") as update,
    ):
        response = rename_chat_session(
            ChatRenameRequest(chat_session_id=uuid4(), name=None),
            request,
            user,
        )

    assert response.new_name == ""
    generate_name.assert_called_once()
    update.assert_not_called()
