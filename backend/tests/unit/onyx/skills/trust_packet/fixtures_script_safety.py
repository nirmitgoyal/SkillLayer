"""Golden fixture for the script safety scanner (Task 12).

GOOD_RAZORPAY_REFUND_SCRIPT is a hand-authored, rule-compliant Razorpay refund
script that the scanner must accept with status == "passed".  It serves as:
  1. The end-to-end proof that the rule set is internally consistent on real
     sanctioned code (Task 12 integration proof).
  2. The B2 codegen target: the LLM prompt can include this as a reference.
"""

from __future__ import annotations

GOOD_RAZORPAY_REFUND_SCRIPT: str = '''\
import json
import os
import urllib.error
import urllib.parse
import urllib.request


def create_refund(payment_id: str, amount: int) -> dict:
    """Issue a Razorpay TEST-mode refund for a captured payment."""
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


if __name__ == "__main__":
    pid = os.getenv("RAZORPAY_PAYMENT_ID")
    amt_str = os.getenv("RAZORPAY_REFUND_AMOUNT")
    amt = int(amt_str) if amt_str else 0
    result = create_refund(pid, amt)
    print(json.dumps(result))
'''
