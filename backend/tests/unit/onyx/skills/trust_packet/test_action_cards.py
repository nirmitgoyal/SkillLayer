from __future__ import annotations

import pytest

from onyx.error_handling.exceptions import OnyxError
from onyx.skills.trust_packet.action_cards import get_card
from onyx.skills.trust_packet.action_cards import RAZORPAY_CREATE_REFUND_CARD


def test_razorpay_card_is_test_mode_and_pinned() -> None:
    card = RAZORPAY_CREATE_REFUND_CARD
    assert card.action_key == "razorpay.refund.create"
    assert card.reversible is True  # TEST mode = no real money
    assert card.allowed_hosts == ("api.razorpay.com",)
    assert len(card.allowed_endpoints) == 1
    ep = card.allowed_endpoints[0]
    assert ep.method == "POST"
    assert ep.host == "api.razorpay.com"
    assert ep.path_template == "/v1/payments/{payment_id}/refund"
    assert card.credential_env_vars == ("RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET")
    assert card.config_env_vars == ("RAZORPAY_PAYMENT_ID", "RAZORPAY_REFUND_AMOUNT")
    assert card.auth_scheme == "basic"
    assert card.env_var_names == (
        "RAZORPAY_KEY_ID",
        "RAZORPAY_KEY_SECRET",
        "RAZORPAY_PAYMENT_ID",
        "RAZORPAY_REFUND_AMOUNT",
    )
    assert card.allowed_object_methods == ("add_password", "open", "read", "add_header")


def test_get_card_known_and_unknown() -> None:
    assert get_card("razorpay.refund.create") is RAZORPAY_CREATE_REFUND_CARD
    with pytest.raises(OnyxError) as excinfo:
        get_card("razorpay.payout.create")
    assert "TP_SCRIPT_SCAN_FAILED" in excinfo.value.detail
