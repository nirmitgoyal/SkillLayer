"""Trusted, server-authored API context cards.

A card is the CAPABILITY ALLOWLIST CEILING for a generated action script
(spec HR-1): the static scanner asserts the script's observed capabilities are
a subset of its card. The LLM can declare nothing the card does not already
permit. Cards are authored + reviewed as code; never derived from evidence.
"""

from __future__ import annotations

from dataclasses import dataclass

from onyx.skills.trust_packet.errors import onyx_error_for

__all__ = [
    "AllowedEndpoint",
    "ApiContextCard",
    "RAZORPAY_CREATE_REFUND_CARD",
    "format_endpoint",
    "get_card",
]


def format_endpoint(method: str, path_template: str) -> str:
    """Canonical endpoint string: UPPER method + single space + path template.

    The ONLY producer of endpoint strings. Used by the derived/observed
    endpoints, the manifest reconcile, the card-side comparison, and the
    codegen prompt so the three independently-produced strings never drift on
    whitespace or method case.
    """
    return f"{method.upper()} {path_template}"


@dataclass(frozen=True, slots=True)
class AllowedEndpoint:
    method: str
    host: str
    path_template: str


@dataclass(frozen=True, slots=True)
class ApiContextCard:
    action_key: str
    summary: str
    reversible: bool
    allowed_hosts: tuple[str, ...]
    allowed_endpoints: tuple[AllowedEndpoint, ...]
    credential_env_vars: tuple[str, ...]
    config_env_vars: tuple[str, ...]
    required_scopes: tuple[str, ...]
    auth_scheme: str  # "basic" | "bearer_header"
    auth_header_name: str
    allowed_imports: tuple[str, ...]
    allowed_call_targets: tuple[str, ...]
    # Method names that may be called on objects constructed by an allowed_call_targets
    # constructor (e.g. mgr.add_password where mgr = HTTPPasswordMgrWithDefaultRealm()).
    # This is a tight relaxation: the var MUST be assigned directly from an allowlisted
    # constructor call, AND the method name MUST appear in this tuple.
    allowed_object_methods: tuple[str, ...]

    @property
    def env_var_names(self) -> tuple[str, ...]:
        return self.credential_env_vars + self.config_env_vars


RAZORPAY_CREATE_REFUND_CARD = ApiContextCard(
    action_key="razorpay.refund.create",
    summary="Issue a TEST-mode refund for a captured Razorpay payment.",
    reversible=True,  # TEST mode (rzp_test_) — no real money moves
    allowed_hosts=("api.razorpay.com",),
    allowed_endpoints=(
        AllowedEndpoint(
            method="POST",
            host="api.razorpay.com",
            path_template="/v1/payments/{payment_id}/refund",
        ),
    ),
    credential_env_vars=("RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET"),
    config_env_vars=("RAZORPAY_PAYMENT_ID", "RAZORPAY_REFUND_AMOUNT"),
    required_scopes=(),
    auth_scheme="basic",
    auth_header_name="Authorization",
    # stdlib-only egress; HTTPBasicAuthHandler is the sanctioned cred path (HR-AUTH)
    allowed_imports=(
        "os",
        "json",
        "urllib.request",
        "urllib.parse",
        "urllib.error",
    ),
    allowed_call_targets=(
        "os.environ.__getitem__",
        "os.getenv",
        "json.dumps",
        "json.loads",
        "urllib.parse.urlencode",
        "urllib.request.HTTPPasswordMgrWithDefaultRealm",
        "urllib.request.HTTPBasicAuthHandler",
        "urllib.request.build_opener",
        "urllib.request.Request",
    ),
    # add_password: mgr.add_password(None, url, key_id, secret) — the sanctioned
    #               HTTPPasswordMgr credential-flow sink (HR-AUTH).
    # open: opener.open(req) — submit the pre-built Request via the basic-auth opener.
    # read: resp.read() — read the raw bytes body of the HTTP response.
    # add_header: req.add_header(name, value) — attach a header to the Request object.
    allowed_object_methods=("add_password", "open", "read", "add_header"),
)

_CARDS: dict[str, ApiContextCard] = {
    RAZORPAY_CREATE_REFUND_CARD.action_key: RAZORPAY_CREATE_REFUND_CARD,
}


def get_card(action_key: str) -> ApiContextCard:
    card = _CARDS.get(action_key)
    if card is None:
        raise onyx_error_for("TP_SCRIPT_SCAN_FAILED")
    return card
