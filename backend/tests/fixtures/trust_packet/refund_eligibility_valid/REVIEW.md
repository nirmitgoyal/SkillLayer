# refund_eligibility Trust Packet Review

## Summary

This fixture demonstrates the Phase 9 trust-packet contract for Swish `/refund_eligibility` using the Refund Policy page fetched through the Notion integration.

## Source Inventory

- `src_notion_refund_policy` - Refund Policy, fetched from Notion on 2026-05-21.

## Policy Claims

- Refund window claim
- Eligible refund reasons claim
- Refund exclusions claim
- Required request information claim
- Review timeline claim
- Approved refund processing claim

## Edge Cases

See `edge_cases.md`.

## Test Results

Seven pilot decision-case tests are present.

## ElevenLabs Install/Test Instructions

See `runtimes/elevenlabs.md`.

## Merge Risks

The Notion page is the only approved source for this pilot artifact. Support-exception behavior is not included unless a separate approved source is added later.

## Reviewer Checklist

- Confirm required files exist.
- Confirm runtime `SKILL.md` is citation-free.
- Confirm the Notion source and pilot tests match the approved source bundle.
