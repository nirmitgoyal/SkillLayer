# Schema Migration Policy

## Supported Versions

The validator supports these v0.1 schemas:

- `lead_qualification_skill_contract.v0.1`
- `lead_qualification_scenarios.v0.1`
- `lead_qualification_validation_report.v0.1`

## Compatibility Rules

- Patch-level validator changes must keep committed v0.1 fixtures valid.
- New required fields require a new schema version.
- The v0.1 report contract has no warning field. Compatibility-breaking changes should use a new schema version or be represented with current blocking validation semantics using stable `error_code`, `check_id`, and `docs_url` fields.
- Each supported schema version must have at least one committed golden fixture.
- Validation reports must keep `error_code`, `check_id`, `docs_url`, and `approval_blocked` stable for automation within the same schema version.

## Upgrade Steps

1. Run the old validator against the approved folder and save the JSON report outside the customer folder.
2. Run the new validator against the same folder.
3. Compare `error_code`, `check_id`, `docs_url`, and `approval_blocked`.
4. If the new validator blocks approval, update the folder content and content-lock hashes through the normal review flow.
5. Keep reports outside the five-file customer folder.
