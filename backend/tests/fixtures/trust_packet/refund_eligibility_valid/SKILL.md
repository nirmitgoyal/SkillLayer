---
name: refund-eligibility
description: Decide whether a Swish customer is eligible, ineligible, or needs escalation for a refund request.
---

# refund_eligibility

Decide whether a Swish customer is eligible, ineligible, or needs escalation for a refund request.

Phase 9 pilot validation uses representative cases from `trust_packet.json`; `edge_cases.md` documents broader known eligible, ineligible, escalation, and informational cases outside that pilot subset.

## Decision Rules

- Treat a request inside the 14-day refund window as eligible when the product or service was not delivered as described, the customer was charged incorrectly, access failed due to a verified technical issue, or a duplicate payment was made.
- Treat completed services, accessed or downloaded digital products, used subscription periods, and requests after the refund window as ineligible.
- Escalate when the order ID, payment receipt, purchase email, refund reason, supporting details, or technical-issue verification is missing.

## Post-Decision Messaging

- For requests already approved as eligible refunds, tell the customer the refund returns to the original payment method and may take 5 to 10 business days to appear.

## Response Contract

For eligibility decisions, return one of: `eligible`, `ineligible`, or `needs_escalation`.
For post-decision messaging about an already approved refund, return `informational`.
