# Schema Migration Policy

## Supported Versions

The validator supports these v0.1 schemas:

- `lead_qualification_skill_contract.v0.1`
- `lead_qualification_scenarios.v0.1`
- `lead_qualification_validation_report.v0.1`
- `agent_skill_package_validation.v0.1`

## Compatibility Rules

- Patch-level validator changes must keep committed v0.1 fixtures valid.
- New required fields require a new schema version.
- The v0.1 report contract has no warning field. Compatibility-breaking changes should use a new schema version or be represented with current blocking validation semantics using stable `error_code`, `check_id`, and `docs_url` fields.
- Each supported schema version must have at least one committed golden fixture.
- Validation reports must keep `error_code`, `check_id`, `docs_url`, and `approval_blocked` stable for automation within the same schema version.
- PR-backed skill update contracts must keep `displayName`, `agentSkillName`, `repoFullName`, `prNumber`, status, and latest observed PR head SHA semantics stable within the same contract line.
- Skills tab responses must remain names/status-only with a safe update timestamp. Keep PR identity and sync metadata in server-side update records or PR-specific contracts. Do not add repo names, PR numbers, PR URLs, branch names, SHAs, raw package file maps, diffs, webhook payloads, Manager/Admin/RBAC action fields, or approval-export fields to the Milestone 2 Skills tab read model.

## Upgrade Steps

1. Run the old validator against the approved folder or Agent Skills package and save the JSON report outside the customer folder.
2. Run the new validator against the same folder.
3. Compare `error_code`, `check_id`, `docs_url`, and `approval_blocked`.
4. For PR-backed skill updates, also compare package validation status, changed skill names, PR status, and latest observed PR head SHA behavior.
5. If the new validator blocks the update, fix the package in the private GitHub repo or local Git tooling outside SkillLayer, then push the PR branch again.
6. Keep reports outside the five-file customer folder and outside the Agent Skills package root.

## Private Repo Migration Boundary

Milestone 2 assumes one private GitHub repo per company. SkillLayer creates or updates PRs against that repo through the local fake adapter by default. The real adapter requires explicit environment configuration and customer-repo ownership decisions.

Do not migrate real customer folders into this repository. Committed fixtures must stay synthetic, and docs should use only `skilllayer-synthetic/private-skills` for local examples.
