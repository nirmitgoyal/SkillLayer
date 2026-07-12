from onyx.skills.trust_packet.action_cards import format_endpoint
from onyx.skills.trust_packet.action_cards import RAZORPAY_CREATE_REFUND_CARD
from onyx.skills.trust_packet.script_safety import derive_observed_capabilities
from onyx.skills.trust_packet.script_safety import ObservedCapabilities
from onyx.skills.trust_packet.script_safety import scan_and_observe
from tests.unit.onyx.skills.trust_packet.fixtures_script_safety import (
    GOOD_RAZORPAY_REFUND_SCRIPT,
)

_GETENV_SCRIPT = """\
import json
import os
import urllib.error
import urllib.parse
import urllib.request


def create_refund(payment_id: str, amount: int) -> dict:
    key_id = os.getenv("RAZORPAY_KEY_ID")
    secret = os.getenv("RAZORPAY_KEY_SECRET")
    url = "https://api.razorpay.com/v1/payments/" + payment_id + "/refund"
    data = bytes(json.dumps({"amount": amount}), "ascii")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    mgr = urllib.request.HTTPPasswordMgrWithDefaultRealm()
    mgr.add_password(None, "https://api.razorpay.com", key_id, secret)
    handler = urllib.request.HTTPBasicAuthHandler(mgr)
    opener = urllib.request.build_opener(handler)
    resp = opener.open(req)
    body = resp.read()
    return json.loads(body)
"""


def test_scan_and_observe_surfaces_resolved_host_and_endpoint() -> None:
    report = scan_and_observe(GOOD_RAZORPAY_REFUND_SCRIPT, RAZORPAY_CREATE_REFUND_CARD)
    assert report.status == "passed"
    assert report.observed.hosts == ("api.razorpay.com",)
    assert report.observed.endpoints == (
        format_endpoint("POST", "/v1/payments/{payment_id}/refund"),
    )


def test_derive_collects_getenv_env_names() -> None:
    observed = derive_observed_capabilities(_GETENV_SCRIPT, RAZORPAY_CREATE_REFUND_CARD)
    # os.getenv reads (Call form) must be captured, not only os.environ Subscript.
    assert set(observed.env_vars) >= {"RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET"}


def test_observed_default_empty_on_inert_script() -> None:
    report = scan_and_observe("x = 1\n", RAZORPAY_CREATE_REFUND_CARD)
    assert report.observed == ObservedCapabilities()
