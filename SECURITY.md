# Security Policy

## Customer Artifact Data

`artifacts/customers/` is local-only scratch space for synthetic or anonymized validation examples. It must never contain real customer data, production exports, raw transcripts, emails, phone numbers, payment details, government identifiers, CRM records, or any other personal data.

Keep any local synthetic or anonymized files only as long as they are needed for the current review. Delete them when the review ends, before handing off a machine, and before sharing logs or screenshots. Do not rely on `.gitignore` as a privacy boundary.

If a workflow might involve GDPR, CCPA, or similar privacy-regulated data, keep that data outside this repository and outside Codex-visible artifacts unless there is an approved processing basis, minimization plan, retention limit, and deletion path. Prefer sanitized summaries and opaque source references.

Run this lightweight guard before opening a PR if you used local customer artifacts:

```sh
npm run assert:no-customer-artifacts
npm run scan:customer-artifacts
```

The CI guard fails if anything under `artifacts/customers/` is tracked, then scans the local directory for obvious PII-like patterns without echoing matched values. It is a backstop, not approval to store sensitive data.

## Exceptions And Contact

Do not commit exceptions. If a customer-specific artifact is required, contact the repository owner or designated security reviewer privately before creating it. The exception request must describe the data fields, anonymization approach, retention deadline, deletion owner, legal/privacy basis, and why synthetic data is insufficient.

If sensitive data is accidentally placed in this repository or in `artifacts/customers/`, stop using the artifact, delete the local copy, notify the repository owner or security reviewer privately, and rotate or revoke any exposed credentials or access tokens.
