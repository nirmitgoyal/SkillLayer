from unittest.mock import MagicMock
from unittest.mock import patch

from onyx.auth.email_utils import send_login_code_email


def test_send_login_code_email_includes_code() -> None:
    fake_resp = MagicMock()
    fake_resp.raise_for_status = MagicMock()
    fake_logo = MagicMock()
    fake_logo.data = b"fake-logo-bytes"
    with (
        patch("onyx.auth.email_utils.EMAIL_CONFIGURED", True),
        patch("onyx.auth.email_utils.RESEND_API_KEY", "test-key"),
        patch("onyx.auth.email_utils.requests.post", return_value=fake_resp) as post,
        patch(
            "onyx.auth.email_utils.OnyxRuntime.get_emailable_logo",
            return_value=fake_logo,
        ),
    ):
        send_login_code_email("user@corp.com", "123456")

    assert post.call_args.args[0] == "https://api.resend.com/emails"
    body = post.call_args.kwargs["json"]
    assert body["to"] == ["user@corp.com"]
    assert "123456" in body["html"]
    assert "123456" in body["text"]
