import base64
from typing import Any

import pytest

from onyx.auth import email_utils
from onyx.auth.email_utils import build_user_email_invite
from onyx.auth.email_utils import send_email
from onyx.configs.constants import AuthType
from onyx.configs.constants import ONYX_DEFAULT_APPLICATION_NAME
from onyx.db.engine.sql_engine import SqlEngine
from onyx.server.runtime.onyx_runtime import OnyxRuntime


def test_send_email_with_resend(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    class FakeResponse:
        status_code = 200
        text = ""

        def raise_for_status(self) -> None:
            pass

    def fake_post(url: str, **kwargs: Any) -> FakeResponse:
        captured["url"] = url
        captured["kwargs"] = kwargs
        return FakeResponse()

    monkeypatch.setattr(email_utils, "EMAIL_CONFIGURED", True)
    monkeypatch.setattr(email_utils, "RESEND_API_KEY", "test_resend_key")
    monkeypatch.setattr(email_utils.requests, "post", fake_post)

    logo_bytes = b"\x89PNG\r\n fake logo bytes"
    send_email(
        "user@example.com",
        "Subject Line",
        "<html>body</html>",
        "text body",
        mail_from="sender@example.com",
        inline_png=("logo.png", logo_bytes),
    )

    assert captured["url"] == "https://api.resend.com/emails"

    headers = captured["kwargs"]["headers"]
    assert headers["Authorization"] == "Bearer test_resend_key"

    body = captured["kwargs"]["json"]
    assert body["from"] == "sender@example.com"
    assert body["to"] == ["user@example.com"]
    assert body["subject"] == "Subject Line"
    assert body["html"] == "<html>body</html>"
    assert body["text"] == "text body"

    attachment = body["attachments"][0]
    assert attachment["content_id"] == "logo.png"
    assert attachment["content_type"] == "image/png"
    assert base64.b64decode(attachment["content"]) == logo_bytes


@pytest.mark.skip(
    reason="This sends real emails, so only run when you really want to test this!"
)
def test_send_user_email_invite() -> None:
    SqlEngine.init_engine(pool_size=20, max_overflow=5)

    application_name = ONYX_DEFAULT_APPLICATION_NAME

    onyx_file = OnyxRuntime.get_emailable_logo()

    subject = f"Invitation to Join {application_name} Organization"

    FROM_EMAIL = "noreply@onyx.app"
    TO_EMAIL = "support@onyx.app"
    text_content, html_content = build_user_email_invite(
        FROM_EMAIL, TO_EMAIL, ONYX_DEFAULT_APPLICATION_NAME, AuthType.CLOUD
    )

    send_email(
        TO_EMAIL,
        subject,
        html_content,
        text_content,
        mail_from=FROM_EMAIL,
        inline_png=("logo.png", onyx_file.data),
    )
