# Lead Qualification Validator

## Command

```bash
npm run validate:lead-qualification -- /private/path/Lead_Qualification_Skill
```

For automation that parses stdout through npm, use:

```bash
npm --silent run validate:lead-qualification -- /private/path/Lead_Qualification_Skill
```

The validator is read-only. It reads the supplied folder and writes no customer files. It does not call a CRM, chatbot platform, voice platform, LLM, database, or network service.

## Output Contract

The script itself writes JSON-only stdout:

```json
{
  "schema_version": "lead_qualification_validation_report.v0.1",
  "generated_at": "2026-05-09T00:00:00.000Z",
  "folder_path": "fixtures/lead-qualification/valid",
  "status": "failed",
  "approval_blocked": true,
  "truncated": false,
  "checks": [
    {
      "check_id": "canonical_references",
      "status": "failed",
      "blocking": true,
      "message": "canonical_references failed."
    }
  ],
  "errors": [
    {
      "error_code": "UnknownCanonicalReference",
      "check_id": "canonical_references",
      "file": "scenarios.json",
      "path": "scenarios[0].expected.action_id",
      "problem": "Unknown action reference.",
      "why": "A reference points at an ID that is not defined in the approved canonical registries.",
      "fix": "Add the referenced ID to the approved registry, or change the reference to an approved ID.",
      "docs_url": "docs/validator.md#unknowncanonicalreference",
      "blocking": true
    }
  ]
}
```

Report fields:

- `schema_version`: always `lead_qualification_validation_report.v0.1` for this validator line.
- `generated_at`: ISO timestamp when the report was built.
- `folder_path`: repo-relative for committed synthetic fixtures and `[redacted-folder-path]` for non-fixture folders so validation reports can be shared without exposing local customer paths.
- `status`: `passed` or `failed`.
- `approval_blocked`: `true` when any blocking error prevents approval.
- `truncated`: `true` when the report capped visible validation errors.
- `checks`: one entry per closed `check_id`, with `status`, `blocking`, and `message`.
- `errors`: validation errors with `error_code`, `check_id`, optional `file`, optional `path`, `problem`, `why`, `fix`, `docs_url`, and `blocking`.

Human summaries are written to stderr. `npm run validate:lead-qualification -- ...` is fine for interactive use, but npm may print lifecycle text around the script output. Use `npm --silent run validate:lead-qualification -- ...` when stdout is consumed by `jq`, CI parsers, or other automation.

## Exit Codes

| Code | Meaning |
|---:|---|
| 0 | Validation report status is `passed`. |
| 1 | Validation report status is `failed`. |
| 2 | CLI usage error, such as a missing folder path. |
| 3 | Reserved for unexpected internal validator failures in the exit-code registry. |

## Path Safety

The validator rejects symlinked folder roots, folders reached through symlinked parent paths, symlinked required files, hardlinked required files, non-regular required files, missing required files, unexpected files, unreadable folders, and files over the v0.1 size caps. FIFO, socket, and device paths are non-regular paths and are rejected without reading from them. The exact committed synthetic fixture roots under `fixtures/lead-qualification/valid`, `fixtures/lead-qualification/invalid/pii`, and `fixtures/lead-qualification/invalid/bad-reference` are allowed for local verification. Real customer folders and ad hoc local fixtures should stay outside tracked source repositories so raw customer data is not accidentally committed.

File-size caps:

| File | Cap |
|---|---:|
| `README.md` | 200000 bytes |
| `current_flow_audit.md` | 200000 bytes |
| `skill_contract.json` | 100000 bytes |
| `scenarios.json` | 100000 bytes |
| `approval.md` | 200000 bytes |

## Error Codes

### MissingFolderPath

Problem: the CLI was run without a folder path.

Fix:

```bash
npm run validate:lead-qualification -- fixtures/lead-qualification/valid
```

### FolderNotFound

Problem: the supplied folder path does not exist or cannot be read.

Fix: check the path and permissions, then run validation again.

### FolderNotDirectory

Problem: the supplied path is not a directory.

