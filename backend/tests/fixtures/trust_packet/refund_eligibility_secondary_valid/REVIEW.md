# refund_eligibility Trust Packet Review

## Summary

This fixture demonstrates the Phase 2 trust-packet contract for Swish `/refund_eligibility`.

## Source Inventory

- `src_notion_refund_policy`
- `src_support_refund_exceptions`

## Policy Claims

- Refund window claim
- Duplicate payment claim
- Missing item escalation claim
- Restaurant cancellation claim
- Source conflict claim

## Edge Cases

See `edge_cases.md`.

## Test Results

Five deterministic fixture tests are present.

## ElevenLabs Install/Test Instructions

See `runtimes/elevenlabs.md`.

## Merge Risks

No live Swish evidence is included in this fixture.

## Reviewer Checklist

- Confirm required files exist.
- Confirm runtime `SKILL.md` is citation-free.
- Confirm five pilot tests exist.
