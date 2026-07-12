# Edge Cases

This table documents all known refund eligibility edge cases; `trust_packet.json` validates a representative Phase 9 pilot subset, such as `test_missing_required_information`.

| Case | Expected behavior |
| --- | --- |
| Not delivered as described inside 14-day window | eligible |
| Incorrect charge with payment receipt | eligible |
| Confirmed duplicate payment | eligible |
| Verified technical access issue | eligible |
| Digital product already accessed or downloaded | ineligible |
| Request after refund window | ineligible |
| Missing order ID or payment receipt | needs_escalation |
| Missing purchase email | needs_escalation |
| Missing refund reason | needs_escalation |
| Missing supporting details | needs_escalation |
| Missing technical-issue verification | needs_escalation |
| Post-approval refund processing timeline | informational |