Fix: pass the `Lead_Qualification_Skill` directory path.

### FolderPathSymlink

Problem: the supplied folder path is a symlink.

Fix: pass the real folder path.

### FolderPathNotReadable

Problem: the folder cannot be resolved or listed.

Fix: check folder permissions and run validation again.

### FolderPathInsideTrackedRepo

Problem: a real customer folder is inside a tracked repository.

Fix: move the customer folder outside the source repository, or use the committed synthetic fixtures under `fixtures/lead-qualification` for local verification.

### FolderPathEscapesRealpath

Problem: the supplied path resolves through a different real path, usually through a symlinked parent.

Fix: pass the real `Lead_Qualification_Skill` folder path without symlinked parent segments.

### MissingRequiredFile

Problem: one of the five required files is missing.

Fix: create the missing file in the supplied folder.

### UnexpectedFilePresent

Problem: the folder contains a file outside the approved five-file contract.

Fix: move extra files outside the `Lead_Qualification_Skill` folder. The report redacts unexpected filenames because extra files are outside the approved customer-data contract.

### NonRegularFile

Problem: a required path is not a regular file.

Fix: replace the path with a regular file.

### FileSymlinkRejected

Problem: a required file is a symlink.

Fix: replace the symlink with a regular file in the folder.

### HardlinkRejected

Problem: a required file has more than one hard link.

Fix: copy the file contents into a new regular file inside the folder, then run validation again.

### FileTooLarge

Problem: a required file exceeds its v0.1 size cap.

Fix: reduce the file below the cap in the table above.

### MalformedJson

Problem: `skill_contract.json` or `scenarios.json` is not valid JSON.

Fix: repair the JSON syntax.

### InvalidSkillContract

Problem: `skill_contract.json` does not match `lead_qualification_skill_contract.v0.1`.

Fix: update it to the locked v0.1 schema.

### InvalidScenarios

Problem: `scenarios.json` does not match `lead_qualification_scenarios.v0.1`.

Fix: update it to the locked v0.1 schema.

### DuplicateCanonicalId

Problem: a canonical registry contains the same ID more than once.

Fix: remove or rename the duplicate ID.

### DuplicateScenarioId

Problem: `scenarios.json` contains the same scenario ID more than once.

Fix: remove or rename the duplicate scenario ID.

### UnknownCanonicalReference

Problem: `scenarios.json` or an internal contract reference points at an ID that is not declared in the approved canonical registries or source summaries.

Fix: add the ID to the correct registry or source summary table, or change the reference to an approved ID.

### MissingScenarioClassCoverage

Problem: the scenario matrix does not meet the required class-tag minimums.

Fix: add enough sanitized scenarios for the under-covered class.

### MissingParityPair

Problem: a required parity class does not have one matching chat scenario and one matching voice scenario with the same `parity_group_id`, or a parity group has the wrong channel composition or divergent expected behavior.

Fix: keep each parity group to exactly one chat scenario and one voice scenario with matching class tags and expected outcomes.

### UnsafeCustomerData

Problem: a file contains an email-like value, phone-like value, CRM-like value, payment-like value, or raw transcript marker.

Fix: replace the value with sanitized summaries and stable source summary IDs. The report names the file and path but does not echo the unsafe value.

### ContentLockMissing

Problem: `approval.md` does not lock one of the five required files.

Fix: add the missing content-lock row and current SHA-256 hash.

### ContentLockMismatch

Problem: a file changed after its content-lock hash was recorded in `approval.md`.

Fix: review the changed file and refresh the content-lock hash before approval.

### ApprovalStateBlocked

Problem: `approval.md` is missing `Approval state: draft`, uses a known blocked state, or uses an unsupported state.

Fix: resolve approval blockers and set `Approval state: draft` for the current proof.

### ReportTruncated

Problem: more than 50 validation errors were found.

Fix: repair the visible errors, then run the validator again.

### InternalValidationError

Problem: the validator hit an unexpected read or parser failure after normal inspection.

Fix: run validation again; if it persists, inspect the validator implementation.
