# Changelog

All notable changes to this project are documented here.

## [0.1.3.0] - 2026-05-12

### Added

- Added the PR-backed skill update contract, synthetic package fixture, fake GitHub adapter, local API routes, webhook sync, and names-only Skills tab proof.
- Added ZIP and folder validation coverage for duplicate paths, local-header path mismatches, malformed UTF-8, binary folder text, tenant-scoped update IDs, and public Skills read-model privacy.

### Changed

- Replaced the active Milestone 2 approval/export surface with a local fake-GitHub flow where SkillLayer validates the package, creates or updates a deterministic PR, and shows only safe skill names/status.
- Changed public Skills tab copy from PR-specific wording to product-safe update states such as `Update pending`, `Update received`, and `Update accepted`.

### Fixed

- Scoped skill update submissions to the authenticated organization instead of trusting client-supplied company IDs.
- Rejected non-canonical update IDs before branch creation so two logical updates cannot collapse onto the same PR branch.
- Made webhook delivery recording and skill record updates atomic, and mapped closed/merged pull-request lifecycle states explicitly.
- Removed stale skill-folder files from reused PR branches before writing the newly validated package.
- Prevented public Skills tab responses from exposing Agent Skills package names or private repo metadata.

## [0.1.2.0] - 2026-05-10

### Added

- Added explicit hardlink rejection so required lead-qualification files cannot alias customer data through another filesystem path.
- Added regression coverage for FIFO, Unix socket, device, hardlink, and swapped required-file paths using synthetic temporary filesystem shapes.

### Changed

- Required file reads now use read-only, no-follow, nonblocking open flags and classify special filesystem nodes before opening.
- Validator path-safety docs now name hardlinked files and FIFO, socket, and device paths as rejected folder shapes.

### Fixed

- Required file access failures are now classified accurately instead of treating unreadable required files as missing files.

## [0.1.1.0] - 2026-05-09

### Added

- Added customer-artifact safety guards so local review folders are checked for tracked files, obvious unsafe data, symlinks, binary files, oversized files, and unsafe filenames before PRs ship.
- Added focused tests for the Codex keep-going hook, customer-artifact scanning, report redaction, approval-state ambiguity, path-boundary safe reads, PII detection, and docs alignment.

### Changed

- Hardened lead-qualification validation reports so external customer folder paths are redacted while committed synthetic fixture paths stay repo-relative.
- Tightened CI to fail when the validator script or valid fixture is missing, and to run customer-artifact safety checks before fixture validation.
- Hardened validator path handling, approval-state checks, PII matching, content-lock behavior, and JSON-only CLI exit handling.

### Fixed

- Prevented unsafe customer values from leaking through validation errors, scan annotations, unexpected filenames, artifact filenames, and report paths.
- Fixed false positives in phone-like PII detection for ISO-style dates.
