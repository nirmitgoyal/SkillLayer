# refund_eligibility

Decide whether a Swish customer is eligible, ineligible, or needs escalation for a refund request.

## Decision Rules

- Treat undelivered orders inside the refund window as eligible.
- Treat confirmed duplicate payments as eligible.
- Escalate missing-item cases when order evidence is incomplete.
- Escalate conflicting policy or support guidance instead of guessing.

## Response Contract

Return one of: `eligible`, `ineligible`, `needs_escalation`, or `needs_source`.
